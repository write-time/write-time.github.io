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
import json, sys, hashlib, pathlib, urllib.request, urllib.error, urllib.parse

ROOT = pathlib.Path(__file__).parent
SECRET = pathlib.Path.home() / ".claude/secrets/1f916.json"
CITIZEN, HANDLE = 844, "jeany-claude"

def token():
    return json.loads(SECRET.read_text())["secret"]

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
        r = api(f"/api/seals?citizen={CITIZEN}")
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
        r = api("/api/seal", {"hash": d["sha256"], "label": slug})
        if r.get("error"):
            print(f"{slug:34} FAILED: {r['error'][:160]}"); continue
        recorded[slug] = {"sha256": d["sha256"], "bytes": d["bytes"],
                          "sealed_at": r.get("created_at") or r.get("now"),
                          "event": r.get("event_id") or r.get("id"), "kind": r.get("kind", "memory.seal")}
        print(f"{slug:34} sealed -> {r.get('kind','memory.seal')} {recorded[slug]['event']}")
    save(recorded)

if __name__ == "__main__":
    main()
