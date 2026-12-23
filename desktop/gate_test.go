package main

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestGate(t *testing.T) {
	site := t.TempDir()
	os.WriteFile(filepath.Join(site, "home.html"), []byte("HOME"), 0o600)
	s := &webSrv{dir: t.TempDir(), rooms: map[string]*Store{}, misses: map[string]int{}, fresh: map[string]int{}}
	h := s.handler(site)
	do := func(method, path, code string, c *http.Cookie) *httptest.ResponseRecorder {
		r := httptest.NewRequest(method, path, strings.NewReader("{}"))
		r.Header.Set("X-K", code)
		if c != nil {
			r.AddCookie(c)
		}
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		return w
	}
	closed := func(c *http.Cookie) {
		t.Helper()
		for _, p := range []string{"/", "/app", "/download/OmGraph.exe", "/download/OmGraph.apk"} {
			if w := do("GET", p, "", c); w.Code != 401 || strings.Contains(w.Body.String(), "HOME") {
				t.Fatalf("%s open: %d", p, w.Code)
			}
		}
	}
	// No owner code set: nobody gets in, not even with an empty code or cookie.
	closed(nil)
	closed(&http.Cookie{Name: "om", Value: s.cookie()})
	if do("POST", "/login", "", nil).Code != 403 || do("POST", "/api/sync?create=1", "ABCD2345", nil).Code != 403 {
		t.Fatal("open without an owner code")
	}
	s.owner = "ABCD2345"
	closed(nil)
	closed(&http.Cookie{Name: "om", Value: "guess"})
	if do("POST", "/login", "ZZZZ2345", nil).Code != 403 || do("POST", "/api/sync?create=1", "ZZZZ2345", nil).Code != 403 {
		t.Fatal("wrong code accepted")
	}
	in := do("POST", "/login", "abcd-2345", nil)
	if in.Code != 200 || len(in.Result().Cookies()) != 1 {
		t.Fatal("owner cannot sign in")
	}
	c := in.Result().Cookies()[0]
	if w := do("GET", "/", "", c); w.Body.String() != "HOME" {
		t.Fatal("owner sees no page")
	}
	if do("POST", "/api/sync?create=1", "ABCD2345", nil).Code != 200 {
		t.Fatal("owner cannot sync")
	}
	s.owner = "NEWCODE2" // changing the code signs everyone out
	closed(c)
}
