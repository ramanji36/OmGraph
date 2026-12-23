package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func at(n int) string { return fmt.Sprintf("%013d-00000-dev", n) }

func patch(stamp, v string) State {
	a, _ := json.Marshal(stamp)
	b, _ := json.Marshal(v)
	return State{"n": {"t": Cell{a, b}}}
}

func TestStore(t *testing.T) {
	dir := t.TempDir()
	s, _ := openStore(dir)
	if s.Exchange(Req{Srv: "other", Patch: patch(at(5), "x")}); len(s.State) != 0 {
		t.Fatal("a stranger wrote before reading")
	}
	// A failed save must be reported, then really written by the retry.
	good := s.dir
	s.dir = filepath.Join(dir, "missing")
	q := Req{Srv: s.Srv, Patch: patch(at(5), "new")}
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
	s2.Exchange(Req{Srv: s2.Srv, Patch: patch(at(4), "old")})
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

func TestMergeIgnoresBadCells(t *testing.T) {
	good := patch(at(1), "x")["n"]["t"]
	for _, p := range []State{
		patch("zzz", "x"),
		patch(at(1)+"!", "x"),
		{"bad id": {"t": good}},
		{"n": {"T1": good}},
	} {
		if dst := (State{}); merge(dst, p) || len(dst) != 0 {
			t.Fatal("bad cell accepted", p)
		}
	}
	if !merge(State{}, patch("0", "x")) || !merge(State{}, patch(at(1)+"~", "x")) || !merge(State{}, State{"@": {"t": good}}) {
		t.Fatal("good cell refused")
	}
}

func TestWeb(t *testing.T) {
	site := t.TempDir()
	os.WriteFile(filepath.Join(site, "home.html"), []byte("hi"), 0o600)
	s := &webSrv{dir: t.TempDir(), rooms: map[string]*Store{}, misses: map[string]int{}, fresh: map[string]int{}}
	h := s.handler(site)
	post := func(path, code, ip string, q Req) int {
		s.owner = code // the lock itself is covered by TestGate
		b, _ := json.Marshal(q)
		r := httptest.NewRequest("POST", path, strings.NewReader(string(b)))
		r.Header.Set("X-K", code)
		r.Header.Set("CF-Connecting-IP", ip)
		r.Header.Set("X-Forwarded-For", "9.9.9.9")
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		return w.Code
	}
	want := func(what string, got, code int) {
		t.Helper()
		if got != code {
			t.Fatalf("%s: got %d, want %d", what, got, code)
		}
	}
	const sync, create, forget = "/api/sync", "/api/sync?create=1", "/api/forget"

	want("create", post(create, "AAAAAAAA", "1", Req{}), http.StatusOK)
	st := s.rooms[roomID("AAAAAAAA")]
	q := Req{Srv: st.Srv, Patch: patch(at(1), "x")}
	want("write", post(sync, "AAAAAAAA", "1", q), 200)
	st.limit = st.size
	want("repeat when full", post(sync, "AAAAAAAA", "1", q), 200)
	q.Patch = patch(at(2), "y")
	want("write when full", post(sync, "AAAAAAAA", "1", q), 413)

	s.evict(st.used.Add(2 * idleRoom))
	if len(s.rooms) != 0 {
		t.Fatal("idle room kept in memory")
	}
	want("reload", post(sync, "AAAAAAAA", "1", Req{}), 200)

	want("forget", post(forget, "AAAAAAAA", "1", Req{}), 200)
	want("recreate", post(create, "AAAAAAAA", "1", Req{}), 403)
	if exists(filepath.Join(s.dir, roomID("AAAAAAAA"))) {
		t.Fatal("forgotten room still on disk")
	}
	want("bad code", post(forget, "nope", "1", Req{}), 403)

	for i := range maxNewRoom {
		want("forget unknown", post(forget, fmt.Sprintf("BBBBBBB%d", i), "2", Req{}), 200)
	}
	want("forget too many", post(forget, "CCCCCCCC", "2", Req{}), 429)
	want("other address", post(forget, "CCCCCCCC", "3", Req{}), 200)
}
