package main

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/pbkdf2"
	"crypto/rand"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"strings"
	"time"
)

const (
	lanPort  = "47800"
	findPort = 47801
	maxBody  = 64 << 20
)

func newCode() string {
	const abc = "ABCDEFGHJKMNPQRSTUVWXYZ23456789" // 31 symbols
	out := make([]byte, 0, 8)
	b := make([]byte, 1)
	for len(out) < 8 {
		rand.Read(b)
		if int(b[0]) < 248 { // 248 = 31*8, avoids modulo bias
			out = append(out, abc[int(b[0])%31])
		}
	}
	return string(out)
}

func deriveKey(code string) cipher.AEAD {
	k, err := pbkdf2.Key(sha256.New, code, []byte("omgraph-sync-v1"), 60000, 32)
	if err != nil {
		panic(err)
	}
	blk, _ := aes.NewCipher(k)
	g, _ := cipher.NewGCM(blk)
	return g
}

func seal(g cipher.AEAD, msg []byte, label string) []byte {
	n := make([]byte, 12)
	rand.Read(n)
	return g.Seal(n, n, msg, []byte(label))
}

func open(g cipher.AEAD, box []byte, label string) ([]byte, error) {
	if len(box) < 12 {
		return nil, errors.New("short")
	}
	return g.Open(nil, box[:12], box[12:], []byte(label))
}

func (a *App) lanHandler() http.Handler {
	m := http.NewServeMux()
	m.HandleFunc("POST /s", func(w http.ResponseWriter, r *http.Request) {
		box, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxBody))
		if err != nil {
			http.Error(w, "too big", 413)
			return
		}
		g := a.key()
		msg, err := open(g, box, "req")
		if err != nil {
			http.Error(w, "code", 403)
			return
		}
		var q Req
		if json.Unmarshal(msg, &q) != nil {
			http.Error(w, "bad", 400)
			return
		}
		out, err := a.store.Exchange(q)
		if err != nil {
			http.Error(w, "save", 500)
			return
		}
		a.sawPhone()
		w.Write(seal(g, out, "res"))
	})
	return m
}

func (a *App) startLAN() error {
	l, err := net.Listen("tcp4", "0.0.0.0:"+lanPort)
	if err != nil {
		return err
	}
	go (&http.Server{Handler: a.lanHandler(), ReadHeaderTimeout: 5 * time.Second, ReadTimeout: time.Minute, WriteTimeout: time.Minute}).Serve(l)
	// Answers "where are you?" from the phone, so nobody types an address.
	if c, err := net.ListenUDP("udp4", &net.UDPAddr{Port: findPort}); err == nil {
		go func() {
			b := make([]byte, 64)
			for {
				n, from, err := c.ReadFromUDP(b)
				if err != nil {
					time.Sleep(200 * time.Millisecond)
					continue
				}
				if string(b[:n]) == "OMGRAPH?1" {
					c.WriteToUDP([]byte("OMGRAPH!1"), from)
				}
			}
		}()
	}
	return nil
}

func lanAddrs() []string {
	out := []string{}
	ifs, _ := net.Interfaces()
	for _, i := range ifs {
		n := strings.ToLower(i.Name)
		if i.Flags&net.FlagUp == 0 || i.Flags&net.FlagLoopback != 0 || strings.Contains(n, "vethernet") || strings.Contains(n, "virtual") || strings.Contains(n, "vmware") {
			continue
		}
		as, _ := i.Addrs()
		for _, a := range as {
			if ip, ok := a.(*net.IPNet); ok && ip.IP.To4() != nil && !ip.IP.IsLinkLocalUnicast() {
				out = append(out, ip.IP.String())
			}
		}
	}
	return out
}
