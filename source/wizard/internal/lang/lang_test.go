package lang

import (
	"reflect"
	"regexp"
	"slices"
	"strings"
	"testing"
)

var verbs = regexp.MustCompile(`%[a-z%]`)

func TestEveryLanguageIsComplete(t *testing.T) {
	want := reflect.ValueOf(english)
	for _, language := range All {
		got := reflect.ValueOf(*language)
		for i := range want.NumField() {
			field := want.Type().Field(i)
			if !field.IsExported() || (field.Name == "TermsNote" && language.Code == "en") {
				continue
			}
			text := got.Field(i).String()
			if strings.TrimSpace(text) == "" {
				t.Errorf("%s: %s is empty", language.Code, field.Name)
			}
			if a, b := verbs.FindAllString(want.Field(i).String(), -1), verbs.FindAllString(text, -1); !slices.Equal(a, b) {
				t.Errorf("%s: %s has %v, English has %v", language.Code, field.Name, b, a)
			}
		}
	}
}

func TestTermsMatchTheEnglishVersion(t *testing.T) {
	paragraphs := strings.Count(english.Agreement(), "\n\n")
	for _, language := range All[1:] {
		if got := strings.Count(strings.TrimSpace(strings.ReplaceAll(language.terms, "\r\n", "\n")), "\n\n"); got != paragraphs {
			t.Errorf("%s: %d paragraph breaks, English has %d", language.Code, got, paragraphs)
		}
		if !strings.Contains(language.terms, "v2.0") || !strings.HasSuffix(language.Agreement(), english.Agreement()) {
			t.Errorf("%s: wrong terms version or no English original", language.Code)
		}
	}
}

func TestPick(t *testing.T) {
	for code, want := range map[string]string{"de-AT": "de", "pt_BR": "pt", "FR": "fr", "ja-JP": "en", "": "en"} {
		if got := Pick(code).Code; got != want {
			t.Errorf("Pick(%q) = %s, want %s", code, got, want)
		}
	}
	if got := Pick("", "xx", "nl-BE", "de").Code; got != "nl" {
		t.Errorf("Pick should use the first known language, got %s", got)
	}
}
