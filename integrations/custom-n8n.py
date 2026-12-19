#!/usr/bin/env python3
import sys, json, urllib.request

def main():
    if len(sys.argv) < 4:
        sys.exit(1)
    alert_file = sys.argv[1]
    hook_url = sys.argv[3]
    with open(alert_file, "r", encoding="utf-8") as f:
        alert_json = json.loads(f.read())
    req = urllib.request.Request(
        hook_url,
        data=json.dumps(alert_json).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    urllib.request.urlopen(req, timeout=5)

if __name__ == "__main__":
    main()
