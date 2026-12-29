package main

import (
	"syscall"
	"unsafe"
)

// GDI colors use the Windows BGR byte order.
const (
	colorBackground = 0x25150b
	colorCard       = 0x382614
	colorBorder     = 0x59412b
	colorText       = 0xf9f1ea
	colorMuted      = 0xc3af9d
	colorAccent     = 0xcde870
	colorAccentInk  = 0x292a06
)

var (
	selectObject = gdi32.NewProc("SelectObject")
	createBrush  = gdi32.NewProc("CreateSolidBrush")
	deleteObject = gdi32.NewProc("DeleteObject")
	setTextColor = gdi32.NewProc("SetTextColor")
	setBkMode    = gdi32.NewProc("SetBkMode")
	fillRect     = user32.NewProc("FillRect")
	drawText     = user32.NewProc("DrawTextW")
)

func solid(dc uintptr, bounds rect, color uintptr) {
	brush, _, _ := createBrush.Call(color)
	fillRect.Call(dc, uintptr(unsafe.Pointer(&bounds)), brush)
	deleteObject.Call(brush)
}

func rounded(dc uintptr, bounds rect, fill, border, radius uintptr) {
	brush, _, _ := createBrush.Call(fill)
	pen, _, _ := gdi32.NewProc("CreatePen").Call(0, 1, border)
	oldBrush, _, _ := selectObject.Call(dc, brush)
	oldPen, _, _ := selectObject.Call(dc, pen)
	gdi32.NewProc("RoundRect").Call(dc, uintptr(bounds.left), uintptr(bounds.top), uintptr(bounds.right), uintptr(bounds.bottom), radius, radius)
	selectObject.Call(dc, oldPen)
	selectObject.Call(dc, oldBrush)
	deleteObject.Call(pen)
	deleteObject.Call(brush)
}

func writeText(dc, font uintptr, text string, bounds rect, color, flags uintptr) {
	previous, _, _ := selectObject.Call(dc, font)
	setTextColor.Call(dc, color)
	setBkMode.Call(dc, 1)
	drawText.Call(dc, uintptr(unsafe.Pointer(utf16(text))), ^uintptr(0), uintptr(unsafe.Pointer(&bounds)), flags)
	selectObject.Call(dc, previous)
}

// textWidth measures one line of text in unscaled pixels.
func (w *setupWindow) textWidth(font uintptr, text string) int {
	bounds := w.measure(font, text, 0, 0x20)
	return int(float64(bounds.right)/w.scale + 0.999)
}

// measure returns the space DrawText needs, wrapping at width when it is given.
func (w *setupWindow) measure(font uintptr, text string, width int32, flags uintptr) rect {
	dc, _, _ := user32.NewProc("GetDC").Call(0)
	defer user32.NewProc("ReleaseDC").Call(0, dc)
	previous, _, _ := selectObject.Call(dc, font)
	defer selectObject.Call(dc, previous)
	bounds := rect{right: width}
	drawText.Call(dc, uintptr(unsafe.Pointer(utf16(text))), ^uintptr(0), uintptr(unsafe.Pointer(&bounds)), flags|0x0400)
	return bounds
}

func (w *setupWindow) area(left, top, right, bottom int) rect {
	return rect{int32(w.px(left)), int32(w.px(top)), int32(w.px(right)), int32(w.px(bottom))}
}

func (w *setupWindow) paint(hwnd uintptr) {
	var paint paintStruct
	dc, _, _ := user32.NewProc("BeginPaint").Call(hwnd, uintptr(unsafe.Pointer(&paint)))
	if dc == 0 {
		return
	}
	defer func() { user32.NewProc("EndPaint").Call(hwnd, uintptr(unsafe.Pointer(&paint))) }()
	w.drawBackground(hwnd, dc)
}

