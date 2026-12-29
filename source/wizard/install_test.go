package main

import (
	"archive/zip"
	"bytes"
	"errors"
	"os"
	"path/filepath"
	"testing"

	"skytune.local/setup/internal/installstate"
)

func appPackage(t *testing.T, version string, extra ...string) []byte {
	t.Helper()
	var content bytes.Buffer
	archive := zip.NewWriter(&content)
	files := []string{"SkyTune.exe", installstate.Uninstaller, "resources/app/package.json", "resources/trimline/Trimline.exe", "resources/capture/SkyTunePresentMon.exe", "resources/capture/SkyTuneHook.dll", "resources/capture/SkyTuneCapture.exe"}
	for _, name := range append(files, extra...) {
		entry, err := archive.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := entry.Write([]byte(version)); err != nil {
			t.Fatal(err)
		}
	}
	if err := archive.Close(); err != nil {
		t.Fatal(err)
	}
	return content.Bytes()
}

func TestSetupArgumentsParseFlags(t *testing.T) {
	got := setupArguments([]string{"/S", `/D=C:\Games\SkyTune`, "/R", "/lang=de-AT"}, "fallback")
	if want := (setupOptions{silent: true, relaunch: true, location: `C:\Games\SkyTune`, language: "de-AT"}); got != want {
		t.Fatalf("unexpected arguments: %+v", got)
	}
	if got := setupArguments(nil, "fallback"); got != (setupOptions{location: "fallback"}) {
		t.Fatalf("unexpected defaults: %+v", got)
	}
}

func TestLanguageOrder(t *testing.T) {
	defer useLanguage(words)
	folder := t.TempDir()
	if _, err := installstate.Write(folder, installstate.Manifest{App: "SkyTune", Version: "1", Language: "fr"}); err != nil {
		t.Fatal(err)
	}
	chooseLanguage("", folder)
	if words.Code != "fr" || release.Language != "fr" {
		t.Fatalf("setup should reuse the last language, got %s", words.Code)
	}
	chooseLanguage("nl", folder)
	if words.Code != "nl" {
		t.Fatalf("/LANG should win, got %s", words.Code)
	}
}

func TestInstallAndUpgradeKeepPreviousApp(t *testing.T) {
	target := filepath.Join(t.TempDir(), "SkyTune with spaces")
	if _, err := install(appPackage(t, "original"), target, nil, nil); err != nil {
		t.Fatal(err)
	}
	var progress []int
	result, err := install(appPackage(t, "updated"), target, func(percent int) { progress = append(progress, percent) }, nil)
	if err != nil || result.previous == "" {
		t.Fatalf("upgrade result %+v, error %v", result, err)
	}
	if len(progress) == 0 || progress[len(progress)-1] != 100 {
		t.Fatalf("installer did not report completion: %v", progress)
	}
	for filename, expected := range map[string]string{result.executable: "updated", filepath.Join(result.previous, "SkyTune.exe"): "original"} {
		actual, err := os.ReadFile(filename)
		if err != nil || string(actual) != expected {
			t.Fatalf("file %s contains %q, error %v", filename, actual, err)
		}
	}
}

func TestUpgradePrunesOlderBackups(t *testing.T) {
	root := t.TempDir()
	target := filepath.Join(root, "SkyTune")
	if _, err := install(appPackage(t, "original"), target, nil, nil); err != nil {
		t.Fatal(err)
	}
	first, err := install(appPackage(t, "updated"), target, nil, nil)
	if err != nil || first.previous == "" {
		t.Fatalf("first upgrade %+v, error %v", first, err)
	}
	unrelated := filepath.Join(root, "SkyTune.previous-not-ours")
	if err := os.Mkdir(unrelated, 0755); err != nil {
		t.Fatal(err)
	}
	second, err := install(appPackage(t, "latest"), target, nil, nil)
	if err != nil || second.previous == "" {
		t.Fatalf("second upgrade %+v, error %v", second, err)
	}
	if _, err := os.Stat(first.previous); !os.IsNotExist(err) {
		t.Fatalf("older backup was not removed: %v", err)
	}
	if data, err := os.ReadFile(filepath.Join(second.previous, "SkyTune.exe")); err != nil || string(data) != "updated" {
		t.Fatalf("newest backup %q, error %v", data, err)
	}
	if _, err := os.Stat(unrelated); err != nil {
		t.Fatalf("unrelated folder was removed: %v", err)
	}
}

func TestSetupRejectsUnownedDirectoryAndPathTraversal(t *testing.T) {
	root := t.TempDir()
	target := filepath.Join(root, "setup-target")
	if _, err := install(appPackage(t, "test", "../unexpected.txt"), target, nil, nil); err == nil {
		t.Fatal("installer accepted application data outside the destination")
	}
	if _, err := os.Stat(filepath.Join(root, "unexpected.txt")); !os.IsNotExist(err) {
		t.Fatalf("unexpected installer output: %v", err)
	}
	if err := os.Mkdir(target, 0755); err != nil {
		t.Fatal(err)
	}
	personal := filepath.Join(target, "keep.txt")
	if err := os.WriteFile(personal, []byte("keep"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := install(appPackage(t, "test"), target, nil, nil); err == nil {
		t.Fatal("installer accepted a populated folder it did not own")
	}
	if data, err := os.ReadFile(personal); err != nil || string(data) != "keep" {
		t.Fatalf("personal data %q, error %v", data, err)
	}
}

func TestFailedRegistrationRestoresPreviousInstallation(t *testing.T) {
	target := filepath.Join(t.TempDir(), "SkyTune")
	if _, err := install(appPackage(t, "original"), target, nil, nil); err != nil {
		t.Fatal(err)
	}
	original, err := installstate.Read(target)
	if err != nil {
		t.Fatal(err)
	}
	failed := errors.New("cannot write uninstall registry entry")
	if _, err := install(appPackage(t, "updated"), target, nil, func(_ string, manifest installstate.Manifest) error {
		if manifest.ID == original.ID {
			return nil
		}
		return failed
	}); !errors.Is(err, failed) {
		t.Fatalf("expected registration error, got %v", err)
	}
	file, err := os.ReadFile(filepath.Join(target, "SkyTune.exe"))
	if err != nil || string(file) != "original" {
		t.Fatalf("did not restore previous installation: %q, %v", file, err)
	}
}
