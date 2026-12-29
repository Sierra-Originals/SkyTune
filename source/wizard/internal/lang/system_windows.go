package lang

import "golang.org/x/sys/windows"

// System returns the language Windows itself is shown in, such as "de-DE".
func System() string {
	languages, err := windows.GetUserPreferredUILanguages(windows.MUI_LANGUAGE_NAME)
	if err != nil || len(languages) == 0 {
		return ""
	}
	return languages[0]
}
