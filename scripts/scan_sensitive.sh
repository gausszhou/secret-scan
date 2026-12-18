#!/usr/bin/env bash
# 文件名、HEAD 密钥前缀、低熵配置密码检查。
set -euo pipefail
source "$(dirname "$0")/common.sh"

workdir="$DEFAULT_WORKDIR"; extra=()
while [ $# -gt 0 ]; do
  case "$1" in
    --workdir) workdir="${2:-}"; shift 2 ;;
    --no-mask) extra+=(--no-mask); shift ;;
    *) die "未知参数: $1" ;;
  esac
done

python3 "$PROJECT_ROOT/scripts/sensitive_scan.py" --workdir "$workdir" "${extra[@]}"