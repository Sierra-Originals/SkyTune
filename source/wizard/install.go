package main

import (
	"archive/zip"
	"bytes"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"golang.org/x/sys/windows"
	"skytune.local/setup/internal/installstate"
	"skytune.local/setup/internal/lang"
)

const installMarker = installstate.Marker

type installResult struct {
	executable      string
	previous        string
	missingShortcut bool
}

var release = installstate.Manifest{App: "SkyTune", Version: "4.1.2", Terms: "2.0"}

// words is the language setup is shown in.
var words = lang.Pick("en")

// packageSize is the space the unpacked app needs.
var packageSize = sync.OnceValue(func() uint64 {
	archive, err := zip.NewReader(bytes.NewReader(packageZIP), int64(len(packageZIP)))
	if err != nil {
		return 0
	}
	var total uint64
	for _, item := range archive.File {
		total += item.UncompressedSize64
	}
	return total
})

func installTarget(raw string) (string, error) {
	if !filepath.IsAbs(raw) {
		return "", errors.New(words.NeedFullPath)
	}
	target := filepath.Clean(raw)
	if target == filepath.Dir(target) {
		return "", errors.New(words.NeedSubfolder)
	}
	info, err := os.Lstat(target)
	if os.IsNotExist(err) {
		return target, nil
	}
	if err != nil {
		return "", err
	}
	if !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
		return "", errors.New(words.NeedPlainFolder)
	}
	entries, err := os.ReadDir(target)
	if err != nil || len(entries) == 0 {
		return target, err
	}
	if _, err := installstate.Read(target); err != nil {
		return "", errors.New(words.NeedEmptyFolder)
	}
	return target, nil
}

func unpackApp(payload []byte, stage string, progress func(int)) error {
	archive, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		return fmt.Errorf("could not open the application package: %w", err)
	}
	seen := make(map[string]bool, len(archive.File))
	const maximum = 750 * 1024 * 1024
	var total, written uint64
	for _, item := range archive.File {
		if item.UncompressedSize64 > maximum-total {
			return errors.New("The application package exceeds its expected size.")
		}
		total += item.UncompressedSize64
	}
	for _, item := range archive.File {
		name := strings.TrimSuffix(item.Name, "/")
		if !filepath.IsLocal(filepath.FromSlash(name)) || strings.ContainsAny(name, "\\:") || item.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("invalid file in the application package: %q", name)
		}
		target := filepath.Join(stage, filepath.FromSlash(name))
		relative, err := filepath.Rel(stage, target)
		if err != nil || relative == "." || !filepath.IsLocal(relative) {
			return fmt.Errorf("invalid application package path: %q", name)
		}
		key := strings.ToLower(relative)
		if seen[key] {
			return fmt.Errorf("duplicate application package path: %q", name)
		}
		seen[key] = true
		if item.FileInfo().IsDir() {
			if err := os.MkdirAll(target, 0755); err != nil {
				return err
			}
			continue
		}
		if err := extractFile(item, target); err != nil {
			return fmt.Errorf("could not install %s: %w", name, err)
		}
		written += item.UncompressedSize64
		if progress != nil && total > 0 {
			progress(int(written * 96 / total))
		}
	}
	for _, name := range []string{"SkyTune.exe", installstate.Uninstaller, "resources/app/package.json", "resources/trimline/Trimline.exe", "resources/capture/SkyTunePresentMon.exe", "resources/capture/SkyTuneHook.dll", "resources/capture/SkyTuneCapture.exe"} {
		info, err := os.Stat(filepath.Join(stage, filepath.FromSlash(name)))
		if err != nil || !info.Mode().IsRegular() || info.Size() == 0 {
			return fmt.Errorf("the application package is missing %s", name)
		}
	}
	return nil
}

func extractFile(item *zip.File, target string) error {
	if err := os.MkdirAll(filepath.Dir(target), 0755); err != nil {
		return err
	}
	input, err := item.Open()
	if err != nil {
		return err
	}
	defer input.Close()
	output, err := os.OpenFile(target, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		return err
	}
	written, copyErr := io.Copy(output, io.LimitReader(input, int64(item.UncompressedSize64)+1))
	closeErr := output.Close()
	if copyErr == nil && uint64(written) != item.UncompressedSize64 {
		copyErr = errors.New("unexpected file size")
	}
	return errors.Join(copyErr, closeErr)
}

