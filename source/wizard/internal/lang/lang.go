// Package lang holds the words SkyTune Setup and the uninstaller show.
package lang

import (
	_ "embed"
	"strings"
)

// Strings is one language. A test checks that every language fills in every field
// and keeps the same %s placeholders as English.
type Strings struct {
	Code, Name string

	// Window and buttons.
	WindowTitle, Setup, CloseSetup, Language string
	Install, Update, Repair                  string
	Cancel, Close, Browse, Change, Open      string

	// Choices page.
	Intro, UpdateIntro             string
	VersionLine                    string // version
	UpdateLine                     string // installed version, new version
	RepairLine                     string // installed version
	ScrollHint, AcceptHint, Accept string
	Shortcuts, Desktop, StartMenu  string
	Location, ChooseFolder         string
	Space                          string // size, free space, drive

	// Progress and finish pages.
	Installing, Updating, Installed      string
	Working, Copying, Finishing, Ready   string
	ManageHint, BackupHint, ShortcutHint string

	// Problems the user can fix.
	RunningPrompt, StillRunning      string
	NoSpace                          string // drive
	NeedFullPath, NeedSubfolder      string
	NeedPlainFolder, NeedEmptyFolder string
	FilesInUse, FolderBlocked        string
	InstallFailed, OpenFailed        string

	// Uninstaller.
	UninstallTitle, UninstallAsk, UninstallDone, UninstallFailed string

	// Shown above a translated agreement. Empty for English.
	TermsNote string
	terms     string
}

//go:embed terms/en.txt
var termsEN string

//go:embed terms/de.txt
var termsDE string

//go:embed terms/fr.txt
var termsFR string

//go:embed terms/it.txt
var termsIT string

//go:embed terms/es.txt
var termsES string

//go:embed terms/pt.txt
var termsPT string

//go:embed terms/nl.txt
var termsNL string

// All lists the languages in the order the picker shows them.
var All = []*Strings{&english, &german, &french, &italian, &spanish, &portuguese, &dutch}

// Agreement returns the terms. A translation is followed by the English original.
func (s *Strings) Agreement() string {
	clean := func(text string) string { return strings.TrimSpace(strings.ReplaceAll(text, "\r\n", "\n")) }
	if s.Code == "en" {
		return clean(termsEN)
	}
	return s.TermsNote + "\n\n" + clean(s.terms) + "\n\n----------\n\n" + clean(termsEN)
}

// Find matches a code such as "de", "de-AT" or "pt_BR". It returns nil when SkyTune has no such language.
func Find(code string) *Strings {
	primary, _, _ := strings.Cut(strings.ReplaceAll(strings.ToLower(strings.TrimSpace(code)), "_", "-"), "-")
	for _, language := range All {
		if language.Code == primary {
			return language
		}
	}
	return nil
}

// Pick returns the first known language among the codes, or English.
func Pick(codes ...string) *Strings {
	for _, code := range codes {
		if language := Find(code); language != nil {
			return language
		}
	}
	return &english
}
