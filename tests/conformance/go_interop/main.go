// QuantX S-002 interop vector generator (second implementation).
//
// Generates deterministic ML-KEM/ML-DSA test material with Go's standard
// library (crypto/mlkem FIPS 203, crypto/mldsa FIPS 204) from fixed seeds,
// so Python/pyca can verify byte-for-byte interoperability. Run:
//
//	go run . > ../interop_vectors.json
//
// The frozen JSON is what CI checks; this generator is provenance.
// NOTE: public keys are deterministic from seeds; ML-KEM encapsulation and
// ML-DSA signing are randomized (FIPS 203/204), so regenerated ciphertexts
// and signatures differ while keys and cross-verification must not.
package main

import (
	"crypto/mldsa"
	"crypto/mlkem"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
)

func seq(start, n int) []byte {
	b := make([]byte, n)
	for i := range b {
		b[i] = byte(start + i)
	}
	return b
}

func main() {
	out := map[string]any{
		"generator": "go1.27 stdlib crypto/mlkem + crypto/mldsa (FIPS 203/204)",
		"kem":       map[string]any{},
		"dsa":       map[string]any{},
	}
	// ML-KEM-768, fixed 64-byte seed
	dk768, err := mlkem.NewDecapsulationKey768(seq(0, 64))
	must(err)
	ss768, ct768 := dk768.EncapsulationKey().Encapsulate()
	out["kem"].(map[string]any)["ml-kem-768"] = map[string]any{
		"seed_hex":          hex.EncodeToString(seq(0, 64)),
		"public_key_hex":    hex.EncodeToString(dk768.EncapsulationKey().Bytes()),
		"ciphertext_hex":    hex.EncodeToString(ct768),
		"shared_secret_hex": hex.EncodeToString(ss768),
	}
	// ML-KEM-1024, fixed 64-byte seed (different range)
	dk1024, err := mlkem.NewDecapsulationKey1024(seq(64, 64))
	must(err)
	ss1024, ct1024 := dk1024.EncapsulationKey().Encapsulate()
	out["kem"].(map[string]any)["ml-kem-1024"] = map[string]any{
		"seed_hex":          hex.EncodeToString(seq(64, 64)),
		"public_key_hex":    hex.EncodeToString(dk1024.EncapsulationKey().Bytes()),
		"ciphertext_hex":    hex.EncodeToString(ct1024),
		"shared_secret_hex": hex.EncodeToString(ss1024),
	}
	// ML-DSA-65, fixed 32-byte seed, fixed message (D-009-shaped payload)
	msg := []byte("QuantX-SIG-v1\x00interop-vector")
	priv65, err := mldsa.NewPrivateKey(mldsa.MLDSA65(), seq(200, 32))
	must(err)
	sig65, err := priv65.Sign(nil, msg, nil)
	must(err)
	out["dsa"].(map[string]any)["ml-dsa-65"] = map[string]any{
		"seed_hex":       hex.EncodeToString(seq(200, 32)),
		"public_key_hex": hex.EncodeToString(priv65.PublicKey().Bytes()),
		"message_hex":    hex.EncodeToString(msg),
		"signature_hex":  hex.EncodeToString(sig65),
	}
	// ML-DSA-87, fixed 32-byte seed
	priv87, err := mldsa.NewPrivateKey(mldsa.MLDSA87(), seq(120, 32))
	must(err)
	sig87, err := priv87.Sign(nil, msg, nil)
	must(err)
	out["dsa"].(map[string]any)["ml-dsa-87"] = map[string]any{
		"seed_hex":       hex.EncodeToString(seq(120, 32)),
		"public_key_hex": hex.EncodeToString(priv87.PublicKey().Bytes()),
		"message_hex":    hex.EncodeToString(msg),
		"signature_hex":  hex.EncodeToString(sig87),
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	must(enc.Encode(out))
	fmt.Fprintln(os.Stderr, "vectors written")
}

func must(err error) {
	if err != nil {
		panic(err)
	}
}