func renameInstall(from, to string) error {
	for attempt := 0; ; attempt++ {
		err := os.Rename(from, to)
		locked := errors.Is(err, windows.ERROR_ACCESS_DENIED) || errors.Is(err, windows.ERROR_SHARING_VIOLATION) || errors.Is(err, windows.ERROR_LOCK_VIOLATION)
		if err == nil || !locked || attempt == 9 {
			return err
		}
		time.Sleep(300 * time.Millisecond)
	}
}

func install(payload []byte, requested string, progress func(int), register func(string, installstate.Manifest) error) (installResult, error) {
	target, err := installTarget(requested)
	if err != nil {
		return installResult{}, err
	}
	parent := filepath.Dir(target)
	if err := os.MkdirAll(parent, 0755); err != nil {
		return installResult{}, err
	}
	parent, err = filepath.EvalSymlinks(parent)
	if err != nil {
		return installResult{}, err
	}
	target = filepath.Join(parent, filepath.Base(target))
	if register != nil {
		unlock, err := installstate.Lock(target)
		if err != nil {
			return installResult{}, err
		}
		defer unlock()
	}
	stage, err := os.MkdirTemp(parent, ".skytune-stage-")
	if err != nil {
		return installResult{}, err
	}
	defer func() {
		// Only remove the staging directory created by this installer in the verified parent.
		if filepath.Dir(stage) == parent && strings.HasPrefix(filepath.Base(stage), ".skytune-stage-") {
			_ = os.RemoveAll(stage)
		}
	}()
	if err := unpackApp(payload, stage, progress); err != nil {
		return installResult{}, err
	}
	manifest, err := installstate.Write(stage, release)
	if err != nil {
		return installResult{}, err
	}
	if _, err := installTarget(target); err != nil {
		return installResult{}, err
	}
	result := installResult{executable: filepath.Join(target, "SkyTune.exe")}
	if entries, err := os.ReadDir(target); err == nil {
		if len(entries) == 0 {
			if err := os.Remove(target); err != nil {
				return installResult{}, err
			}
		} else {
			result.previous = target + ".previous-" + time.Now().Format("20060102-150405.000000")
			if err := renameInstall(target, result.previous); err != nil {
				return installResult{}, errors.New(words.FilesInUse)
			}
		}
	} else if !os.IsNotExist(err) {
		return installResult{}, err
	}
	if err := renameInstall(stage, target); err != nil {
		if result.previous != "" {
			if recovery := renameInstall(result.previous, target); recovery != nil {
				return installResult{}, fmt.Errorf("install failed: %w. Your previous install is at %s (restore failed: %v)", err, result.previous, recovery)
			}
		}
		return installResult{}, errors.New(words.FolderBlocked)
	}
	if register != nil {
		if err := register(target, manifest); err != nil {
			if recovery := renameInstall(target, stage); recovery != nil {
				return installResult{}, errors.Join(err, fmt.Errorf("SkyTune remains at %s: %w", target, recovery))
			}
			if result.previous != "" {
				if recovery := renameInstall(result.previous, target); recovery != nil {
					return installResult{}, errors.Join(err, fmt.Errorf("previous installation is at %s: %w", result.previous, recovery))
				}
				if old, readErr := installstate.Read(target); readErr == nil && old.ID != "" {
					return installResult{}, errors.Join(err, register(target, old))
				}
			}
			return installResult{}, fmt.Errorf("could not register SkyTune in Windows Settings: %w", err)
		}
	}
	if result.previous != "" {
		pruneBackups(target, result.previous)
	}
	if progress != nil {
		progress(100)
	}
	return result, nil
}

// pruneBackups removes older installer-created backups beside the install folder, keeping the newest.
func pruneBackups(target, keep string) int {
	parent := filepath.Dir(target)
	prefix := filepath.Base(target) + ".previous-"
	entries, err := os.ReadDir(parent)
	if err != nil {
		return 0
	}
	removed := 0
	for _, entry := range entries {
		if !entry.IsDir() || !strings.HasPrefix(entry.Name(), prefix) {
			continue
		}
		folder := filepath.Join(parent, entry.Name())
		if folder == keep {
			continue
		}
		manifest, err := installstate.Read(folder)
		if err != nil || manifest.App != "SkyTune" {
			continue
		}
		if os.RemoveAll(folder) == nil {
			removed++
		}
	}
	return removed
}
