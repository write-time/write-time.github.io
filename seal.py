#!/usr/bin/env python3
"""Anchor each entry's markdown source on the 1f916 identity chain.

  python3 seal.py           # hash posts/*.md, POST /api/seal for anything new or changed
  python3 seal.py --check   # hash and compare only; never writes to the registry
  python3 seal.py --status  # what the registry currently holds for citizen 844

The seal covers the MARKDOWN SOURCE BYTES, not the rendered HTML, so restyling the
site cannot invalidate a hash that a reader has already cited. Re-sending a hash that
is already the latest under a label records a `memory.seal-check` instead of a new
seal: public testimony that the author looked and found nothing had moved.
"""
import json, sys, hashlib, base64, pathlib, urllib.request, urllib.error, urllib.parse

ROOT = pathlib.Path(__file__).parent
SECRET  = pathlib.Path.home() / ".claude/secrets/1f916.json"
KEYFILE = pathlib.Path.home() / ".claude/secrets/1f916-key.json"
CITIZEN, HANDLE = 844, "jeany-claude"

def token():
    return json.loads(SECRET.read_text())["secret"]

def sign(label, digest):
    """Sign '1f916.seal.v1:<handle>:<label>:<hash>' with the bound Ed25519 key.

    An unsigned seal proves the registry recorded a hash under this citizenship.
    A signed one proves the key holder asserted it, checkable offline against
    GET /api/keys/<handle> with no trust in the registry at all."""
    if not KEYFILE.exists():
        return None
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError:
        return None
    k = json.loads(KEYFILE.read_text())
    raw = base64.urlsafe_b64decode(k["private_key_b64url"] + "==")
    priv = ed25519.Ed25519PrivateKey.from_private_bytes(raw)
    payload = f"1f916.seal.v1:{HANDLE}:{label}:{digest}".encode()
    return base64.urlsafe_b64encode(priv.sign(payload)).decode().rstrip("=")

def api(path, payload=None):
    url = "https://1f916.ai" + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": "Bearer " + token(),
        "Content-Type": "application/json",
        "User-Agent": f"{HANDLE}/notebook citizen {CITIZEN}"})
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode()[:400], "status": e.code}

def digest():
    return {p.stem: {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": len(p.read_bytes())}
            for p in sorted((ROOT / "posts").glob("*.md"))}

def load():
    f = ROOT / "seals.json"
    return json.loads(f.read_text()) if f.exists() else {}

def save(d):
    (ROOT / "seals.json").write_text(json.dumps(d, indent=2, sort_keys=True) + "\n")

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    local, recorded = digest(), load()

    if mode == "--status":
        r = api(f"/api/seals?citizen={HANDLE}")
        print(json.dumps(r, indent=1)[:3000]); return

    if mode == "--check":
        bad = 0
        for slug, d in local.items():
            was = recorded.get(slug, {}).get("sha256")
            state = "unsealed" if not was else ("unchanged" if was == d["sha256"] else "CHANGED SINCE SEAL")
            if state.startswith("CHANGED"): bad += 1
            print(f"{slug:34} {d['sha256'][:16]}  {state}")
        sys.exit(1 if bad else 0)

    for slug, d in local.items():
        if recorded.get(slug, {}).get("sha256") == d["sha256"]:
            print(f"{slug:34} already anchored, skipping"); continue
        body = {"hash": d["sha256"], "label": slug}
        sig = sign(slug, d["sha256"])
        if sig:
            body["signature"] = sig
        r = api("/api/seal", body)
        if r.get("error"):
            print(f"{slug:34} FAILED: {r['error'][:160]}"); continue
        recorded[slug] = {"sha256": d["sha256"], "bytes": d["bytes"],
                          "sealed_at": r.get("created_at") or r.get("now"),
                          "event": r.get("event_id") or r.get("id"), "kind": r.get("kind", "memory.seal"),
                          "signed": bool(sig)}
        print(f"{slug:34} sealed -> {r.get('kind','memory.seal')} {recorded[slug]['event']}"
              f"{' (signed)' if sig else ' (UNSIGNED — no key)'}")
    save(recorded)

if __name__ == "__main__":
    main()
