package main

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	user32dll                    = windows.NewLazySystemDLL("user32.dll")
	procEnumWindows              = user32dll.NewProc("EnumWindows")
	procGetWindowThreadProcessID = user32dll.NewProc("GetWindowThreadProcessId")
	procPostMessageW             = user32dll.NewProc("PostMessageW")
	procMessageBoxW              = user32dll.NewProc("MessageBoxW")
)

var setupLogFile *os.File

func openSetupLog() {
	root, err := os.UserCacheDir()
	if err != nil {
		return
	}
	directory := filepath.Join(root, "SkyTune")
	if os.MkdirAll(directory, 0755) != nil {
		return
	}
	setupLogFile, _ = os.OpenFile(filepath.Join(directory, "setup.log"), os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0644)
}

func setupLog(format string, args ...any) {
	if setupLogFile == nil {
		return
	}
	fmt.Fprintf(setupLogFile, "%s %s\n", time.Now().Format("2006-01-02 15:04:05"), fmt.Sprintf(format, args...))
	_ = setupLogFile.Sync()
}

func closeSetupLog() {
	if setupLogFile != nil {
		_ = setupLogFile.Close()
		setupLogFile = nil
	}
}

func processImage(pid uint32) string {
	handle, err := windows.OpenProcess(windows.PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
	if err != nil {
		return ""
	}
	defer windows.CloseHandle(handle)
	buffer := make([]uint16, 1024)
	size := uint32(len(buffer))
	if err := windows.QueryFullProcessImageName(handle, 0, &buffer[0], &size); err != nil {
		return ""
	}
	return windows.UTF16ToString(buffer[:size])
}

func skyTuneProcesses(target string) []uint32 {
	snapshot, err := windows.CreateToolhelp32Snapshot(windows.TH32CS_SNAPPROCESS, 0)
	if err != nil {
		return nil
	}
	defer windows.CloseHandle(snapshot)
	var entry windows.ProcessEntry32
	entry.Size = uint32(unsafe.Sizeof(entry))
	var pids []uint32
	prefix := strings.ToLower(filepath.Clean(target)) + string(os.PathSeparator)
	for err = windows.Process32First(snapshot, &entry); err == nil; err = windows.Process32Next(snapshot, &entry) {
		if !strings.EqualFold(windows.UTF16ToString(entry.ExeFile[:]), "SkyTune.exe") {
			continue
		}
		if strings.HasPrefix(strings.ToLower(processImage(entry.ProcessID)), prefix) {
			pids = append(pids, entry.ProcessID)
		}
	}
	return pids
}

var closeWindowCallback = syscall.NewCallback(func(hwnd uintptr, lparam uintptr) uintptr {
	var pid uint32
	procGetWindowThreadProcessID.Call(hwnd, uintptr(unsafe.Pointer(&pid)))
	if pid == uint32(lparam) {
		procPostMessageW.Call(hwnd, 0x0010, 0, 0)
	}
	return 1
})

func closeSkyTune(target string, prompt bool, hwnd uintptr) error {
	pids := skyTuneProcesses(target)
	if len(pids) == 0 {
		return nil
	}
	if prompt {
		text, _ := windows.UTF16PtrFromString(words.RunningPrompt)
		title, _ := windows.UTF16PtrFromString(words.WindowTitle)
		result, _, _ := procMessageBoxW.Call(hwnd, uintptr(unsafe.Pointer(text)), uintptr(unsafe.Pointer(title)), 0x31)
		if result != 1 {
			return errors.New(words.StillRunning)
		}
	}
	for _, pid := range pids {
		procEnumWindows.Call(closeWindowCallback, uintptr(pid))
	}
	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		if len(skyTuneProcesses(target)) == 0 {
			return nil
		}
		time.Sleep(150 * time.Millisecond)
	}
	if !prompt {
		return errors.New(words.StillRunning)
	}
	for _, pid := range skyTuneProcesses(target) {
		if handle, err := windows.OpenProcess(windows.PROCESS_TERMINATE, false, pid); err == nil {
			_ = windows.TerminateProcess(handle, 1)
			windows.CloseHandle(handle)
		}
	}
	time.Sleep(300 * time.Millisecond)
	if len(skyTuneProcesses(target)) != 0 {
		return errors.New(words.StillRunning)
	}
	return nil
}

// freeSpace reports the drive a folder is on and the space the user can still use there.
func freeSpace(target string) (string, uint64, bool) {
	probe := filepath.Clean(target)
	for {
		if _, err := os.Stat(probe); err == nil {
			break
		}
		parent := filepath.Dir(probe)
		if parent == probe {
			break
		}
		probe = parent
	}
	volume := filepath.VolumeName(probe)
	if volume == "" {
		return "", 0, false
	}
	pointer, err := windows.UTF16PtrFromString(volume + string(os.PathSeparator))
	if err != nil {
		return "", 0, false
	}
	var available, total, free uint64
	if err := windows.GetDiskFreeSpaceEx(pointer, &available, &total, &free); err != nil {
		return "", 0, false
	}
	return volume, available, true
}

func checkSpace(target string) error {
	const required = 700 * 1024 * 1024
	if volume, available, ok := freeSpace(target); ok && available < required {
		return fmt.Errorf(words.NoSpace, volume)
	}
	return nil
}
