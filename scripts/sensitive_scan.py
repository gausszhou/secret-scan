#!/usr/bin/env python3
"""敏感文件名、HEAD 密钥前缀、低熵配置密码检查。

默认对命中值脱敏，避免扫描过程再制造一份明文凭据。
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

FILE_PATTERN = re.compile(
    r"(^|/)(\.env(\..*)?|\.git-credentials|\.npmrc|\.pypirc|\.netrc|credentials|"
    r"id_rsa|id_ed25519|id_ecdsa|id_dsa)$|"
    r"\.(pem|key|p12|pfx|keystore)$",
    re.I,
)

HEAD_PATTERN = re.compile(
    r"(AKIA[0-9A-Z]{16}|LTAI[a-zA-Z0-9]{12,}|AKID[a-zA-Z0-9]{13,}|AKLT[a-zA-Z0-9_-]{16,}|"
    r"sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|"
    r"xox[bpoas]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|hf_[A-Za-z0-9]{30,}|"
    r"glpat-[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"LS0t[A-Za-z0-9+/=]{100,})"
)

LOW_ENTROPY = re.compile(
    r"(?i)(password|passwd|pwd|secret|token|api[_-]?key)[a-z0-9_]*\s*[:=]\s*"
    r"[\"']?([^\"'\s,;#]{4,60})"
)

# git grep 使用 POSIX ERE：不支持 (?i) 与 \s，用 -i 和 [[:space:]] 代替。
LOW_ENTROPY_GIT = r"""(password|passwd|pwd|secret|token|api[_-]?key)[a-z0-9_]*[[:space:]]*[:=][[:space:]]*["']?([^"'[:space:],;#]{4,60})"""

PLACEHOLDER = re.compile(
    r"(?i)(example|sample|placeholder|your[_-]|change[_-]?me|xxx|\*\*\*|redacted|"
    r"<[^>]+>|\$\{|%\(|#\{|process\.env|os\.environ|getenv|env\.|secretkeyref|"
    r"valuefrom|passwordref|_test|test_|mock|dummy|fake|todo|==|!=)"
)

CONFIG_GLOBS = [
    "*.env*", "*.yml", "*.yaml", "*.json", "*.toml", "*.ini", "*.conf",
    "*.properties", "docker-compose*", ".env*",
]


def mask(value: str) -> str:
    value = value.strip()
    if len(value) <= 6:
        return "***"
    return value[:4] + "…" + value[-3:]


def git(git_dir: str, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", f"--git-dir={git_dir}", *args],
        capture_output=True, text=True, check=check, timeout=120,
    )


def refs(git_dir: str) -> list[str]:
    p = git(git_dir, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags")
    return [x for x in p.stdout.splitlines() if x][:100]


def repo_dirs(workdir: Path) -> list[tuple[str, str]]:
    out = []
    for sub in ("repos", "repos-gitcode", "repos-local"):
        d = workdir / sub
        if not d.exists():
            continue
        for p in sorted(d.glob("*.git")):
            out.append((sub, str(p)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=str(Path(__file__).resolve().parent.parent / "work"))
    ap.add_argument("--no-mask", action="store_true", help="输出完整命中值（默认脱敏）")
    args = ap.parse_args()

    workdir = Path(args.workdir).resolve()
    reports = workdir / "reports"
    reports.mkdir(parents=True, exist_ok=True)

    files_out = reports / "sensitive_files.tsv"
    head_out = reports / "head_grep.tsv"
    low_out = reports / "low_entropy.tsv"
    for f in (files_out, head_out, low_out):
        f.write_text("", encoding="utf-8")

    counts = {"files": 0, "head": 0, "low": 0}
    for _, gd in repo_dirs(workdir):
        name = os.path.basename(gd)[:-4]

        # 1) 历史上出现过的敏感文件名
        p = git(gd, "log", "--all", "--pretty=format:", "--name-only", "--diff-filter=A")
        seen = set()
        for path in sorted(set(p.stdout.splitlines())):
            path = path.strip()
            if not path or path in seen or not FILE_PATTERN.search(path):
                continue
            seen.add(path)
            with files_out.open("a", encoding="utf-8") as fh:
                fh.write(f"{name}\t{path}\n")
            counts["files"] += 1

        ref_list = refs(gd)
        if not ref_list:
            continue

        # 2) 当前分支/tag 的密钥前缀
        p = git(gd, "grep", "-I", "-n", "-E", HEAD_PATTERN.pattern, *ref_list)
        for line in p.stdout.splitlines()[:5000]:
            masked = HEAD_PATTERN.sub(lambda m: mask(m.group(0)), line)
            with head_out.open("a", encoding="utf-8") as fh:
                fh.write(f"{name}\t{masked[:400]}\n")
            counts["head"] += 1

        # 3) 配置文件里的低熵密码
        p = git(gd, "grep", "-I", "-n", "-i", "-E", LOW_ENTROPY_GIT,
                *ref_list, "--", *CONFIG_GLOBS)
        seen_low = set()
        for line in p.stdout.splitlines()[:10000]:
            m = LOW_ENTROPY.search(line)
            if not m or PLACEHOLDER.search(line):
                continue
            value = m.group(2)
            key = (name, value)
            if key in seen_low:
                continue
            seen_low.add(key)
            shown = value if args.no_mask else mask(value)
            parts = line.split(":", 3)
            loc = ":".join(parts[:3]) if len(parts) >= 3 else line
            with low_out.open("a", encoding="utf-8") as fh:
                fh.write(f"{name}\t{loc}\t{shown}\n")
            counts["low"] += 1

    print(f"敏感文件名: {counts['files']}")
    print(f"HEAD 密钥前缀: {counts['head']}")
    print(f"低熵配置密码: {counts['low']}")
    print(f"输出: {files_out} / {head_out} / {low_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())