package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func patch(stamp, v string) State {
	a, _ := json.Marshal(stamp)
	b, _ := json.Marshal(v)
	return State{"n": {"t": Cell{a, b}}}
}

func TestStore(t *testing.T) {
	dir := t.TempDir()
	s, _ := openStore(dir)
	if s.Exchange(Req{Srv: "other", Patch: patch("5", "x")}); len(s.State) != 0 {
		t.Fatal("a stranger wrote before reading")
	}
	// A failed save must be reported, then really written by the retry.
	good := s.dir
	s.dir = filepath.Join(dir, "missing")
	q := Req{Srv: s.Srv, Patch: patch("5", "new")}
	if _, err := s.Exchange(q); err == nil {
		t.Fatal("failed save not reported")
	}
	s.dir = good
	if _, err := s.Exchange(q); err != nil {
		t.Fatal(err)
	}
	s2, _ := openStore(dir)
	if string(s2.State["n"]["t"][1]) != `"new"` {
		t.Fatal("retry did not reach the disk")
	}
	s2.Exchange(Req{Srv: s2.Srv, Patch: patch("4", "old")})
	if string(s2.State["n"]["t"][1]) != `"new"` {
		t.Fatal("older edit won")
	}
	// A damaged file is set aside, not overwritten.
	os.WriteFile(filepath.Join(dir, "graph.json"), []byte("{bad"), 0o600)
	if _, err := openStore(dir); err != nil {
		t.Fatal(err)
	}
	if m, _ := filepath.Glob(filepath.Join(dir, "graph.json.unreadable-*")); len(m) != 1 {
		t.Fatal("damaged file not kept")
	}
}
