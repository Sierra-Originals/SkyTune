package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
	"skytune.local/setup/internal/installstate"
	"skytune.local/setup/internal/lang"
)

// words is the language chosen during setup, or the Windows language.
var words = lang.Pick(lang.System())

func messageBox(text string, flags uintptr) uintptr {
	contents, _ := windows.UTF16PtrFromString(text)
	title, _ := windows.UTF16PtrFromString(words.UninstallTitle)
	button, _, _ := windows.NewLazySystemDLL("user32.dll").NewProc("MessageBoxW").Call(
		0, uintptr(unsafe.Pointer(contents)), uintptr(unsafe.Pointer(title)), flags)
	return button
}

func main() {
	args := os.Args[1:]
	quiet := len(args) > 0 && args[len(args)-1] == "--quiet"
	if quiet {
		args = args[:len(args)-1]
	}
	if err := run(args, quiet); err != nil {
		fmt.Fprintln(os.Stderr, err)
		if !quiet {
			messageBox(words.UninstallFailed+"\n\n"+err.Error(), 0x10)
		}
		os.Exit(1)
	}
}

func run(args []string, quiet bool) error {
	executable, err := os.Executable()
	if err != nil {
		return err
	}
	if len(args) == 4 && args[0] == "--worker" {
		if !strings.HasPrefix(filepath.Base(filepath.Dir(executable)), "skytune-uninstall-") {
			return errors.New("invalid uninstall worker")
		}
		pid, err := strconv.ParseUint(args[3], 10, 32)
		if err != nil || pid == 0 {
			return errors.New("invalid uninstall process")
		}
		if manifest, err := installstate.Read(args[1]); err == nil {
			words = lang.Pick(manifest.Language, lang.System())
		}
		if err := waitForExit(uint32(pid)); err != nil {
			return err
		}
		if err := uninstall(args[1], args[2]); err != nil {
			return err
		}
		if !quiet {
			messageBox(words.UninstallDone, 0x40)
		}
		return nil
	}
	if len(args) != 0 {
		return errors.New("invalid uninstall arguments")
	}
	folder, err := filepath.EvalSymlinks(filepath.Dir(executable))
	if err != nil {
		return err
	}
	manifest, err := installstate.Read(folder)
	if err != nil {
		return err
	}
	words = lang.Pick(manifest.Language, lang.System())
	if _, err := installstate.ManagedFiles(manifest); err != nil {
		return err
	}
	if err := installstate.Verify(folder, manifest); err != nil {
		return err
	}
	if !quiet && messageBox(words.UninstallAsk, 0x124) != 6 {
		return nil
	}
	return startWorker(executable, folder, manifest.ID, quiet)
}

func startWorker(executable, folder, id string, quiet bool) error {
	temp, err := os.MkdirTemp("", "skytune-uninstall-")
	if err != nil {
		return err
	}
	worker := filepath.Join(temp, installstate.Uninstaller)
	started := false
	defer func() {
		if !started {
			_ = os.Remove(worker)
			_ = os.Remove(temp)
		}
	}()
	input, err := os.Open(executable)
	if err != nil {
		return err
	}
	defer input.Close()
	output, err := os.OpenFile(worker, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0700)
	if err != nil {
		return err
	}
	_, copyErr := io.Copy(output, input)
	if err := errors.Join(copyErr, output.Close()); err != nil {
		return err
	}
	args := []string{"--worker", folder, id, strconv.Itoa(os.Getpid())}
	if quiet {
		args = append(args, "--quiet")
	}
	process := exec.Command(worker, args...)
	process.Dir = temp
	process.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	if err := process.Start(); err != nil {
		return err
	}
	started = true
	return process.Process.Release()
}

func waitForExit(pid uint32) error {
	parent, err := windows.OpenProcess(windows.SYNCHRONIZE, false, pid)
	if errors.Is(err, windows.ERROR_INVALID_PARAMETER) {
		return nil // The launcher already exited.
	}
	if err != nil {
		return err
	}
	defer windows.CloseHandle(parent)
	state, err := windows.WaitForSingleObject(parent, 10000)
	if err != nil || state != windows.WAIT_OBJECT_0 {
		return errors.New("the SkyTune uninstall launcher did not close; try again")
	}
	return nil
}

