package installstate

import (
	"crypto/rand"
	"encoding/json"
	"errors"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

const (
	Marker      = ".skytune-install.json"
	Uninstaller = "SkyTuneUninstall.exe"
)

type Manifest struct {
	App      string   `json:"app"`
	Version  string   `json:"version"`
	Terms    string   `json:"terms_version,omitempty"`
	Language string   `json:"language,omitempty"`
	ID       string   `json:"install_id,omitempty"`
	Files    []string `json:"files,omitempty"`
	SizeKB   uint64   `json:"size_kb,omitempty"`
}

func Read(folder string) (Manifest, error) {
	var manifest Manifest
	marker := filepath.Join(folder, Marker)
	info, err := os.Lstat(marker)
	if err != nil {
		return manifest, err
	}
	if !info.Mode().IsRegular() || info.Size() > 128*1024 {
		return manifest, errors.New("invalid SkyTune installation record")
	}
	data, err := os.ReadFile(marker)
	if err != nil {
		return manifest, err
	}
	if err := json.Unmarshal(data, &manifest); err != nil {
		return manifest, err
	}
	if manifest.App != "SkyTune" || manifest.Version == "" {
		return manifest, errors.New("invalid SkyTune installation record")
	}
	return manifest, nil
}

func Write(folder string, manifest Manifest) (Manifest, error) {
	manifest.ID = rand.Text()
	var total uint64
	err := filepath.WalkDir(folder, func(path string, entry fs.DirEntry, err error) error {
		if err != nil || entry.IsDir() {
			return err
		}
		relative, err := filepath.Rel(folder, path)
		if err != nil {
			return err
		}
		info, err := entry.Info()
		if err != nil {
			return err
		}
		manifest.Files = append(manifest.Files, relative)
		total += uint64(info.Size())
		return nil
	})
	if err != nil {
		return manifest, err
	}
	manifest.SizeKB = (total + 1023) / 1024
	data, err := json.Marshal(manifest)
	if err != nil {
		return manifest, err
	}
	return manifest, os.WriteFile(filepath.Join(folder, Marker), data, 0644)
}

func ManagedFiles(manifest Manifest) ([]string, error) {
	if manifest.ID == "" || len(manifest.Files) == 0 {
		return nil, errors.New("run the latest SkyTune Setup to repair this installation first")
	}
	files := make([]string, 0, len(manifest.Files))
	hasApp, hasUninstaller := false, false
	for _, file := range manifest.Files {
		if !filepath.IsLocal(file) || filepath.Clean(file) != file || file == "." || strings.EqualFold(file, Marker) {
			return nil, errors.New("invalid file in the SkyTune installation record")
		}
		switch {
		case strings.EqualFold(file, "SkyTune.exe"):
			hasApp = true
		case strings.EqualFold(file, Uninstaller):
			hasUninstaller = true
		default:
			files = append(files, file)
		}
	}
	if !hasApp || !hasUninstaller {
		return nil, errors.New("incomplete SkyTune installation record")
	}
	return append([]string{"SkyTune.exe"}, files...), nil
}
