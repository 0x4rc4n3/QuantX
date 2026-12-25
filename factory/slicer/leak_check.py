"""SLICE-7: excluded names/identifiers absent from slice output.

Layer: factory (private tooling, D-011)
Depends on: slice output tree; chosen-vs-unchosen option vocabulary.
Implements: ``check_leaks`` — scans every text file in a built slice for
file names and identifiers belonging to unchosen options (algorithms,
custody backends, second factors, ...), including comments and docs.
A leak is a build failure: the slice must not mention what it excludes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Option value -> identifier stems that must not appear when unchosen.
OPTION_STEMS: dict[str, tuple[str, ...]] = {
    "ml-dsa-87": ("ml_dsa_87", "MlDsa87", "ML_DSA_87", "mldsa87"),
    "ml-dsa-65": ("ml_dsa_65", "MlDsa65", "mldsa65"),
    "ml-kem-1024": ("ml_kem_1024", "MlKem1024", "ML_KEM_1024"),
    "ml-kem-768": ("ml_kem_768", "MlKem768"),
    "ed25519": ("ed25519_adapter", "Ed25519Adapter"),
    "ecdsa-p256": ("ecdsa_p256_adapter", "EcdsaP256Adapter"),
    "x25519": ("x25519_adapter", "X25519Adapter"),
    "aws_kms": ("aws_kms", "AwsKms", "AWS KMS", "ML_DSA_SHAKE_256"),
    "gcp_kms": ("gcp_kms", "GcpKms", "GCP KMS", "gcp_kms_backend"),
    "hsm_pkcs11": ("hsm_pkcs11", "HsmPkcs11", "PKCS#11"),
    "os_keychain": ("os_keychain", "OSKeychain", "keyring"),
    "encrypted_file": ("encrypted_file", "EncryptedFile"),
    "redis": ("redis_kv_store", "RedisKVStore"),
    "hotp": ("hotp_provider", "HotpProvider"),
    "push": ("push_authenticator", "PushAuthenticator"),
    "totp": ("totp_provider", "TotpProvider"),
    "slh-dsa": ("slh_dsa", "SlhDsa", "SLH_DSA", "SLH-DSA"),
}

ALL_OPTION_VALUES = tuple(OPTION_STEMS.keys())


@dataclass(frozen=True)
class Leak:
    """One forbidden-identifier occurrence in slice output."""

    option: str
    path: str
    needle: str


def forbidden_stems(chosen: set[str]) -> dict[str, tuple[str, ...]]:
    """Stems for every known option NOT in ``chosen``."""
    return {opt: stems for opt, stems in OPTION_STEMS.items() if opt not in chosen}


def check_leaks(output_dir: Path, chosen: set[str]) -> list[Leak]:
    """Scan output_dir recursively; return every leak (empty = clean)."""
    forbidden = forbidden_stems(chosen)
    leaks: list[Leak] = []
    for path in sorted(output_dir.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(output_dir).as_posix()
        for option, stems in forbidden.items():
            for stem in stems:
                if stem in rel:
                    leaks.append(Leak(option, rel, stem))
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for option, stems in forbidden.items():
            for stem in stems:
                if stem in text:
                    leaks.append(Leak(option, rel, stem))
    return leaks
