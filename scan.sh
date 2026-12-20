#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cmd="${1:-help}"
if [ $# -gt 0 ]; then shift; fi

usage() {
  cat <<'EOF'
secret-scan — 仓库历史密钥扫描工具包

用法:
  ./scan.sh github   --owner <login> [--workdir DIR] [--include-forks] [--dry-run]
  ./scan.sh gitcode  --owner <login> [--workdir DIR] [--include-forks] [--dry-run]
  ./scan.sh local    <repo-path>... [--workdir DIR] [--mirror-only] [--triage FILE]
  ./scan.sh gitleaks --workdir DIR [--config FILE]
  ./scan.sh sensitive --workdir DIR
  ./scan.sh alerts   --owner <login> [--workdir DIR] [--include-forks]
  ./scan.sh enable-alerts --owner <login> [--workdir DIR] [--include-forks]
  ./scan.sh stats    --workdir DIR [--out FILE]
  ./scan.sh report   --workdir DIR [--triage FILE] [--out FILE]
  ./scan.sh fork-compare --owner <login> [--workdir DIR]
  ./scan.sh doctor
  ./scan.sh help

典型流程:
  1. ./scan.sh github --owner <login>          # 镜像克隆非 fork 仓库
  2. ./scan.sh gitleaks --workdir work         # 全历史扫描
  3. ./scan.sh sensitive --workdir work        # 文件名 / HEAD / 低熵密码
  4. ./scan.sh alerts --owner <login>          # 官方 secret scanning 告警
  5. ./scan.sh stats --workdir work
  6. ./scan.sh report --workdir work --triage triage.json
EOF
}

case "$cmd" in
  github)         exec bash "$ROOT/scripts/clone_github.sh" "$@" ;;
  gitcode)        exec bash "$ROOT/scripts/scan_gitcode.sh" "$@" ;;
  local)          exec bash "$ROOT/scripts/scan_local.sh" "$@" ;;
  gitleaks)       exec bash "$ROOT/scripts/scan_gitleaks.sh" "$@" ;;
  sensitive)      exec bash "$ROOT/scripts/scan_sensitive.sh" "$@" ;;
  alerts|enable-alerts)
                  exec python3 "$ROOT/scripts/github_alerts.py" --mode "$cmd" "$@" ;;
  stats)          exec python3 "$ROOT/scripts/collect_stats.py" "$@" ;;
  report)         exec python3 "$ROOT/scripts/generate_report.py" "$@" ;;
  fork-compare)   exec bash "$ROOT/scripts/fork_compare.sh" "$@" ;;
  doctor)
                  bash "$ROOT/scripts/doctor.sh" "$@" ;;
  help|-h|--help) usage ;;
  *)              usage; exit 2 ;;
esac