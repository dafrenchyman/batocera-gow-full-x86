// Reproduce the Moby 27.5.1 default gzip stream with Go 1.24.10.
// Build before the authorized attempt, using an installed Go 1.24.10:
//
//	GOENV=off GOFLAGS= GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off CGO_ENABLED=0 \
//	  /absolute/path/to/go build -trimpath -o /private/path/encode-ghcr-stock-layer \
//	  scripts/encode-ghcr-stock-layer.go
//
// The caller supplies the compressed byte limit and owns stdin and stdout.
package main

import (
	"compress/gzip"
	"fmt"
	"io"
	"os"
	"runtime"
	"strconv"
)

const maxLayerBytes = 10_000_000_000

type layerWriter struct {
	file      *os.File
	remaining int64
}

func (w *layerWriter) Write(p []byte) (int, error) {
	if int64(len(p)) > w.remaining {
		return 0, fmt.Errorf("gzip output exceeds the exact layer length")
	}
	n, err := w.file.Write(p)
	w.remaining -= int64(n)
	return n, err
}

func encode(args []string) error {
	if runtime.Version() != "go1.24.10" {
		return fmt.Errorf("stock layer encoding requires Go 1.24.10")
	}
	if len(args) != 1 {
		return fmt.Errorf("expected the exact encoded layer length")
	}
	size, err := strconv.ParseInt(args[0], 10, 64)
	if err != nil || size <= 0 || size > maxLayerBytes {
		return fmt.Errorf("invalid encoded layer length")
	}
	output := &layerWriter{file: os.Stdout, remaining: size}
	compressed := gzip.NewWriter(output)
	if _, err := io.Copy(compressed, os.Stdin); err != nil {
		return err
	}
	if err := compressed.Close(); err != nil {
		return err
	}
	if output.remaining != 0 {
		return fmt.Errorf("gzip output ended short of the exact layer length")
	}
	return nil
}

func main() {
	if err := encode(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
