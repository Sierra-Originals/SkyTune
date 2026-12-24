package main

import (
	"context"
	_ "embed"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unsafe"

	"skytune.local/setup/internal/installstate"
)

//go:embed payload/SkyTune.zip
var packageZIP []byte

//go:embed assets/TERMS.txt
var terms string

const (
	idNext      = 1
	idCancel    = 2
	idBrowse    = 101
	idFolder    = 102
	idShortcut  = 103
	idTerms     = 105
	idDesktop   = 106
	idAgreement = 107
	idClose     = 108

	pageComplete = 1

	wmDestroy     = 0x0002
	wmPaint       = 0x000f
	wmClose       = 0x0010
	wmDrawItem    = 0x002b
	wmSetFont     = 0x0030
	wmColor       = 0x0138
	wmCommand     = 0x0111
	wmEditColor   = 0x0133
	wmPrintClient = 0x0318
	wmComplete    = 0x8001
	wmProgress    = 0x8002
	wmTermsScroll = 0x8003

	wsChild   = 0x40000000
	wsVisible = 0x10000000
	wsTabStop = 0x00010000

	bsOwnerDraw = 0x000b
	esAutoHorz  = 0x0080
)

var (
	user32   = syscall.NewLazyDLL("user32.dll")
	gdi32    = syscall.NewLazyDLL("gdi32.dll")
	kernel32 = syscall.NewLazyDLL("kernel32.dll")
	shell32  = syscall.NewLazyDLL("shell32.dll")
	ole32    = syscall.NewLazyDLL("ole32.dll")
	comctl32 = syscall.NewLazyDLL("comctl32.dll")

	createWindow = user32.NewProc("CreateWindowExW")
	destroy      = user32.NewProc("DestroyWindow")
	send         = user32.NewProc("SendMessageW")
	post         = user32.NewProc("PostMessageW")
	box          = user32.NewProc("MessageBoxW")
	defaultProc  = user32.NewProc("DefWindowProcW")
	current      *setupWindow
	termsProc    = syscall.NewCallback(termsSubclass)
)

type windowClass struct {
	size, style  uint32
	procedure    uintptr
	clsExtra     int32
	wndExtra     int32
	instance     uintptr
	icon, cursor uintptr
	background   uintptr
	menu, class  *uint16
	smallIcon    uintptr
}

type point struct{ x, y int32 }
type rect struct{ left, top, right, bottom int32 }
type scrollInfo struct {
	size, mask       uint32
	minimum, maximum int32
	page             uint32
	position, track  int32
}

type paintStruct struct {
	dc              uintptr
	erase           int32
	bounds          rect
	restore, update int32
	reserved        [32]byte
}

type drawItem struct {
	control, id, item, action, state uint32
	window, dc                       uintptr
	bounds                           rect
	data                             uintptr
}

type message struct {
	window         uintptr
	id             uint32
	wParam, lParam uintptr
	time           uint32
	pos            point
	private        uint32
}

type browseInfo struct {
	owner, root uintptr
	display     *uint16
	title       *uint16
	flags       uint32
	callback    uintptr
	lParam      uintptr
	image       int32
}

type completion struct {
	result installResult
	err    error
}

type setupWindow struct {
	scrolledTerms                       bool
	readHint                            uintptr
	heading, locationInfo               uintptr
	hwnd, instance, brush, editBrush    uintptr
	normal, title, small, brand         uintptr
	icon                                uintptr
	children                            []uintptr
	edit, readOnly, next, progressLabel uintptr
	page                                int
	scale                               float64
	location                            string
	createShortcut                      bool
	desktopShortcut                     bool
	acceptedTerms                       bool
	percent                             int
	busy                                bool
	updating                            bool
	result                              installResult
	done                                chan completion
}

func utf16(value string) *uint16 {
	pointer, _ := syscall.UTF16PtrFromString(value)
	return pointer
}

