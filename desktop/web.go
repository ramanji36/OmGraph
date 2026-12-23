package main

import (
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"log"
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
	maxRoom    = 8 << 20
	maxMisses  = 30 // wrong codes per address per minute
	maxNewRoom = 5  // new graphs per address per hour
)

type webSrv struct {
	mu     sync.Mutex
	dir    string
	rooms  map[string]*Store
	misses map[string]int
	fresh  map[string]int
}

func codeOK(c string) bool {
	if len(c) != 8 {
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
	// The host's proxy appends the real address last.
	p := strings.Split(r.Header.Get("X-Forwarded-For"), ",")
	if ip := strings.TrimSpace(p[len(p)-1]); ip != "" {
		return ip
	}
	return strings.Split(r.RemoteAddr, ":")[0]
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
	if st := s.rooms[id]; st != nil {
		return st, 200
	}
	dir := filepath.Join(s.dir, id)
	if _, err := os.Stat(dir); err != nil {
		if !create {
			s.misses[ip]++
			return nil, 403
		}
		if s.fresh[ip] >= maxNewRoom {
			return nil, 429
		}
		if n, _ := os.ReadDir(s.dir); len(n) >= maxRooms {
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
	m.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) { io.WriteString(w, "ok") })
	for name, typ := range map[string]string{"OmGraph.exe": "application/vnd.microsoft.portable-executable", "OmGraph.apk": "application/vnd.android.package-archive"} {
		m.HandleFunc("GET /download/"+name, func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", typ)
			w.Header().Set("Content-Disposition", `attachment; filename="`+name+`"`)
			http.ServeFile(w, r, filepath.Join(site, "download", name))
		})
	}
	m.HandleFunc("POST /api/sync", func(w http.ResponseWriter, r *http.Request) {
		b, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxRoom))
		var q Req
		if err != nil || json.Unmarshal(b, &q) != nil {
			http.Error(w, "bad", 400)
			return
		}
		st, code := s.room(r.Header.Get("X-K"), clientIP(r), r.URL.Query().Get("create") == "1")
		if code != 200 {
			http.Error(w, "code", code)
			return
		}
		out, err := st.Exchange(q)
		if err != nil {
			http.Error(w, "save", 500)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Cache-Control", "no-store")
		w.Write(out)
	})
	m.HandleFunc("POST /api/forget", func(w http.ResponseWriter, r *http.Request) {
		code := r.Header.Get("X-K")
		if _, st := s.room(code, clientIP(r), false); st != 200 {
			http.Error(w, "code", st)
			return
		}
		id := roomID(code)
		s.mu.Lock()
		delete(s.rooms, id)
		os.RemoveAll(filepath.Join(s.dir, id))
		s.mu.Unlock()
	})
	return m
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
	s := &webSrv{dir: dir, rooms: map[string]*Store{}, misses: map[string]int{}, fresh: map[string]int{}}
	go func() {
		for i := 1; ; i++ {
			time.Sleep(time.Minute)
			s.mu.Lock()
			s.misses = map[string]int{}
			if i%60 == 0 {
				s.fresh = map[string]int{}
			}
			s.mu.Unlock()
		}
	}()
	log.Println("OmGraph online on", port)
	log.Fatal((&http.Server{Addr: ":" + port, Handler: s.handler(site), ReadHeaderTimeout: 10 * time.Second, ReadTimeout: time.Minute, WriteTimeout: 2 * time.Minute, IdleTimeout: 2 * time.Minute}).ListenAndServe())
}
