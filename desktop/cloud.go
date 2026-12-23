package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"strings"
	"time"
)

// Set by build.sh. Empty means same-network sync only.
var cloudURL = ""

var web = &http.Client{Timeout: 90 * time.Second} // a sleeping free server needs a minute to wake

// cloud mirrors the local store to the online server using the same exchange as the phone.
type cloud struct {
	url, code string
	srv       string
	rev       int64
	ack       map[string]map[string]string // stamps the server is known to have
}

func (c *cloud) call(q Req) (r Resp, err error) {
	b, _ := json.Marshal(q)
	h, err := http.NewRequest("POST", c.url+"/api/sync?create=1", bytes.NewReader(b))
	if err != nil {
		return r, err
	}
	h.Header.Set("X-K", c.code)
	res, err := web.Do(h)
	if err != nil {
		return r, err
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return r, errors.New(res.Status)
	}
	b, err = io.ReadAll(io.LimitReader(res.Body, maxBody))
	if err == nil {
		err = json.Unmarshal(b, &r)
	}
	return r, err
}

func (c *cloud) noteAck(st State) {
	for id, fs := range st {
		if c.ack[id] == nil {
			c.ack[id] = map[string]string{}
		}
		for f, cell := range fs {
			c.ack[id][f] = stampOf(cell)
		}
	}
}

// step does one exchange; again is true when there is more to send right away.
func (c *cloud) step(s *Store) (again bool, err error) {
	patch := State{}
	if c.srv != "" {
		s.mu.Lock()
		for id, fs := range s.State {
			for f, cell := range fs {
				if stampOf(cell) != c.ack[id][f] {
					if patch[id] == nil {
						patch[id] = map[string]Cell{}
					}
					patch[id][f] = cell
				}
			}
		}
		s.mu.Unlock()
	}
	r, err := c.call(Req{Srv: c.srv, Rev: c.rev, Patch: patch})
	if err != nil {
		return false, err
	}
	first := r.Srv != c.srv
	if first {
		c.srv, c.ack, again = r.Srv, map[string]map[string]string{}, true
	} else {
		c.noteAck(patch)
	}
	c.rev = r.Rev
	c.noteAck(r.State)
	s.mu.Lock()
	defer s.mu.Unlock()
	if first && splitRoot(s.State, r.State) {
		s.Epoch++
		s.unsaved = true
	}
	if merge(s.State, r.State) || s.unsaved {
		s.Rev++
		s.unsaved = true
		if s.save() == nil {
			s.unsaved = false
		}
	}
	return again, nil
}

func used(n map[string]Cell) bool {
	for _, c := range n {
		if stampOf(c) != "0" {
			return true
		}
	}
	return false
}

// splitRoot keeps both starter nodes when each side used its own before they ever met.
// Same rule as the first-meeting step in ui/index.src.html.
func splitRoot(mine, theirs State) bool {
	a, b := mine["root"], theirs["root"]
	if !used(a) || !used(b) {
		return false
	}
	for id, fs := range mine { // any shared edit means they have met before
		for f, c := range fs {
			if s := stampOf(c); s != "0" && s == stampOf(theirs[id][f]) {
				return false
			}
		}
	}
	id := randHex(6)
	mine[id] = a
	delete(mine, "root")
	val, _ := json.Marshal(id)
	for _, n := range mine {
		if p, ok := n["p"]; ok && string(p[1]) == `"root"` {
			stamp, _ := json.Marshal(stampOf(p) + "~") // just newer than the old link
			n["p"] = Cell{stamp, val}
		}
	}
	return true
}

func (a *App) cloudLoop() {
	if !strings.HasPrefix(cloudURL, "http") {
		return
	}
	set := func(s string) { a.mu.Lock(); a.online = s; a.mu.Unlock() }
	set("wait")
	var c *cloud
	for {
		if code := a.getCode(); c == nil || c.code != code {
			c = &cloud{url: cloudURL, code: code}
		}
		if old := a.oldCodes(); len(old) > 0 && forget(old[0]) {
			a.dropOldCode()
		}
		again, err := c.step(a.store)
		wait := 3 * time.Second
		if err != nil {
			set("off")
			if strings.HasPrefix(err.Error(), "403") {
				set("code")
			}
			wait = 15 * time.Second
		} else if again {
			wait = 0
		} else {
			set("ok")
		}
		time.Sleep(wait)
	}
}

// forget shuts down the online copy of a replaced code.
func forget(code string) bool {
	if h, err := http.NewRequest("POST", cloudURL+"/api/forget", nil); err == nil {
		h.Header.Set("X-K", code)
		if res, err := web.Do(h); err == nil {
			res.Body.Close()
			return res.StatusCode == 200 || res.StatusCode == 403 // refused already
		}
	}
	return false
}
