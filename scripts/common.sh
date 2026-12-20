#!/usr/bin/env bash
# 共享函数。其它脚本通过 source 引入。
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEFAULT_WORKDIR="$PROJECT_ROOT/work"

die()  { echo "error: $*" >&2; exit 1; }
info() { echo "[*] $*"; }

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "$1 未安装或不在 PATH"
}

gitleaks_bin() {
  if [ -n "${GITLEAKS_BIN:-}" ]; then
    [ -x "$GITLEAKS_BIN" ] || die "GITLEAKS_BIN 不可执行: $GITLEAKS_BIN"
    printf '%s\n' "$GITLEAKS_BIN"
    return
  fi
  if command -v gitleaks >/dev/null 2>&1; then
    command -v gitleaks
    return
  fi
  if [ -x "$PROJECT_ROOT/.tools/gitleaks" ]; then
    printf '%s\n' "$PROJECT_ROOT/.tools/gitleaks"
    return
  fi
  die "未找到 gitleaks。请安装到 PATH、设置 GITLEAKS_BIN，或运行 scripts/install_tools.sh"
}

gh_login() {
  gh api user --jq .login 2>/dev/null || die "gh 未登录，请先执行 gh auth login"
}

# 列出仓库为 TSV: name<TAB>fork<TAB>private<TAB>size
list_github_repos() {
  local owner="$1"
  if [ "$owner" = "$(gh_login)" ]; then
    gh api --paginate "user/repos?affiliation=owner&per_page=100" \
      --jq '.[] | [.name, (.fork|tostring), (.private|tostring), (.size|tostring)] | @tsv'
  else
    gh api --paginate "users/$owner/repos?per_page=100&type=owner" \
      --jq '.[] | [.name, (.fork|tostring), (.private|tostring), (.size|tostring)] | @tsv'
  fi
}

ensure_workdir() {
  mkdir -p "$1"/{repos,repos-gitcode,repos-local,reports/gitleaks,reports/gitleaks-gitcode,reports/gitleaks-local}
}