func uninstall(folder, expectedID string) error {
	resolved, err := filepath.EvalSymlinks(folder)
	if err != nil || !filepath.IsAbs(folder) || folder == filepath.Dir(folder) || !strings.EqualFold(resolved, folder) {
		return errors.New("invalid SkyTune installation folder")
	}
	unlock, err := installstate.Lock(folder)
	if err != nil {
		return err
	}
	defer unlock()
	manifest, err := installstate.Read(folder)
	if err != nil {
		return err
	}
	if manifest.ID != expectedID {
		return errors.New("this SkyTune installation was updated; start uninstall again from Settings")
	}
	if err := installstate.Verify(folder, manifest); err != nil {
		return err
	}
	files, err := installstate.ManagedFiles(manifest)
	if err != nil {
		return err
	}
	root, err := os.OpenRoot(folder)
	if err != nil {
		return err
	}
	defer root.Close()
	dirs := make(map[string]bool)
	for _, file := range files {
		for dir := filepath.Dir(file); dir != "."; dir = filepath.Dir(dir) {
			dirs[dir] = true
		}
		if err := removeFile(root, file); err != nil {
			return fmt.Errorf("%s\n\n%w", words.FilesInUse, err)
		}
	}
	if err := removeShortcuts(folder); err != nil {
		return fmt.Errorf("could not remove the SkyTune shortcuts: %w", err)
	}
	if err := installstate.Unregister(folder, manifest); err != nil {
		return err
	}
	if err := removeFile(root, installstate.Uninstaller); err != nil {
		return err
	}
	if err := removeFile(root, installstate.Marker); err != nil {
		return err
	}
	ordered := make([]string, 0, len(dirs))
	for dir := range dirs {
		ordered = append(ordered, dir)
	}
	sort.Sort(sort.Reverse(sort.StringSlice(ordered)))
	for _, dir := range ordered {
		_ = root.Remove(dir) // Leave directories containing files the user added.
	}
	root.Close()
	_ = os.Remove(folder) // Only removes a now-empty install folder.
	removeBackups(folder)
	return nil
}

// removeBackups removes installer-created previous-version folders beside the install folder.
func removeBackups(folder string) {
	parent := filepath.Dir(folder)
	prefix := filepath.Base(folder) + ".previous-"
	entries, err := os.ReadDir(parent)
	if err != nil {
		return
	}
	for _, entry := range entries {
		if !entry.IsDir() || !strings.HasPrefix(entry.Name(), prefix) {
			continue
		}
		backup := filepath.Join(parent, entry.Name())
		manifest, err := installstate.Read(backup)
		if err != nil || manifest.App != "SkyTune" {
			continue
		}
		_ = os.RemoveAll(backup)
	}
}

func removeFile(root *os.Root, file string) error {
	info, err := root.Lstat(file)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	if !info.Mode().IsRegular() {
		return fmt.Errorf("%s is not a regular installed file", file)
	}
	return root.Remove(file)
}

func removeShortcuts(folder string) error {
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	script := `$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$start = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\SkyTune.lnk'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$paths = @($start)
if ($desktop) { $paths += Join-Path $desktop 'SkyTune.lnk' }
foreach ($path in $paths) {
    if ((Test-Path -LiteralPath $path -PathType Leaf) -and
        $shell.CreateShortcut($path).TargetPath -eq $env:SKYTUNE_REMOVE_SHORTCUT_TARGET) {
        Remove-Item -LiteralPath $path -Force
    }
}`
	command := exec.CommandContext(ctx, "powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script)
	command.Env = append(os.Environ(), "SKYTUNE_REMOVE_SHORTCUT_TARGET="+filepath.Join(folder, "SkyTune.exe"))
	command.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	return command.Run()
}
