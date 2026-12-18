#!/usr/bin/env python3
"""GitHub Secret scanning 告警核对 / 批量开启。

--mode alerts         仅读取告警（404 = 仓库未启用）
--mode enable-alerts  对未启用仓库开启并复核
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"


def token() -> str:
    t = (subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout or "").strip()
    if not t:
        raise SystemExit("无法获取 GitHub token，请先 gh auth login")
    return t


def request(method: str, url: str, tok: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(4):
        req = urllib.request.Request(url, method=method, data=data)
        req.add_header("Authorization", "token " + tok)
        req.add_header("Accept", "application/vnd.github+json")
        if data:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode() or "null")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            time.sleep(2)
    return 0, {}


def get_all_pages(url: str, tok: str) -> list:
    out, page = [], 1
    while True:
        sep = "&" if "?" in url else "?"
        status, data = request("GET", f"{url}{sep}per_page=100&page={page}", tok)
        if status != 200 or not isinstance(data, list):
            raise SystemExit(f"列表请求失败 HTTP {status}: {url}")
        out.extend(data)
        if len(data) < 100:
            break
        page += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["alerts", "enable-alerts"], default="alerts")
    ap.add_argument("--owner", required=True)
    ap.add_argument("--workdir", default=str(Path(__file__).resolve().parent.parent / "work"))
    ap.add_argument("--include-forks", action="store_true")
    args = ap.parse_args()

    tok = token()
    status, me = request("GET", f"{API}/user", tok)
    login = (me or {}).get("login", "")

    if login.lower() == args.owner.lower():
        repos = get_all_pages(f"{API}/user/repos?affiliation=owner", tok)
    else:
        repos = get_all_pages(f"{API}/users/{args.owner}/repos?type=owner", tok)
    if not args.include_forks:
        repos = [r for r in repos if not r.get("fork")]

    reports = Path(args.workdir).resolve() / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    out = reports / "gh_alerts.jsonl"

    counts = {"enabled": 0, "disabled": 0, "error": 0}
    total_alerts = 0
    with out.open("w", encoding="utf-8") as fh:
        for i, repo in enumerate(sorted(repos, key=lambda r: r["name"].lower()), 1):
            name = repo["name"]
            base = f"{API}/repos/{args.owner}/{name}"
            http, data = request("GET", f"{base}/secret-scanning/alerts?state=open&per_page=100", tok)
            count = len(data) if http == 200 and isinstance(data, list) else None
            if http == 200:
                counts["enabled"] += 1
                total_alerts += count
            elif http == 404:
                counts["disabled"] += 1
            else:
                counts["error"] += 1

            if args.mode == "enable-alerts" and http == 404:
                phttp, pdata = request("PATCH", base, tok, {
                    "security_and_analysis": {"secret_scanning": {"status": "enabled"}}
                })
                status_value = ((pdata.get("security_and_analysis") or {}).get("secret_scanning") or {}).get("status")
                if phttp == 200 and status_value == "enabled":
                    counts["disabled"] -= 1
                    counts["enabled"] += 1
                    http, count = 200, 0
                else:
                    counts["error"] += 1
                    http = phttp

            fh.write(json.dumps({"repo": name, "http": http, "count": count}) + "\n")
            if i % 20 == 0:
                print(f"... {i}/{len(repos)}", flush=True)

    print(f"仓库: {len(repos)} | enabled={counts['enabled']} disabled={counts['disabled']} error={counts['error']} | open alerts={total_alerts}")
    print(f"输出: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())