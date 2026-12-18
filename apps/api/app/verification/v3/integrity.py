"""Evidence integrity for stored v3 verdicts (Phase 6).

Two guarantees:

1. **What a verdict was computed from is recorded.** `inputs_manifest` binds a verdict to its exact inputs without
   copying customer content: the requirement text hash, the commit and snapshot-manifest digest, the diff hash, a
   digest of the executed-test results it was given, every runtime observation's method, result, authorization and
   artifact hash (target host only, never the full URL), and the engine version plus a digest of the engine's own
   source code. Two verdicts with equal manifests were computed from the same inputs by the same code.

2. **A stored verdict cannot be edited without detection.** `seal` computes a digest over the canonical JSON of the
   whole serialised verdict (everything except the seal itself). With `VERIFICATION_SEAL_KEY` configured it is an
   HMAC-SHA256, so someone who can write the database but does not hold the key cannot forge a matching seal.
   Without a key it is a plain SHA-256: it detects accidental or careless edits, not a deliberate forger, and says
   so (`keyed: false`). The database additionally refuses UPDATE on the verdict tables (migration f3a9c1e7b254).

`verify_seal` re-derives the digest from what is stored and returns `valid`, `tampered`, `unsealed` or
`unverifiable` (a keyed seal checked without the key, or with a different key).
"""
from __future__ import annotations

import functools
import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ALGORITHM_KEYED = "hmac-sha256/canonical-json/v1"
ALGORITHM_UNKEYED = "sha256/canonical-json/v1"
SEAL_FIELD = "integrity"


def _default(o: Any) -> Any:
    if isinstance(o, (set, frozenset)):
        return sorted(o, key=str)
    return str(o)


def canonical(obj: Any) -> bytes:
    """Deterministic JSON: sorted keys, no whitespace, UTF-8. Equal values give equal bytes after a JSON round trip
    through the database (tuples and lists both become arrays)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=_default).encode()


def sha256_hex(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


@functools.lru_cache(maxsize=1)
def engine_code_digest() -> str:
    """SHA-256 over every source file of the v3 engine: a verdict records exactly which engine code produced it."""
    h = hashlib.sha256()
    root = Path(__file__).parent
    for p in sorted(root.glob("*.py")):
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def _host(target: str | None) -> str | None:
    if not target:
        return None
    parts = urlsplit(target if "://" in target else "//" + target)
    return parts.hostname or None


def inputs_manifest(bundle: Any, engine_version: str) -> dict[str, Any]:
    snap = bundle.snapshot
    manifest = getattr(snap, "manifest", None)
    runs = sorted((r.name, r.path or "", r.outcome, r.source) for r in bundle.test_runs)
    runtime = sorted(({"method": o.method, "result": o.result, "authorized": bool(o.authorized),
                       "artifact": o.artifact, "target_host": _host(o.target),
                       "criterion_index": o.criterion_index} for o in bundle.runtime), key=canonical)
    return {
        "engine": {"version": engine_version, "code_digest": engine_code_digest()},
        "requirement_sha256": sha256_hex(canonical([bundle.title, bundle.description, bundle.category,
                                                    list(bundle.acceptance_criteria)])),
        "revision": getattr(snap, "revision", None),
        "snapshot_digest": manifest.digest() if manifest is not None else None,
        "snapshot_complete": bool(getattr(snap, "complete", False)),
        "diff_sha256": sha256_hex(bundle.diff_text or ""),
        "diff_complete": bool(bundle.diff_complete),
        "test_runs": {"count": len(runs), "sources": sorted({r[3] for r in runs}),
                      "sha256": sha256_hex(canonical(runs))},
        "runtime": runtime,
    }


@functools.lru_cache(maxsize=1)
def _settings_key() -> str:
    try:
        from app.config import get_settings
        return get_settings().verification_seal_key or ""
    except Exception:  # noqa: BLE001 — the engine also runs outside the application (benchmarks, scripts)
        return ""


def _configured_key() -> bytes | None:
    raw = os.environ.get("VERIFICATION_SEAL_KEY", "") or _settings_key()
    return raw.encode() if raw else None


def key_id(key: bytes) -> str:
    """Names the key without revealing it, so a seal made with a rotated key is reported as unverifiable."""
    return sha256_hex(b"verisprint-seal-key-id\0" + key)[:16]


def _digest(body: dict[str, Any], key: bytes | None) -> str:
    data = canonical(body)
    return hmac.new(key, data, hashlib.sha256).hexdigest() if key else sha256_hex(data)


def seal(serialised: dict[str, Any], key: bytes | None = None, *, use_configured_key: bool = True) -> dict[str, Any]:
    k = key if key is not None else (_configured_key() if use_configured_key else None)
    body = {f: v for f, v in serialised.items() if f != SEAL_FIELD}
    out: dict[str, Any] = {"algorithm": ALGORITHM_KEYED if k else ALGORITHM_UNKEYED, "keyed": bool(k),
                           "digest": _digest(body, k)}
    if k:
        out["key_id"] = key_id(k)
    return out


def verify_seal(stored: dict[str, Any] | None, key: bytes | None = None, *,
                use_configured_key: bool = True) -> tuple[str, str]:
    if not isinstance(stored, dict) or not isinstance(stored.get(SEAL_FIELD), dict):
        return "unsealed", "the stored verdict carries no integrity seal (written before sealing existed, or stripped)"
    s = stored[SEAL_FIELD]
    body = {f: v for f, v in stored.items() if f != SEAL_FIELD}
    k = key if key is not None else (_configured_key() if use_configured_key else None)
    if s.get("algorithm") == ALGORITHM_UNKEYED and k:
        # anyone can compute an unkeyed digest: with a key in force, accepting one would let a forger downgrade
        return "unverifiable", ("the seal is unkeyed while a seal key is configured: it was written before the key "
                                "existed, or re-sealed by someone without the key")
    if s.get("algorithm") == ALGORITHM_UNKEYED:
        ok = hmac.compare_digest(str(s.get("digest", "")), _digest(body, None))
        return ("valid", "unkeyed SHA-256 matches (detects edits, not a forger who recomputes it)") if ok else \
            ("tampered", "the stored verdict differs from what was sealed")
    if s.get("algorithm") != ALGORITHM_KEYED:
        return "unverifiable", f"unknown seal algorithm {s.get('algorithm')!r}"
    if not k:
        return "unverifiable", "the seal is keyed and no VERIFICATION_SEAL_KEY is available to check it"
    if s.get("key_id") != key_id(k):
        return "unverifiable", "the seal was made with a different key (rotated?)"
    ok = hmac.compare_digest(str(s.get("digest", "")), _digest(body, k))
    return ("valid", "HMAC-SHA256 matches") if ok else ("tampered", "the stored verdict differs from what was sealed")