func (w *setupWindow) drawBackground(hwnd, dc uintptr) {
	var client rect
	user32.NewProc("GetClientRect").Call(hwnd, uintptr(unsafe.Pointer(&client)))
	fillRect.Call(dc, uintptr(unsafe.Pointer(&client)), w.brush)
	user32.NewProc("DrawIconEx").Call(dc, w.px(28), w.px(22), w.icon, w.px(30), w.px(30), 0, 0, 3)
	writeText(dc, w.brand, "SkyTune", w.area(70, 17, 174, 55), colorText, 0x24)
	writeText(dc, w.normal, words.Setup, w.area(175, 20, 390, 54), colorMuted, 0x24)
	solid(dc, w.area(28, 74, 592, 75), colorBorder)
	if w.busy || w.page == pageComplete {
		rounded(dc, w.area(28, 184, 592, 192), colorCard, colorCard, w.px(6))
		if w.percent > 0 {
			rounded(dc, w.area(28, 184, 28+564*min(w.percent, 100)/100, 192), colorAccent, colorAccent, w.px(6))
		}
	} else {
		pathTop := 594
		if w.compact {
			pathTop = 226
		} else {
			rounded(dc, w.area(28, 206, 592, 400), colorCard, colorBorder, w.px(12))
		}
		rounded(dc, w.area(28, pathTop, 582-w.pickWidth(), pathTop+40), colorCard, colorBorder, w.px(10))
	}
}

func (w *setupWindow) paintControl(item *drawItem) {
	var label [256]uint16
	user32.NewProc("GetWindowTextW").Call(item.window, uintptr(unsafe.Pointer(&label[0])), uintptr(len(label)))
	if checked := w.choice(int(item.id)); checked != nil {
		w.paintOption(item, syscall.UTF16ToString(label[:]), *checked)
		return
	}
	fill, foreground, border := uintptr(colorCard), uintptr(colorText), uintptr(colorBorder)
	if item.id == idNext {
		fill, foreground, border = colorAccent, colorAccentInk, colorAccent
	}
	if item.state&0x04 != 0 {
		fill, foreground, border = colorCard, 0x88725e, colorCard
	} else if item.state&1 != 0 {
		fill, border = 0x6e5a38, colorAccent
	}
	fillRect.Call(item.dc, uintptr(unsafe.Pointer(&item.bounds)), w.brush)
	rounded(item.dc, item.bounds, fill, border, w.px(11))
	text := syscall.UTF16ToString(label[:])
	font := w.normal
	if item.id == idClose {
		text, font = "×", w.title
	} else if item.id == idLanguage {
		font = w.small
	}
	writeText(item.dc, font, text, item.bounds, foreground, 0x25)
	if item.state&0x10 != 0 {
		bounds := item.bounds
		bounds.left += 4
		bounds.top += 4
		bounds.right -= 4
		bounds.bottom -= 4
		user32.NewProc("DrawFocusRect").Call(item.dc, uintptr(unsafe.Pointer(&bounds)))
	}
}

func (w *setupWindow) paintOption(item *drawItem, label string, checked bool) {
	fillRect.Call(item.dc, uintptr(unsafe.Pointer(&item.bounds)), w.brush)
	box := rect{item.bounds.left + int32(w.px(1)), item.bounds.top + int32(w.px(5)),
		item.bounds.left + int32(w.px(20)), item.bounds.top + int32(w.px(24))}
	fill, border, textColor := uintptr(colorCard), uintptr(colorMuted), uintptr(colorText)
	if checked {
		fill, border = colorAccent, colorAccent
	}
	if item.state&0x04 != 0 {
		border, textColor = colorBorder, 0x958575
	}
	rounded(item.dc, box, fill, border, w.px(7))
	if checked {
		writeText(item.dc, w.normal, "✓", box, colorAccentInk, 0x25)
	}
	text := item.bounds
	text.left += int32(w.px(32))
	writeText(item.dc, w.normal, label, text, textColor, 0x24)
	if item.state&0x10 != 0 {
		user32.NewProc("DrawFocusRect").Call(item.dc, uintptr(unsafe.Pointer(&text)))
	}
}
