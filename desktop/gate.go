package main

import (
	"crypto/hmac"
	"crypto/sha256"
	"crypto/subtle"
	_ "embed"
	"encoding/hex"
	"net/http"
	"strings"
)

// The online server belongs to one person: OMGRAPH_CODE holds the pairing code
// from their desktop app. Without it, nothing but the sign-in page is served.

//go:embed login.html
var loginPage []byte

func cleanCode(s string) string {
	return strings.Map(func(r rune) rune {
		if r >= 'A' && r <= 'Z' || r >= '0' && r <= '9' {
			return r
		}
		return -1
	}, strings.ToUpper(s))
}

func same(a, b string) bool { return subtle.ConstantTimeCompare([]byte(a), []byte(b)) == 1 }

func (s *webSrv) cookie() string {
	h := hmac.New(sha256.New, []byte(s.owner))
	h.Write([]byte("omgraph-signed-in"))
	return hex.EncodeToString(h.Sum(nil))
}

// allow checks a code and counts wrong tries per address.
func (s *webSrv) allow(code, ip string) int {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.misses[ip] >= maxMisses {
		return 429
	}
	if !codeOK(s.owner) || !same(code, s.owner) {
		s.misses[ip]++
		return 403
	}
	return 200
}

func (s *webSrv) gate(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		h := w.Header()
		h.Set("X-Robots-Tag", "noindex, nofollow")
		switch {
		case r.URL.Path == "/healthz":
			next.ServeHTTP(w, r)
		case r.URL.Path == "/login" && r.Method == "POST":
			st := s.allow(cleanCode(r.Header.Get("X-K")), clientIP(r))
			if st == 200 {
				http.SetCookie(w, &http.Cookie{Name: "om", Value: s.cookie(), Path: "/", MaxAge: 365 * 86400, HttpOnly: true, Secure: r.Header.Get("X-Forwarded-Proto") == "https", SameSite: http.SameSiteLaxMode})
			}
			w.WriteHeader(st)
		case strings.HasPrefix(r.URL.Path, "/api/"): // apps send the code with every call
			if st := s.allow(r.Header.Get("X-K"), clientIP(r)); st != 200 {
				http.Error(w, "code", st)
				return
			}
			next.ServeHTTP(w, r)
		default:
			if c, err := r.Cookie("om"); err == nil && codeOK(s.owner) && same(c.Value, s.cookie()) {
				h.Set("Cache-Control", "private, no-cache")
				next.ServeHTTP(w, r)
				return
			}
			h.Set("Content-Type", "text/html; charset=utf-8")
			h.Set("Cache-Control", "no-store")
			h.Set("X-Frame-Options", "DENY")
			w.WriteHeader(401)
			w.Write(loginPage)
		}
	})
}
