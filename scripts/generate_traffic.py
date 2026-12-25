"""Generates normal requests, client errors (4xx) and slow/failed requests (5xx)
so that metrics, logs and alerts have something to show.

Usage:
  python scripts/generate_traffic.py --rounds 200              # normal mixed traffic
  python scripts/generate_traffic.py --mode errors --seconds 150   # burst on /slow -> alerts fire
"""
import argparse
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.request


def call(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--rounds", type=int, default=100)
    parser.add_argument("--mode", choices=["mixed", "errors"], default="mixed")
    parser.add_argument("--seconds", type=int, default=150, help="duration of --mode errors")
    args = parser.parse_args()
    base = args.url.rstrip("/")
    stats = {}

    if args.mode == "errors":
        # 4 parallel clients keep calling /slow (slow + ~20 % 503) long enough
        # for the HighErrorRate / SlowResponses alerts (for: 30s / 1m) to fire
        end = time.time() + args.seconds

        def worker():
            while time.time() < end:
                s = call("GET", f"{base}/slow")[0]
                stats[s] = stats.get(s, 0) + 1
                left = max(0, int(end - time.time()))
                print(f"{left:4d}s left  status counts: {dict(sorted(stats.items()))}", end="\r")

        with ThreadPoolExecutor(max_workers=4) as pool:
            for _ in range(4):
                pool.submit(worker)
        print()
        return

    for i in range(args.rounds):
        status, body = call("POST", f"{base}/notes", {"title": f"note {i}", "body": "demo"})
        note_id = json.loads(body).get("id") if status == 201 else "x"
        results = [
            status,
            call("GET", f"{base}/notes")[0],
            call("GET", f"{base}/notes/{note_id}")[0],
            call("GET", f"{base}/health")[0],
        ]
        if random.random() < 0.3:
            results.append(call("GET", f"{base}/notes/does-not-exist")[0])   # 404 -> warning log
        if random.random() < 0.15:
            results.append(call("POST", f"{base}/notes", {"body": "no title"})[0])  # 400
        if random.random() < 0.2:
            results.append(call("GET", f"{base}/slow")[0])                   # slow / 503
        if random.random() < 0.5:
            results.append(call("DELETE", f"{base}/notes/{note_id}")[0])
        for s in results:
            stats[s] = stats.get(s, 0) + 1
        print(f"round {i + 1}/{args.rounds}  status counts: {dict(sorted(stats.items()))}", end="\r")
    print()


if __name__ == "__main__":
    main()
