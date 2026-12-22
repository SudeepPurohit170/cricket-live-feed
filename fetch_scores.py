import json
import os
import urllib.request
import urllib.error
from datetime import datetime, timezone

API_KEY = os.environ.get("CRICAPI_KEY", "").strip()
if not API_KEY:
    raise RuntimeError("Missing CRICAPI_KEY environment variable in GitHub Secrets.")

BASE_URL = "https://api.cricapi.com/v1"
OUTPUT_FILE = "scores.json"


def fetch_endpoint(endpoint: str, offset: int = 0) -> dict:
    """Fetch a single CricketData / CricAPI v1 endpoint."""
    url = f"{BASE_URL}/{endpoint}?apikey={API_KEY}&offset={offset}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "PurohitCricketLive/1.0"}
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("status") != "success":
        reason = data.get("reason", "Unknown API error")
        print(f"[WARN] {endpoint} returned status={data.get('status')}: {reason}")
    return data


def main():
    merged_by_id = {}
    hits_info = {}

    # 1. Fetch live & recently completed matches (1 API hit)
    try:
        current_resp = fetch_endpoint("currentMatches", offset=0)
        for m in current_resp.get("data") or []:
            if m.get("id"):
                merged_by_id[m["id"]] = m
        if "info" in current_resp:
            hits_info = current_resp["info"]
        print(f"[OK] currentMatches: {len(current_resp.get('data') or [])} matches")
    except Exception as e:
        print(f"[ERROR] Failed currentMatches: {e}")

    # 2. Fetch upcoming & scheduled fixtures (1 API hit)
    try:
        all_resp = fetch_endpoint("matches", offset=0)
        added_upcoming = 0
        for m in all_resp.get("data") or []:
            mid = m.get("id")
            if not mid:
                continue
            # Keep currentMatches data if already present (it has fresher live scores)
            if mid not in merged_by_id:
                merged_by_id[mid] = m
                added_upcoming += 1
        if "info" in all_resp:
            hits_info = all_resp["info"]
        print(f"[OK] matches: added {added_upcoming} additional fixtures")
    except Exception as e:
        print(f"[ERROR] Failed matches: {e}")

    matches = list(merged_by_id.values())

    # Safety check: never overwrite a working scores.json with 0 matches
    if not matches:
        print("[SKIP] No matches fetched; keeping existing scores.json.")
        return

    # Sort: Live first, then Upcoming, then Results (newest date first within groups)
    def sort_key(m):
        if not m.get("matchEnded") and m.get("matchStarted"):
            group = 0  # Live
        elif not m.get("matchStarted"):
            group = 1  # Upcoming
        else:
            group = 2  # Result
        return (group, m.get("dateTimeGMT") or "")

    matches.sort(key=sort_key)

    output = {
        "status": "success",
        "last_updated_utc": datetime.now(timezone.utc).isoformat(),
        "total_matches": len(matches),
        "info": hits_info,
        "data": matches,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"[DONE] Wrote {len(matches)} unique matches to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
