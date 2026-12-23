package main

import (
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

// The online server: home page, web app, downloads, and one store per pairing code.
// Disk may be wiped on free hosting; every device keeps a full copy and offers it again.
const (
	maxRooms   = 500
	maxRoom    = 4 << 20
	maxMisses  = 12 // wrong codes per address per minute
	maxNewRoom = 5  // new graphs per address per hour
	idleRoom   = 10 * time.Minute
)

type webSrv struct {
	owner  string // the only code this server accepts
	mu     sync.Mutex
	dir    string
	rooms  map[string]*Store
	misses map[string]int
	fresh  map[string]int
}

func codeOK(c string) bool {
	if len(c) < 6 || len(c) > 16 {
		return false
	}
	for _, r := range c {
		if !(r >= 'A' && r <= 'Z' || r >= '0' && r <= '9') {
			return false
		}
	}
	return true
}

func roomID(code string) string {
	h := sha256.Sum256([]byte("omgraph-room-" + code))
	return hex.EncodeToString(h[:])
}

func clientIP(r *http.Request) string {
	first, _, _ := strings.Cut(r.Header.Get("X-Forwarded-For"), ",")
	for _, ip := range []string{r.Header.Get("CF-Connecting-IP"), r.Header.Get("True-Client-IP"), first} {
		if ip = strings.TrimSpace(ip); ip != "" {
			return ip
		}
	}
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return r.RemoteAddr
	}
	return host
}

func exists(path string) bool {
	_, err := os.Stat(path)
	return err == nil
}

// gone is the marker that stops a forgotten code from ever being used again.
func (s *webSrv) gone(id string) string { return filepath.Join(s.dir, "gone", id) }

func (s *webSrv) forget(code, ip string) int {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.misses[ip] >= maxMisses {
		return 429
	}
	if !codeOK(code) {
		s.misses[ip]++
		return 403
	}
	id := roomID(code)
	if exists(s.gone(id)) {
		return 200
	}
	dir := filepath.Join(s.dir, id)
	if !exists(dir) {
		if s.fresh[ip] >= maxNewRoom {
			return 429
		}
		s.fresh[ip]++
	}
	if os.MkdirAll(filepath.Dir(s.gone(id)), 0o700) != nil || os.WriteFile(s.gone(id), nil, 0o600) != nil {
		return 500
	}
	if st := s.rooms[id]; st != nil {
		st.mu.Lock() // let a running save finish first
		defer st.mu.Unlock()
		delete(s.rooms, id)
	}
	if os.RemoveAll(dir) != nil {
		return 500
	}
	return 200
}

// evict frees the memory of rooms nobody used lately; their files stay.
func (s *webSrv) evict(now time.Time) {
	for id, st := range s.rooms {
		if now.Sub(st.used) > idleRoom {
			delete(s.rooms, id)
		}
	}
}

func (s *webSrv) room(code, ip string, create bool) (*Store, int) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.misses[ip] >= maxMisses {
		return nil, 429
	}
	if !codeOK(code) {
		s.misses[ip]++
		return nil, 403
	}
	id := roomID(code)
	if exists(s.gone(id)) {
		return nil, 403
	}
	if st := s.rooms[id]; st != nil {
		st.used = time.Now()
		return st, 200
	}
	dir := filepath.Join(s.dir, id)
	if !exists(dir) {
		if !create {
			s.misses[ip]++
			return nil, 403
		}
		if s.fresh[ip] >= maxNewRoom {
			return nil, 429
		}
		n, _ := os.ReadDir(s.dir)
		rooms := len(n)
		if exists(filepath.Join(s.dir, "gone")) {
			rooms--
		}
		if rooms >= maxRooms {
			return nil, 507
		}
		s.fresh[ip]++
		if os.MkdirAll(dir, 0o700) != nil {
			return nil, 500
		}
	}
	st, err := openStore(dir)
	if err != nil {
		return nil, 500
	}
	st.limit, st.used = maxRoom, time.Now()
	s.rooms[id] = st
	return st, 200
}