func main() {
	runtime.LockOSThread()
	openSetupLog()
	defer closeSetupLog()
	setupLog("SkyTune Setup %s starting with arguments %q", release.Version, os.Args[1:])
	ole32.NewProc("CoInitializeEx").Call(0, 2)
	defer ole32.NewProc("CoUninitialize").Call()
	user32.NewProc("SetProcessDPIAware").Call()
	root, err := os.UserCacheDir()
	if err != nil {
		box.Call(0, uintptr(unsafe.Pointer(utf16("Could not find your Windows application folder."))),
			uintptr(unsafe.Pointer(utf16("SkyTune Setup"))), 0x10)
		return
	}
	location := filepath.Join(root, "Programs", "SkyTune")
	if silent, target, relaunch := setupArguments(os.Args[1:], location); silent {
		os.Exit(runSilent(target, relaunch))
	}
	current = &setupWindow{location: location, createShortcut: true,
		done: make(chan completion, 1)}
	current.run()
}

func setupArguments(args []string, defaultLocation string) (bool, string, bool) {
	silent, location, relaunch := false, defaultLocation, false
	for _, arg := range args {
		switch {
		case strings.EqualFold(arg, "/S"):
			silent = true
		case strings.EqualFold(arg, "/R"):
			relaunch = true
		case len(arg) > 3 && strings.EqualFold(arg[:3], "/D="):
			location = strings.Trim(arg[3:], `"`)
		}
	}
	return silent, location, relaunch
}

