"""Look up ESV.org audio addresses for every chapter in a reading plan.

Reads the plan JSON (date -> {"ot", "nt", "focus"} or {"reading"}), asks the ESV
API for the audio of each distinct chapter, and writes {reference: mp3_url} to the
output JSON. The API key comes from the ESV_API_KEY environment variable and
is never written anywhere.

Usage: python3 scripts/esv_audio.py SJT2027.json SJT2027-audio.json [--dry-run]
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.esv.org/v3/passage/audio/?q="
PAUSE = 1.2  # seconds between requests: stays under ESV's 60 per minute


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def lookup(opener, key, ref):
    req = urllib.request.Request(API + urllib.parse.quote(ref), headers={"Authorization": "Token " + key})
    for attempt in range(5):
        try:
            opener.open(req, timeout=30)
            raise RuntimeError(f"{ref}: expected a redirect, got 200")
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308):
                loc = e.headers.get("Location")
                if not loc or not loc.startswith("https://audio.esv.org/"):
                    raise RuntimeError(f"{ref}: unexpected redirect {loc!r}")
                return loc
            if e.code == 429 or e.code >= 500:
                wait = int(e.headers.get("Retry-After") or 0) or 30 * (attempt + 1)
                print(f"  {ref}: HTTP {e.code}, waiting {wait}s", flush=True)
                time.sleep(wait)
                continue
            raise RuntimeError(f"{ref}: HTTP {e.code}")
    raise RuntimeError(f"{ref}: gave up after retries")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    plan_path, out_path = args
    plan = json.load(open(plan_path))
    refs = sorted({v for day in plan.values() if day for k in ("nt", "ot", "reading") if (v := day.get(k))})
    existing = json.load(open(out_path)) if os.path.exists(out_path) else {}
    todo = [r for r in refs if r not in existing]
    print(f"{len(refs)} distinct readings, {len(todo)} to look up", flush=True)
    if dry:
        print("\n".join(todo[:10]))
        return
    key = os.environ.get("ESV_API_KEY", "").strip()
    if not key:
        sys.exit("ESV_API_KEY is not set")
    opener = urllib.request.build_opener(NoRedirect)
    out = {r: existing[r] for r in refs if r in existing}
    for i, ref in enumerate(todo, 1):
        out[ref] = lookup(opener, key, ref)
        if i % 25 == 0:
            print(f"  {i}/{len(todo)}", flush=True)
            json.dump(out, open(out_path, "w"), indent=2, sort_keys=True)
        time.sleep(PAUSE)
    json.dump(out, open(out_path, "w"), indent=2, sort_keys=True)
    open(out_path, "a").write("\n")
    print(f"wrote {len(out)} audio links to {out_path}")


if __name__ == "__main__":
    main()
