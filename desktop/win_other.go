//go:build !windows

package main

import (
	"fmt"
	"os"
	"time"
)

func fatal(m string)       { fmt.Fprintln(os.Stderr, m); os.Exit(1) }
func focusExisting() bool  { return false }
func runWindow(url, dir string, idle func() time.Duration) {
	fmt.Println(url)
	select {}
}
