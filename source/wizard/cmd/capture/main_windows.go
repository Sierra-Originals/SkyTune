// The elevated recorder runs one fixed, verified SkyTune Capture tool for a bounded duration.
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"flag"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"golang.org/x/sys/windows"
)

const (
	injectorHash = "6601bca3ba921c44dd0fd3b6c2b54d9247b3db7eb49f6e70fdbd1d919aa58f0a"
	hookHash     = "440e9db5a353307932f90833c4e0682fc16c3008320b4114a57d9cc8a8529e24"
)

func validProcess(value string) bool {
	if len(value) < 5 || len(value) > 240 || value != strings.TrimSpace(value) || strings.HasPrefix(value, "-") ||
		!strings.HasSuffix(strings.ToLower(value), ".exe") || strings.ContainsAny(value, "<>:\"/\\|?*") {
		return false
	}
	for _, character := range value {
		if character < 32 {
			return false
		}
	}
	return true
}

func fileHash(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()
	hash := sha256.New()
	if _, err := io.Copy(hash, file); err != nil {
		return "", err
	}
	return hex.EncodeToString(hash.Sum(nil)), nil
}

func run() int {
	folder := flag.String("folder", "", "")
	edition := flag.String("edition", "", "")
	gameProcess := flag.String("process", "", "")
	processID := flag.Uint("process-id", 0, "")
	seconds := flag.Int("seconds", 0, "")
	flag.Parse()
	if flag.NArg() != 0 || (*seconds != 30 && *seconds != 60 && *seconds != 90) || uint64(*processID) > 0xFFFFFFFF {
		return 10
	}
	process := map[string]string{"2020": "FlightSimulator.exe", "2024": "FlightSimulator2024.exe"}[*edition]
	if *gameProcess != "" {
		if *edition != "" || !validProcess(*gameProcess) {
			return 10
		}
		process = *gameProcess
	}
	directory, err := filepath.Abs(*folder)
	if err != nil || process == "" || !strings.HasPrefix(filepath.Base(directory), "capture-") ||
		!strings.EqualFold(filepath.Base(filepath.Dir(directory)), "performance") ||
		!strings.EqualFold(filepath.Base(filepath.Dir(filepath.Dir(directory))), "SkyTune") {
		return 10
	}
	for current := directory; ; current = filepath.Dir(current) {
		pointer, err := windows.UTF16PtrFromString(current)
		if err != nil {
			return 10
		}
		attributes, err := windows.GetFileAttributes(pointer)
		if err != nil || attributes&windows.FILE_ATTRIBUTE_REPARSE_POINT != 0 {
			return 10
		}
		if filepath.Dir(current) == current {
			break
		}
	}
	ownExe, err := os.Executable()
	if err != nil {
		return 10
	}
	directoryPath := filepath.Dir(ownExe)
	injector := filepath.Join(directoryPath, "SkyTunePresentMon.exe")
	hook := filepath.Join(directoryPath, "SkyTuneHook.dll")
	if hash, err := fileHash(injector); err != nil || hash != injectorHash {
		return 10
	}
	if hash, err := fileHash(hook); err != nil || hash != hookHash {
		return 10
	}
	errors, err := os.OpenFile(filepath.Join(directory, "capture.log"), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return 10
	}
	defer errors.Close()
	targetOption, targetValue := "--process", process
	if *processID > 0 {
		targetOption, targetValue = "--process-id", flag.Lookup("process-id").Value.String()
	}
	command := exec.Command(injector, "--folder", directory, "--delay", "8", "--seconds", flag.Lookup("seconds").Value.String(),
		targetOption, targetValue)
	command.Stdout, command.Stderr = errors, errors
	command.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	if command.Start() != nil {
		return 10
	}
	defer command.Process.Kill()
	done := make(chan error, 1)
	go func() { done <- command.Wait() }()
	ticker := time.NewTicker(100 * time.Millisecond)
	defer ticker.Stop()
	deadline := time.Now().Add(time.Duration(*seconds+25) * time.Second)
	for {
		select {
		case err := <-done:
			if err != nil {
				return 6
			}
			return 0
		case <-ticker.C:
			_, cancel := os.Stat(filepath.Join(directory, "cancel"))
			if cancel == nil || time.Now().After(deadline) {
				select {
				case <-done:
				case <-time.After(2 * time.Second):
					command.Process.Kill()
					<-done
				}
				return 2
			}
		}
	}
}

func main() { os.Exit(run()) }
