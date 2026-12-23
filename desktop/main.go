// OmGraph desktop: a small window on the shared UI, plus the store the phone syncs with.
package main

import (
	"crypto/cipher"
	"crypto/subtle"
	_ "embed"
	"encoding/json"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"sync"
	"time"
)

//go:embed ui/index.html
var page []byte

type App struct {
	store *Store
	dir   string
	token string

	mu       sync.Mutex
	code     string
	aead     cipher.AEAD
	lastSeen time.Time
	lastPoll time.Time
	lanErr   string
	old      []string // replaced codes the online server has not shut down yet
	online   string   // state of internet sync, shown in the window
}

func (a *App) key() cipher.AEAD { a.mu.Lock(); defer a.mu.Unlock(); return a.aead }
func (a *App) getCode() string  { a.mu.Lock(); defer a.mu.Unlock(); return a.code }
func (a *App) sawPhone()        { a.mu.Lock(); a.lastSeen = time.Now(); a.mu.Unlock() }

func (a *App) oldCodes() []string { a.mu.Lock(); defer a.mu.Unlock(); return a.old }
func (a *App) dropOldCode() {
	a.mu.Lock()
	a.old = a.old[1:]
	c := a.code
	a.mu.Unlock()
	a.setCode(c)
}

func (a *App) setCode(c string) error {
	b, _ := json.Marshal(map[string]any{"code": c, "old": a.oldCodes()})
	if err := writeAtomic(filepath.Join(a.dir, "pairing.json"), b); err != nil {
		return err
	}
	g := deriveKey(c)
	a.mu.Lock()
	a.code, a.aead, a.lastSeen = c, g, time.Time{}
	a.mu.Unlock()
	return nil
}

func newApp(dir string) (*App, error) {
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return nil, err
	}
	s, err := openStore(dir)
	if err != nil {
		return nil, err
	}
	a := &App{store: s, dir: dir, token: randHex(16), lastPoll: time.Now()}
	var p struct {
		Code string
		Old  []string
	}
	b, _ := os.ReadFile(filepath.Join(dir, "pairing.json"))
	json.Unmarshal(b, &p)
	a.old = p.Old
	if codeOK(p.Code) {
		a.code, a.aead = p.Code, deriveKey(p.Code)
	} else if err := a.setCode(newCode()); err != nil {
		return nil, err
	}
	return a, nil
}

// uiHandler serves this computer's own window only; every call needs the per-launch token.
func (a *App) uiHandler() http.Handler {
	m := http.NewServeMux()
	ok := func(got string) bool { return subtle.ConstantTimeCompare([]byte(got), []byte(a.token)) == 1 }
	m.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		if !ok(r.URL.Query().Get("k")) {
			http.Error(w, "Open OmGraph from its app.", 403)
			return
		}
		h := w.Header()
		h.Set("Content-Type", "text/html; charset=utf-8")
		h.Set("Cache-Control", "no-store")
		h.Set("Referrer-Policy", "no-referrer")
		h.Set("X-Frame-Options", "DENY")
		w.Write(page)
	})
	m.Handle("GET /atlas/", atlasFiles())
	api := func(f func(w http.ResponseWriter, r *http.Request)) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			if !ok(r.Header.Get("X-K")) {
				http.Error(w, "no", 403)
				return
			}
			w.Header().Set("Content-Type", "application/json")
			f(w, r)
		}
	}
	m.HandleFunc("POST /api/sync", api(func(w http.ResponseWriter, r *http.Request) {
		a.mu.Lock()
		a.lastPoll = time.Now()
		a.mu.Unlock()
		b, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxBody))
		var q Req
		if err != nil || json.Unmarshal(b, &q) != nil {
			http.Error(w, "bad", 400)
			return
		}
		out, err := a.store.Exchange(q)
		if err != nil {
			http.Error(w, "save", 500)
			return
		}
		w.Write(out)
	}))
	m.HandleFunc("GET /api/info", api(func(w http.ResponseWriter, r *http.Request) {
		a.mu.Lock()
		ago := int64(-1)
		if !a.lastSeen.IsZero() {
			ago = int64(time.Since(a.lastSeen).Seconds())
		}
		v := map[string]any{"online": a.online, "code": a.code, "ago": ago, "lanErr": a.lanErr, "dir": a.dir}
		a.mu.Unlock()
		v["addrs"] = lanAddrs()
		json.NewEncoder(w).Encode(v)
	}))
	m.HandleFunc("POST /api/newcode", api(func(w http.ResponseWriter, r *http.Request) {
		next := newCode()
		if c := r.Header.Get("X-Code"); c != "" { // a code typed by the owner
			if next = cleanCode(c); !codeOK(next) {
				http.Error(w, "code", 400)
				return
			}
			if next == a.getCode() {
				w.Write([]byte("{}"))
				return
			}
		}
		if cloudURL != "" {
			a.mu.Lock()
			a.old = append(a.old, a.code)
			a.mu.Unlock()
		}
		if a.setCode(next) != nil {
			http.Error(w, "save", 500)
			return
		}
		w.Write([]byte("{}"))
	}))
	return m
}

func main() {
	if port := os.Getenv("PORT"); port != "" {
		runWeb(port)
		return
	}
	dir := os.Getenv("OMGRAPH_DIR")
	if dir == "" {
		base, err := os.UserConfigDir()
		if err != nil {
			fatal("Could not find your app data folder: " + err.Error())
		}
		dir = filepath.Join(base, "OmGraph")
	}
	// Fixed port: doubles as the one-copy-at-a-time lock and keeps per-device view settings.
	l, err := net.Listen("tcp4", "127.0.0.1:47803")
	if err != nil {
		if focusExisting() {
			return
		}
		fatal("OmGraph is already open, or another app is using port 47803.")
	}
	a, err := newApp(dir)
	if err != nil {
		fatal("OmGraph could not open its save file: " + err.Error())
	}
	if err := a.startLAN(); err != nil {
		a.lanErr = err.Error()
	}
	go http.Serve(l, a.uiHandler())
	go a.cloudLoop()
	runWindow("http://127.0.0.1:47803/?k="+a.token, dir, func() time.Duration {
		a.mu.Lock()
		defer a.mu.Unlock()
		return time.Since(a.lastPoll)
	})
}
