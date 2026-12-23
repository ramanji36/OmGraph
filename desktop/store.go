package main

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"sort"
	"sync"
	"time"
)

// State maps node id -> field -> [stamp, value]. The newest stamp wins per
// field, so merging is order independent and safe to repeat.
type Cell [2]json.RawMessage
type State map[string]map[string]Cell

type Store struct {
	mu    sync.Mutex
	dir   string
	Srv   string `json:"srv"`
	Rev   int64  `json:"rev"`
	State State  `json:"state"`

	Epoch int `json:"-"` // bumped when nodes were renumbered and the window must reload

	unsaved bool // memory is ahead of the file
}

type Req struct {
	Srv   string `json:"srv"`
	Rev   int64  `json:"rev"`
	Patch State  `json:"patch"`
}
type Resp struct {
	Srv   string `json:"srv"`
	Rev   int64  `json:"rev"`
	State State  `json:"state,omitempty"`
	Epoch int    `json:"epoch"`
}

func randHex(n int) string {
	b := make([]byte, n)
	rand.Read(b)
	return hex.EncodeToString(b)
}

func writeAtomic(path string, b []byte) error {
	f, err := os.CreateTemp(filepath.Dir(path), "tmp-*")
	if err != nil {
		return err
	}
	_, err = f.Write(b)
	if err == nil {
		err = f.Sync()
	}
	if e := f.Close(); err == nil {
		err = e
	}
	if err == nil {
		err = os.Rename(f.Name(), path)
	}
	if err != nil {
		os.Remove(f.Name())
	}
	return err
}

func openStore(dir string) (*Store, error) {
	s := &Store{dir: dir}
	path := filepath.Join(dir, "graph.json")
	b, err := os.ReadFile(path)
	if err == nil && json.Unmarshal(b, s) != nil {
		// Never overwrite a file we cannot read: set it aside.
		if err := os.Rename(path, path+".unreadable-"+time.Now().Format("20060102-150405")); err != nil {
			return nil, err
		}
		*s = Store{dir: dir}
	} else if err != nil && !os.IsNotExist(err) {
		return nil, err
	}
	if s.State == nil {
		s.State = State{}
	}
	if s.Srv == "" {
		s.Srv = randHex(8)
	}
	return s, nil
}

func stampOf(c Cell) string {
	var s string
	json.Unmarshal(c[0], &s)
	return s
}

func merge(dst, src State) bool {
	changed := false
	for id, fields := range src {
		for f, c := range fields {
			if len(c[1]) == 0 || stampOf(c) == "" {
				continue
			}
			if old, ok := dst[id][f]; ok && stampOf(c) <= stampOf(old) {
				continue
			}
			if dst[id] == nil {
				dst[id] = map[string]Cell{}
			}
			dst[id][f] = c
			changed = true
		}
	}
	return changed
}

func (s *Store) save() error {
	b, err := json.Marshal(s)
	if err != nil {
		return err
	}
	if err := writeAtomic(filepath.Join(s.dir, "graph.json"), b); err != nil {
		return err
	}
	// One backup per day, last 14 kept.
	bdir := filepath.Join(s.dir, "backups")
	day := filepath.Join(bdir, "graph-"+time.Now().Format("2006-01-02")+".json")
	if _, err := os.Stat(day); err != nil {
		os.MkdirAll(bdir, 0o700)
		writeAtomic(day, b)
		if old, _ := filepath.Glob(filepath.Join(bdir, "graph-*.json")); len(old) > 14 {
			sort.Strings(old)
			for _, f := range old[:len(old)-14] {
				os.Remove(f)
			}
		}
	}
	return nil
}

// Exchange merges the caller's changes and returns everything if the caller is behind.
func (s *Store) Exchange(q Req) ([]byte, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	behind := q.Srv != s.Srv || q.Rev != s.Rev
	// A caller that last synced elsewhere must read this graph before it writes to it.
	if q.Srv == s.Srv && merge(s.State, q.Patch) {
		s.Rev++
		s.unsaved = true
	}
	if s.unsaved {
		if err := s.save(); err != nil {
			return nil, err // the caller keeps its changes and retries
		}
		s.unsaved = false
	}
	r := Resp{Srv: s.Srv, Rev: s.Rev, Epoch: s.Epoch}
	if behind {
		r.State = s.State
	}
	return json.Marshal(r)
}
