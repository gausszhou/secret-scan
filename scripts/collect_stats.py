#!/usr/bin/env python3
"""汇总逐仓库统计：提交数、gitleaks 命中、告警状态。输出 repo_stats.json。"""
import argparse
import json
import os
import subprocess
from collections import Counter, defaultdict
from pathlib import Path


def git_commits(git_dir: str) -> int:
    try:
        out = subprocess.check_output(
            ["git", f"--git-dir={git_dir}", "rev-list", "--all", "--count"],
            text=True, stderr=subprocess.DEVNULL, timeout=120,
        )
        return int(out.strip())
    except Exception:
        return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=str(Path(__file__).resolve().parent.parent / "work"))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    workdir = Path(args.workdir).resolve()
    reports = workdir / "reports"
    out_path = Path(args.out).resolve() if args.out else reports / "repo_stats.json"

    hits = Counter()
    rules = defaultdict(Counter)
    for sub in ("gitleaks", "gitleaks-gitcode"):
        for p in sorted((reports / sub).glob("*.json")):
            name = p.stem
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            for f in data:
                hits[name] += 1
                rules[name][f.get("RuleID", "?")] += 1

    alerts = {}
    alert_file = reports / "gh_alerts.jsonl"
    if alert_file.exists():
        for line in alert_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            alerts[d["repo"]] = "enabled" if d.get("http") == 200 else (
                "disabled" if d.get("http") == 404 else "error")

    rows = []
    for platform, sub in (("GitHub", "repos"), ("GitCode", "repos-gitcode")):
        d = workdir / sub
        if not d.exists():
            continue
        for p in sorted(d.glob("*.git")):
            name = p.name[:-4]
            rows.append({
                "repo": f"{platform}/{name}",
                "platform": platform,
                "commits": git_commits(str(p)),
                "hits": hits.get(name, 0),
                "rules": dict(rules.get(name, {})),
                "alerts": alerts.get(name, "-"),
            })

    rows.sort(key=lambda r: (-r["hits"], r["platform"], r["repo"].lower()))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    gh = [r for r in rows if r["platform"] == "GitHub"]
    gc = [r for r in rows if r["platform"] == "GitCode"]
    print(f"仓库: GitHub {len(gh)} / GitCode {len(gc)}")
    print(f"提交: {sum(r['commits'] for r in rows)}")
    print(f"gitleaks 命中: {sum(r['hits'] for r in rows)}")
    print(f"告警状态: enabled {sum(1 for r in gh if r['alerts'] == 'enabled')} / "
          f"disabled {sum(1 for r in gh if r['alerts'] == 'disabled')}")
    print(f"输出: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())