func runSilent(location string, relaunch bool) int {
	target, err := installTarget(location)
	if err != nil {
		setupLog("target error: %v", err)
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	setupLog("silent install to %s", target)
	if err := closeSkyTune(target, false, 0); err != nil {
		setupLog("running app error: %v", err)
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	if err := checkSpace(target); err != nil {
		setupLog("space error: %v", err)
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	register := func(folder string, manifest installstate.Manifest) error {
		return installstate.Register(folder, manifest)
	}
	result, err := install(packageZIP, target, nil, register)
	if err != nil {
		setupLog("install error: %v", err)
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	setupLog("installed %s to %s (previous backup: %s)", release.Version, result.executable, result.previous)
	if relaunch {
		process := exec.Command(result.executable)
		process.Dir = filepath.Dir(result.executable)
		if err := process.Start(); err == nil {
			_ = process.Process.Release()
		}
	}
	return 0
}

func (w *setupWindow) px(n int) uintptr { return uintptr(int(float64(n)*w.scale + 0.5)) }

func (w *setupWindow) run() {
	w.instance, _, _ = kernel32.NewProc("GetModuleHandleW").Call(0)
	work := rect{right: 1024, bottom: 768}
	user32.NewProc("SystemParametersInfoW").Call(0x0030, 0, uintptr(unsafe.Pointer(&work)), 0)
	w.scale = 1
	if dpi := user32.NewProc("GetDpiForSystem"); dpi.Find() == nil {
		value, _, _ := dpi.Call()
		if value >= 96 {
			w.scale = float64(value) / 96
		}
	}
	w.scale = min(w.scale, float64(work.right-work.left-32)/620, float64(work.bottom-work.top-32)/740)
	w.brush, _, _ = gdi32.NewProc("CreateSolidBrush").Call(colorBackground)
	w.editBrush, _, _ = gdi32.NewProc("CreateSolidBrush").Call(colorCard)
	w.normal = w.font(15, 400)
	w.small = w.font(13, 400)
	w.title = w.font(20, 600)
	w.brand = w.font(23, 600)
	cursor, _, _ := user32.NewProc("LoadCursorW").Call(0, 32512)
	loadIcon := user32.NewProc("LoadIconW")
	icon, _, _ := loadIcon.Call(w.instance, 1)
	if icon == 0 {
		icon, _, _ = loadIcon.Call(0, 32512)
	}
	w.icon = icon
	getMetric := user32.NewProc("GetSystemMetrics")
	smallWidth, _, _ := getMetric.Call(49)
	smallHeight, _, _ := getMetric.Call(50)
	smallIcon, _, _ := user32.NewProc("LoadImageW").Call(w.instance, 1, 1, smallWidth, smallHeight, 0x8000)
	if smallIcon == 0 {
		smallIcon = icon
	}
	class := windowClass{
		procedure: syscall.NewCallback(wndProc), instance: w.instance, background: w.brush,
		class: utf16("SkyTuneInstallWizard"), cursor: cursor, icon: icon, smallIcon: smallIcon,
	}
	class.size = uint32(unsafe.Sizeof(class))
	atom, _, _ := user32.NewProc("RegisterClassExW").Call(uintptr(unsafe.Pointer(&class)))
	if atom == 0 {
		w.alert("Could not start the SkyTune setup window.")
		return
	}
	width, height := int(w.px(620)), int(w.px(740))
	x := int(work.left) + (int(work.right-work.left)-width)/2
	y := int(work.top) + (int(work.bottom-work.top)-height)/2
	w.hwnd, _, _ = createWindow.Call(0, uintptr(unsafe.Pointer(class.class)), uintptr(unsafe.Pointer(utf16("SkyTune Setup"))), 0x82880000,
		uintptr(x), uintptr(y), uintptr(width), uintptr(height), 0, 0, w.instance, 0)
	if w.hwnd == 0 {
		w.alert("Could not open the SkyTune setup window.")
		return
	}
	var dark int32 = 1
	if theme := syscall.NewLazyDLL("dwmapi.dll").NewProc("DwmSetWindowAttribute"); theme.Find() == nil {
		theme.Call(w.hwnd, 20, uintptr(unsafe.Pointer(&dark)), unsafe.Sizeof(dark))
		corners := int32(2)
		theme.Call(w.hwnd, 33, uintptr(unsafe.Pointer(&corners)), unsafe.Sizeof(corners))
	}
	w.render()
	user32.NewProc("ShowWindow").Call(w.hwnd, 5)
	getMessage := user32.NewProc("GetMessageW")
	translate := user32.NewProc("TranslateMessage")
	dispatch := user32.NewProc("DispatchMessageW")
	isDialogMessage := user32.NewProc("IsDialogMessageW")
	var event message
	for {
		got, _, _ := getMessage.Call(uintptr(unsafe.Pointer(&event)), 0, 0, 0)
		if int32(got) <= 0 {
			break
		}
		handled, _, _ := isDialogMessage.Call(w.hwnd, uintptr(unsafe.Pointer(&event)))
		if handled == 0 {
			translate.Call(uintptr(unsafe.Pointer(&event)))
			dispatch.Call(uintptr(unsafe.Pointer(&event)))
		}
	}
	for _, resource := range []uintptr{w.normal, w.title, w.small, w.brand, w.brush, w.editBrush} {
		gdi32.NewProc("DeleteObject").Call(resource)
	}
}

func (w *setupWindow) font(size, weight int) uintptr {
	font, _, _ := gdi32.NewProc("CreateFontW").Call(uintptr(-int(w.px(size))), 0, 0, 0, uintptr(weight),
		0, 0, 0, 1, 0, 0, 5, 0, uintptr(unsafe.Pointer(utf16("Segoe UI"))))
	return font
}

func wndProc(hwnd uintptr, id uint32, wParam, lParam uintptr) uintptr {
	switch id {
	case 0x0084: // Drag the window by its header, excluding the close control.
		position := point{x: int32(int16(lParam & 0xffff)), y: int32(int16(lParam >> 16))}
		user32.NewProc("ScreenToClient").Call(hwnd, uintptr(unsafe.Pointer(&position)))
		if position.y >= 0 && position.y < int32(current.px(72)) && position.x < int32(current.px(552)) {
			return 2
		}
	case wmCommand:
		control, event := int(wParam&0xffff), wParam>>16
		if event == 0 {
			current.command(control)
			return 0
		}
		if control == idFolder && event == 0x0200 && current.edit != 0 && !current.busy {
			current.refreshTarget()
			return 0
		}
	case wmClose:
		if current.busy {
			return 0
		}
	case wmDestroy:
		user32.NewProc("PostQuitMessage").Call(0)
		return 0
	case wmPaint:
		current.paint(hwnd)
		return 0
	case wmPrintClient:
		current.drawBackground(hwnd, wParam)
		return 0
	case wmDrawItem:
		current.paintControl((*drawItem)(unsafe.Pointer(lParam)))
		return 1
	case wmColor, wmEditColor:
		gdi32.NewProc("SetTextColor").Call(wParam, colorText)
		if lParam == current.readHint || lParam == current.locationInfo {
			gdi32.NewProc("SetTextColor").Call(wParam, colorMuted)
		}
		if id == wmEditColor || lParam == current.readOnly {
			gdi32.NewProc("SetBkColor").Call(wParam, colorCard)
			return current.editBrush
		}
		gdi32.NewProc("SetBkMode").Call(wParam, 1)
		return current.brush
	case wmProgress:
		if current.busy {
			current.percent = int(wParam)

			phase := "Installing SkyTune and SkyTune Capture"
			text := fmt.Sprintf("%d%% · %s", current.percent, phase)
			progress := utf16(text)
			user32.NewProc("SetWindowTextW").Call(current.progressLabel, uintptr(unsafe.Pointer(progress)))
			area := rect{28, 178, 592, 218}
			area = rect{int32(current.px(int(area.left))), int32(current.px(int(area.top))),
				int32(current.px(int(area.right))), int32(current.px(int(area.bottom)))}
			user32.NewProc("InvalidateRect").Call(hwnd, uintptr(unsafe.Pointer(&area)), 0)
		}
		return 0
	case wmTermsScroll:
		current.updateReadState()
		return 0
	case wmComplete:
		completed := <-current.done
		current.busy = false
		if completed.err == nil {
			current.result, current.page = completed.result, pageComplete
			setupLog("installed %s to %s (previous backup: %s)", release.Version, completed.result.executable, completed.result.previous)
		} else {
			setupLog("install error: %v", completed.err)
		}
		current.render()
		if completed.err != nil {
			current.alert("Could not install SkyTune.\n\n" + completed.err.Error())
		}
		return 0
	}
	result, _, _ := defaultProc.Call(hwnd, uintptr(id), wParam, lParam)
	return result
}

func (w *setupWindow) control(class, label string, id, x, y, width, height int, style, exStyle, font uintptr) uintptr {
	control, _, _ := createWindow.Call(exStyle, uintptr(unsafe.Pointer(utf16(class))), uintptr(unsafe.Pointer(utf16(label))), wsChild|wsVisible|style,
		w.px(x), w.px(y), w.px(width), w.px(height), w.hwnd, uintptr(id), w.instance, 0)
	w.children = append(w.children, control)
	send.Call(control, wmSetFont, font, 1)
	return control
}

func (w *setupWindow) label(text string, y, height int) {
	w.control("STATIC", text, 0, 28, y, 564, height, 0, 0, w.normal)
}

func (w *setupWindow) button(text string, id, x, y, width int) uintptr {
	return w.control("BUTTON", text, id, x, y, width, 40, wsTabStop|bsOwnerDraw, 0, w.normal)
}

func (w *setupWindow) checkbox(text string, id, x, y, width int) uintptr {
	return w.control("BUTTON", text, id, x, y, width, 30, wsTabStop|bsOwnerDraw, 0, w.normal)
}

func (w *setupWindow) resize(height int) {
	var bounds rect
	user32.NewProc("GetWindowRect").Call(w.hwnd, uintptr(unsafe.Pointer(&bounds)))
	var work rect
	user32.NewProc("SystemParametersInfoW").Call(0x0030, 0, uintptr(unsafe.Pointer(&work)), 0)
	heightPx := int32(w.px(height))
	top := max(work.top, min(bounds.top, work.bottom-heightPx))
	user32.NewProc("SetWindowPos").Call(w.hwnd, 0, uintptr(bounds.left), uintptr(top), w.px(620), uintptr(heightPx), 0x0014)
}

func (w *setupWindow) render() {
	w.edit, w.readOnly, w.next, w.readHint = 0, 0, 0, 0
	for _, control := range w.children {
		destroy.Call(control)
	}
	w.children = nil
	height := 740
	if w.busy || w.page == pageComplete {
		height = 338
	}
	w.resize(height)
	user32.NewProc("InvalidateRect").Call(w.hwnd, 0, 1)
	close := w.control("BUTTON", "Close setup", idClose, 552, 18, 38, 34, wsTabStop|bsOwnerDraw, 0, w.normal)
	if w.busy {
		user32.NewProc("EnableWindow").Call(close, 0)
	}
	title := "Install SkyTune"
	if w.busy {
		title = "Installing SkyTune"
		if w.updating {
			title = "Updating SkyTune"
		}
	} else if w.page == pageComplete {
		title = "SkyTune is installed"
	}
	w.heading = w.control("STATIC", title, 0, 28, 96, 564, 30, 0, 0, w.title)
	if w.busy {
		w.label("Setting up SkyTune for this Windows account.", 136, 36)
		w.progressLabel = w.control("STATIC", "Installing SkyTune and SkyTune Capture…", 0, 28, 212, 564, 42, 0, 0, w.small)
		return
	}
	if w.page == pageComplete {
		w.percent = 100
		w.label("SkyTune and SkyTune Capture are installed and ready for your games.", 136, 30)
		detail := "Manage your installation in Windows Settings → Apps → Installed apps."
		if w.result.previous != "" {
			detail = "Previous version backed up beside this folder until the next update."
		}
		if w.result.shortcut != "" {
			detail = w.result.shortcut
		}
		w.control("STATIC", detail, 0, 28, 212, 564, 44, 0, 0, w.small)
		w.button("Close", idCancel, 340, 272, 92)
		w.next = w.button("Open SkyTune", idNext, 444, 272, 148)
		user32.NewProc("SetFocus").Call(w.next)
		return
	}
	w.label("Game benchmarks, NVIDIA profiles and MSFS graphics tools. SkyTune Capture is included. No extra renderer downloads are required.", 134, 44)
	w.locationInfo = w.control("STATIC", "", 0, 28, 181, 564, 36, 0, 0, w.small)
	w.readOnly = w.control("EDIT", strings.ReplaceAll(terms, "\n", "\r\n"), idAgreement, 42, 236, 538, 164,
		wsTabStop|0x0800|0x0004|0x0040|0x00200000, 0, w.normal)
	send.Call(w.readOnly, 0x00d3, 3, w.px(2)|(w.px(5)<<16))
	syscall.NewLazyDLL("uxtheme.dll").NewProc("SetWindowTheme").Call(w.readOnly, uintptr(unsafe.Pointer(utf16("DarkMode_Explorer"))), 0)
	comctl32.NewProc("SetWindowSubclass").Call(w.readOnly, termsProc, 1, w.hwnd)
	w.readHint = w.control("STATIC", "Scroll to the end of the agreement to continue.", 0, 28, 430, 564, 22, 0, 0, w.small)
	accept := w.checkbox("I have read and accept the SkyTune Terms of Use.", idTerms, 28, 458, 564)
	if !w.scrolledTerms {
		user32.NewProc("EnableWindow").Call(accept, 0)
	}
	w.control("STATIC", "SHORTCUTS", 0, 28, 510, 564, 20, 0, 0, w.small)
	w.checkbox("Create a desktop shortcut", idDesktop, 28, 538, 564)
	w.checkbox("Add SkyTune to the Start menu", idShortcut, 28, 572, 564)
	w.control("STATIC", "Install location", 0, 28, 615, 564, 20, 0, 0, w.small)
	w.edit = w.control("EDIT", w.location, idFolder, 38, 645, 434, 24, wsTabStop|esAutoHorz, 0, w.small)
	w.button("Browse…", idBrowse, 488, 636, 104)
	w.button("Cancel", idCancel, 340, 690, 92)
	w.next = w.button("Install SkyTune", idNext, 444, 690, 148)
	w.refreshTarget()
	w.updateReadState()
	user32.NewProc("SetFocus").Call(w.readOnly)
}

func (w *setupWindow) refreshTarget() {
	w.rememberLocation()
	caption, detail := "Install SkyTune", "Windows x64 · Version "+release.Version+" · Created by Sierra Originals"
	if installed, err := installstate.Read(w.location); err == nil {
		if installed.Version == release.Version {
			caption = "Repair SkyTune"
			detail = fmt.Sprintf("Version %s is already installed here. Setup will reinstall it and keep a backup.", installed.Version)
		} else {
			caption = "Update SkyTune"
			detail = fmt.Sprintf("Version %s found here. Setup keeps a copy before updating to %s.", installed.Version, release.Version)
		}
	}
	setText := user32.NewProc("SetWindowTextW")
	setText.Call(w.heading, uintptr(unsafe.Pointer(utf16(caption))))
	setText.Call(w.next, uintptr(unsafe.Pointer(utf16(caption))))
	setText.Call(w.locationInfo, uintptr(unsafe.Pointer(utf16(detail))))
}

func (w *setupWindow) alert(text string) {
	box.Call(w.hwnd, uintptr(unsafe.Pointer(utf16(text))), uintptr(unsafe.Pointer(utf16("SkyTune Setup"))), 0x10)
}

func (w *setupWindow) command(id int) {
	if w.busy || w.hwnd == 0 {
		return
	}
	switch id {
	case idCancel, idClose:
		destroy.Call(w.hwnd)
	case idBrowse:
		if chosen := w.browse(); chosen != "" {
			user32.NewProc("SetWindowTextW").Call(w.edit, uintptr(unsafe.Pointer(utf16(chosen))))
			w.refreshTarget()
		}
	case idNext:
		w.advance()
	case idTerms, idShortcut, idDesktop:
		w.toggle(id)
	}
}

func (w *setupWindow) choice(id int) *bool {
	switch id {
	case idTerms:
		return &w.acceptedTerms
	case idShortcut:
		return &w.createShortcut
	case idDesktop:
		return &w.desktopShortcut
	default:
		return nil
	}
}

func (w *setupWindow) toggle(id int) {
	if id == idTerms && !w.scrolledTerms {
		return
	}
	value := w.choice(id)
	*value = !*value
	if id == idTerms {
		enabled := uintptr(0)
		if w.acceptedTerms {
			enabled = 1
		}
		user32.NewProc("EnableWindow").Call(w.next, enabled)
	}
	control, _, _ := user32.NewProc("GetDlgItem").Call(w.hwnd, uintptr(id))
	user32.NewProc("InvalidateRect").Call(control, 0, 1)
}

func termsSubclass(hwnd uintptr, message uint32, wParam, lParam, _id, owner uintptr) uintptr {
	result, _, _ := comctl32.NewProc("DefSubclassProc").Call(hwnd, uintptr(message), wParam, lParam)
	switch message {
	case 0x0115, 0x020a, 0x0100, 0x0202, 0x0005:
		post.Call(owner, wmTermsScroll, 0, 0)
	}
	return result
}

func (w *setupWindow) updateReadState() {
	if w.readOnly == 0 || w.readHint == 0 || w.busy {
		return
	}
	var scroll scrollInfo
	scroll.size, scroll.mask = uint32(unsafe.Sizeof(scroll)), 7
	read, _, _ := user32.NewProc("GetScrollInfo").Call(w.readOnly, 1, uintptr(unsafe.Pointer(&scroll)))
	if read != 0 && scroll.position+int32(scroll.page)-1 >= scroll.maximum {
		w.scrolledTerms = true
	}
	if w.scrolledTerms {
		user32.NewProc("SetWindowTextW").Call(w.readHint, uintptr(unsafe.Pointer(utf16("Accept the terms to enable installation."))))
		control, _, _ := user32.NewProc("GetDlgItem").Call(w.hwnd, idTerms)
		user32.NewProc("EnableWindow").Call(control, 1)
	}
	next := uintptr(0)
	if w.scrolledTerms && w.acceptedTerms {
		next = 1
	}
	user32.NewProc("EnableWindow").Call(w.next, next)
}

func (w *setupWindow) rememberLocation() {
	var buffer [32768]uint16
	user32.NewProc("GetWindowTextW").Call(w.edit, uintptr(unsafe.Pointer(&buffer[0])), uintptr(len(buffer)))
	w.location = strings.TrimSpace(syscall.UTF16ToString(buffer[:]))
}

func (w *setupWindow) advance() {
	if w.page == pageComplete {
		process := exec.Command(w.result.executable)
		process.Dir = filepath.Dir(w.result.executable)
		if err := process.Start(); err != nil {
			w.alert("Could not open SkyTune.\n\n" + err.Error())
			return
		}
		_ = process.Process.Release()
		destroy.Call(w.hwnd)
		return
	}
	if !w.scrolledTerms || !w.acceptedTerms {
		return
	}
	w.rememberLocation()
	folder, err := installTarget(w.location)
	if err != nil {
		w.alert(err.Error())
		return
	}
	if err := closeSkyTune(folder, true, w.hwnd); err != nil {
		setupLog("running app error: %v", err)
		w.alert(err.Error())
		return
	}
	if err := checkSpace(folder); err != nil {
		setupLog("space error: %v", err)
		w.alert(err.Error())
		return
	}
	setupLog("installing %s to %s", release.Version, folder)
	w.location, w.busy, w.percent = folder, true, 0
	_, existing := installstate.Read(folder)
	w.updating = existing == nil
	shortcut, desktop, hwnd := w.createShortcut, w.desktopShortcut, w.hwnd
	go func() {
		var shortcutWarning string
		register := func(target string, manifest installstate.Manifest) error {
			if err := installstate.Register(target, manifest); err != nil {
				return err
			}
			if shortcut || desktop {
				if err := createShortcuts(filepath.Join(target, "SkyTune.exe"), shortcut, desktop); err != nil {
					shortcutWarning = "A requested shortcut could not be created. Open SkyTune.exe from the folder above."
				}
			}
			return nil
		}
		result, err := install(packageZIP, folder, func(percent int) { post.Call(hwnd, wmProgress, uintptr(percent), 0) }, register)
		result.shortcut = shortcutWarning
		w.done <- completion{result, err}
		post.Call(hwnd, wmComplete, 0, 0)
	}()
	w.render()
}

func (w *setupWindow) browse() string {
	var display [260]uint16
	info := browseInfo{owner: w.hwnd, display: &display[0], title: utf16("Choose the SkyTune installation folder"), flags: 0x0041}
	node, _, _ := shell32.NewProc("SHBrowseForFolderW").Call(uintptr(unsafe.Pointer(&info)))
	if node == 0 {
		return ""
	}
	defer ole32.NewProc("CoTaskMemFree").Call(node)
	var path [260]uint16
	ok, _, _ := shell32.NewProc("SHGetPathFromIDListW").Call(node, uintptr(unsafe.Pointer(&path[0])))
	if ok == 0 {
		return ""
	}
	return syscall.UTF16ToString(path[:])
}

func createShortcuts(target string, startMenu, desktop bool) error {
	folder, err := os.UserConfigDir()
	if err != nil {
		return err
	}
	shortcut := filepath.Join(folder, "Microsoft", "Windows", "Start Menu", "Programs", "SkyTune.lnk")
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	script := `$ErrorActionPreference = 'Stop'
$paths = @()
if ($env:SKYTUNE_START_MENU_PATH) { $paths += $env:SKYTUNE_START_MENU_PATH }
if ($env:SKYTUNE_DESKTOP_SHORTCUT -eq '1') { $paths += (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'SkyTune.lnk') }
$shell = New-Object -ComObject WScript.Shell
foreach ($path in $paths) {
    [IO.Directory]::CreateDirectory((Split-Path -LiteralPath $path)) | Out-Null
    $shortcut = $shell.CreateShortcut($path)
    $shortcut.TargetPath = $env:SKYTUNE_SHORTCUT_TARGET
    $shortcut.WorkingDirectory = Split-Path -LiteralPath $env:SKYTUNE_SHORTCUT_TARGET
    $shortcut.IconLocation = "$($env:SKYTUNE_SHORTCUT_TARGET),0"
    $shortcut.Description = 'SkyTune game performance and graphics tools'
    $shortcut.Save()
}`
	command := exec.CommandContext(ctx, "powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script)
	if !startMenu {
		shortcut = ""
	}
	makeDesktop := "0"
	if desktop {
		makeDesktop = "1"
	}
	command.Env = append(os.Environ(), "SKYTUNE_START_MENU_PATH="+shortcut, "SKYTUNE_DESKTOP_SHORTCUT="+makeDesktop, "SKYTUNE_SHORTCUT_TARGET="+target)
	command.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	return command.Run()
}
