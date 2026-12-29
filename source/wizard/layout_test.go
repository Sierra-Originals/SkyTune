package main

import (
	"fmt"
	"testing"

	"skytune.local/setup/internal/lang"
)

// Every label has a fixed box in the window, so measure each language at common display scales.
func TestTextFitsInEveryLanguage(t *testing.T) {
	defer useLanguage(words)
	for _, scale := range []float64{1, 1.25, 1.5, 2} {
		w := &setupWindow{scale: scale}
		w.normal, w.small, w.title = w.font(15, 400), w.font(13, 400), w.font(20, 600)
		for _, language := range lang.All {
			useLanguage(language)
			for _, item := range []struct {
				name, text    string
				font          uintptr
				width, height int
			}{
				{"Intro", words.Intro, w.normal, 564, 42},
				{"UpdateIntro", words.UpdateIntro, w.normal, 564, 42},
				{"Working", words.Working, w.normal, 564, 40},
				{"Ready", words.Ready, w.normal, 564, 40},
				{"VersionLine", fmt.Sprintf(words.VersionLine, "10.10.10"), w.small, 564, 22},
				{"UpdateLine", fmt.Sprintf(words.UpdateLine, "10.10.10", "10.10.11"), w.small, 564, 22},
				{"RepairLine", fmt.Sprintf(words.RepairLine, "10.10.10"), w.small, 564, 22},
				{"ScrollHint", words.ScrollHint, w.small, 564, 20},
				{"AcceptHint", words.AcceptHint, w.small, 564, 20},
				{"Space", fmt.Sprintf(words.Space, "999 MB", "99999 GB", "C:"), w.small, 564, 20},
				{"Finishing", fmt.Sprintf(words.Finishing, 100), w.small, 564, 24},
				{"ManageHint", words.ManageHint, w.small, 564, 40},
				{"BackupHint", words.BackupHint, w.small, 564, 40},
				{"ShortcutHint", words.ShortcutHint, w.small, 564, 40},
			} {
				got := w.measure(item.font, item.text, int32(w.px(item.width)), 0x10)
				if got.right > int32(w.px(item.width)) || got.bottom > int32(w.px(item.height)) {
					t.Errorf("%s at %v: %s needs %dx%d, has %dx%d", language.Code, scale, item.name, got.right, got.bottom, w.px(item.width), w.px(item.height))
				}
			}
			for _, line := range []struct {
				name, text string
				font       uintptr
				width      int
			}{
				{"Accept", words.Accept, w.normal, 532}, {"Desktop", words.Desktop, w.normal, 532},
				{"StartMenu", words.StartMenu, w.normal, 532}, {"Setup", words.Setup, w.normal, 215},
				{"Name", words.Name + " ▾", w.small, 136}, {"Install", words.Install, w.title, 564},
				{"Update", words.Update, w.title, 564}, {"Installing", words.Installing, w.title, 564},
				{"Updating", words.Updating, w.title, 564},
			} {
				if got := w.textWidth(line.font, line.text); got > line.width {
					t.Errorf("%s at %v: %s is %d wide, has %d", language.Code, scale, line.name, got, line.width)
				}
			}
			if left := 592 - w.buttonWidth(148, words.Install, words.Update, words.Repair) - 12 - w.buttonWidth(92, words.Cancel); left < 28 {
				t.Errorf("%s at %v: the bottom buttons start at %d", language.Code, scale, left)
			}
		}
		for _, font := range []uintptr{w.normal, w.small, w.title} {
			deleteObject.Call(font)
		}
	}
}
