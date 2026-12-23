package main

import (
	"crypto/sha256"
	"embed"
	"encoding/hex"
	"io/fs"
	"net/http"
)

//go:embed atlas
var atlasFS embed.FS

func atlasFiles() http.Handler {
	sum := sha256.New()
	fs.WalkDir(atlasFS, "atlas", func(p string, d fs.DirEntry, err error) error {
		if err == nil && !d.IsDir() {
			b, _ := atlasFS.ReadFile(p)
			sum.Write(b)
		}
		return err
	})
	tag := `"` + hex.EncodeToString(sum.Sum(nil)[:8]) + `"`
	files := http.FileServer(http.FS(atlasFS))
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "private, no-cache")
		w.Header().Set("Etag", tag)
		w.Header().Set("X-Content-Type-Options", "nosniff")
		files.ServeHTTP(w, r)
	})
}
