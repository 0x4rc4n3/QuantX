// QuantX D-016 TLS terminator (S-017).
//
// Terminates TLS 1.3 in-image with key-exchange groups restricted to
// X25519MLKEM768, then reverse-proxies to the Python sidecar on loopback,
// passing the negotiated group in the X-QuantX-TLS-Group header. The
// Python app accepts that header only from a loopback peer (see
// quantx_service.middleware.hybrid_tls_enforcement), so a client that
// cannot complete the hybrid handshake never reaches the app: the
// handshake itself fails here.
//
// Build:  go build -o quantx-tls-terminator .
//
//	Run:    QUANTX_TLS_CERT=cert.pem QUANTX_TLS_KEY=key.pem \
//	        QUANTX_TLS_ADDR=:8443 QUANTX_APP_ADDR=127.0.0.1:8000 \
//	        ./quantx-tls-terminator
package main

import (
	"crypto/tls"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"time"
)

const groupHeader = "X-QuantX-TLS-Group"

// x25519MLKEM768 is the IANA named-group id for the hybrid group; Go 1.24+
// exposes it via crypto/tls (tls.X25519MLKEM768 when named). Using the
// numeric id keeps this file buildable across Go versions with ML-KEM.
const x25519MLKEM768 tls.CurveID = 0x11EC

func main() {
	certFile := os.Getenv("QUANTX_TLS_CERT")
	keyFile := os.Getenv("QUANTX_TLS_KEY")
	addr := os.Getenv("QUANTX_TLS_ADDR")
	appAddr := os.Getenv("QUANTX_APP_ADDR")
	if certFile == "" || keyFile == "" {
		log.Fatal("QUANTX_TLS_CERT and QUANTX_TLS_KEY are required")
	}
	if addr == "" {
		addr = ":8443"
	}
	if appAddr == "" {
		appAddr = "127.0.0.1:8000"
	}
	target, err := url.Parse("http://" + appAddr)
	if err != nil {
		log.Fatalf("bad QUANTX_APP_ADDR: %v", err)
	}
	proxy := httputil.NewSingleHostReverseProxy(target)
	inner := proxy.ServeHTTP
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		group := "unknown"
		if r.TLS != nil {
			group = r.TLS.CurveID.String()
		}
		r.Header.Set(groupHeader, group)
		inner(w, r)
	})
	cert, err := tls.LoadX509KeyPair(certFile, keyFile)
	if err != nil {
		log.Fatalf("load key pair: %v", err)
	}
	server := &http.Server{
		Addr:              addr,
		Handler:           handler,
		ReadHeaderTimeout: 10 * time.Second,
		TLSConfig: &tls.Config{
			Certificates: []tls.Certificate{cert},
			MinVersion:   tls.VersionTLS13,
			// Restrict to the hybrid group ONLY (D-016): a classical-only
			// client cannot complete the handshake at all.
			CurvePreferences: []tls.CurveID{x25519MLKEM768},
		},
	}
	log.Printf("terminator listening on %s -> %s (group restricted to X25519MLKEM768)", addr, appAddr)
	log.Fatal(server.ListenAndServeTLS("", ""))
}
