#!/usr/bin/env bash
# 检查本地依赖。
set -uo pipefail
source "$(dirname "$0")/common.sh"

echo "== 依赖检查 =="
for cmd in git gh python3 curl; do
  if command -v "$cmd" >/dev/null 2>&1; then
    printf '  ok   %-14s %s\n' "$cmd" "$("$cmd" --version 2>&1 | head -1)"
  else
    printf '  MISS %-14s\n' "$cmd"
  fi
done

if GL="$(gitleaks_bin 2>/dev/null)"; then
  printf '  ok   %-14s %s\n' "gitleaks" "$("$GL" version 2>&1 | head -1)"
else
  printf '  MISS %-14s 安装: scripts/install_tools.sh\n' "gitleaks"
fi

if command -v gitcode-oauth >/dev/null 2>&1; then
  printf '  ok   %-14s %s\n' "gitcode-oauth" "$(gitcode-oauth version 2>&1 | head -1)"
else
  printf '  opt  %-14s 仅扫描 GitCode 时需要\n' "gitcode-oauth"
fi

echo
echo "== GitHub 登录 =="
if gh auth status >/dev/null 2>&1; then
  gh auth status 2>&1 | sed 's/^/  /'
else
  echo "  未登录: gh auth login"
fi

echo
echo "== GitCode 登录 =="
if command -v gitcode-oauth >/dev/null 2>&1; then
  gitcode-oauth status 2>&1 | sed 's/^/  /'
fi