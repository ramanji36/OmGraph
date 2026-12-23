package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"time"
	"unsafe"

	webview2 "github.com/jchv/go-webview2"
	"golang.org/x/sys/windows"
)

var user32 = windows.NewLazySystemDLL("user32.dll")

func utf(s string) uintptr {
	p, _ := windows.UTF16PtrFromString(s)
	return uintptr(unsafe.Pointer(p))
}

func fatal(msg string) {
	user32.NewProc("MessageBoxW").Call(0, utf(msg), utf("OmGraph"), 0x10)
	os.Exit(1)
}

func focusExisting() bool {
	h, _, _ := user32.NewProc("FindWindowW").Call(0, utf("OmGraph"))
	if h == 0 {
		return false
	}
	user32.NewProc("ShowWindow").Call(h, 9)
	user32.NewProc("SetForegroundWindow").Call(h)
	return true
}

func runWindow(url, dir string, idle func() time.Duration) {
	user32.NewProc("SetProcessDpiAwarenessContext").Call(^uintptr(3)) // per-monitor v2
	w := webview2.NewWithOptions(webview2.WebViewOptions{
		AutoFocus: true,
		DataPath:  filepath.Join(dir, "window"),
		WindowOptions: webview2.WindowOptions{
			Title: "OmGraph", Width: 1180, Height: 760, IconId: 1, Center: true,
		},
	})
	if w != nil {
		defer w.Destroy()
		w.SetSize(420, 480, webview2.HintMin)
		w.Navigate(url)
		w.Run()
		time.Sleep(200 * time.Millisecond) // let a last save land
		return
	}
	// No WebView2 on this PC: use an Edge app window, then the default browser.
	opened := false
	for _, root := range []string{os.Getenv("ProgramFiles(x86)"), os.Getenv("ProgramFiles")} {
		edge := filepath.Join(root, `Microsoft\Edge\Application\msedge.exe`)
		if _, err := os.Stat(edge); err == nil && exec.Command(edge, "--app="+url).Start() == nil {
			opened = true
			break
		}
	}
	if !opened && exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start() != nil {
		fatal("OmGraph needs Microsoft Edge or another browser to show its window.")
	}
	// Background tabs may only poll once a minute; after the PC sleeps, give the page time to return.
	awake, last := time.Now(), time.Now().Round(0)
	for idle() < 3*time.Minute || time.Since(awake) < 3*time.Minute {
		time.Sleep(5 * time.Second)
		now := time.Now().Round(0)
		if now.Sub(last) > 30*time.Second {
			awake = time.Now()
		}
		last = now
	}
}