func (s *webSrv) handler(site string) http.Handler {
	m := http.NewServeMux()
	html := func(path string, body []byte) {
		m.HandleFunc("GET "+path, func(w http.ResponseWriter, r *http.Request) {
			h := w.Header()
			h.Set("Content-Type", "text/html; charset=utf-8")
			h.Set("Cache-Control", "no-cache")
			h.Set("X-Frame-Options", "DENY")
			h.Set("X-Content-Type-Options", "nosniff")
			if strings.Contains(r.Header.Get("Accept-Encoding"), "gzip") {
				h.Set("Content-Encoding", "gzip")
				g := gzip.NewWriter(w)
				g.Write(body)
				g.Close()
				return
			}
			w.Write(body)
		})
	}
	home, err := os.ReadFile(filepath.Join(site, "home.html"))
	if err != nil {
		log.Fatal(err)
	}
	html("/{$}", home)
	html("/app", page)
	m.Handle("GET /atlas/", atlasFiles())
	m.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) { io.WriteString(w, "ok") })
	for name, typ := range map[string]string{"OmGraph.exe": "application/vnd.microsoft.portable-executable", "OmGraph.apk": "application/vnd.android.package-archive"} {
		m.HandleFunc("GET /download/"+name, func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", typ)
			w.Header().Set("Content-Disposition", `attachment; filename="`+name+`"`)
			http.ServeFile(w, r, filepath.Join(site, "download", name))
		})
	}
	busy := make(chan struct{}, 3) // bodies held in memory at once
	exchange := func(w http.ResponseWriter, r *http.Request, st *Store) ([]byte, int) {
		select {
		case busy <- struct{}{}:
			defer func() { <-busy }()
		case <-r.Context().Done():
			return nil, 503
		}
		b, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxRoom))
		var q Req
		if err != nil || json.Unmarshal(b, &q) != nil {
			return nil, 400
		}
		out, err := st.Exchange(q)
		if errors.Is(err, errFull) {
			return nil, 413
		} else if err != nil {
			return nil, 500
		}
		return out, 200
	}
	m.HandleFunc("POST /api/sync", func(w http.ResponseWriter, r *http.Request) {
		st, code := s.room(r.Header.Get("X-K"), clientIP(r), r.URL.Query().Get("create") == "1")
		if code != 200 {
			http.Error(w, "code", code)
			return
		}
		out, code := exchange(w, r, st)
		if code != 200 {
			http.Error(w, http.StatusText(code), code)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Cache-Control", "no-store")
		w.Write(out)
	})
	m.HandleFunc("POST /api/forget", func(w http.ResponseWriter, r *http.Request) {
		if code := s.forget(r.Header.Get("X-K"), clientIP(r)); code != 200 {
			http.Error(w, "code", code)
		}
	})
	return s.gate(m)
}

func runWeb(port string) {
	dir := os.Getenv("OMGRAPH_DIR")
	if dir == "" {
		dir = "data"
	}
	if err := os.MkdirAll(dir, 0o700); err != nil {
		log.Fatal(err)
	}
	site := os.Getenv("OMGRAPH_SITE")
	if site == "" {
		site = "site"
	}
	s := &webSrv{owner: cleanCode(os.Getenv("OMGRAPH_CODE")), dir: dir, rooms: map[string]*Store{}, misses: map[string]int{}, fresh: map[string]int{}}
	go func() {
		for i := 1; ; i++ {
			time.Sleep(time.Minute)
			s.mu.Lock()
			s.misses = map[string]int{}
			s.evict(time.Now())
			if i%60 == 0 {
				s.fresh = map[string]int{}
			}
			s.mu.Unlock()
		}
	}()
	log.Println("OmGraph online on", port)
	log.Fatal((&http.Server{Addr: ":" + port, Handler: s.handler(site), ReadHeaderTimeout: 10 * time.Second, ReadTimeout: time.Minute, WriteTimeout: 2 * time.Minute, IdleTimeout: 2 * time.Minute}).ListenAndServe())
}
