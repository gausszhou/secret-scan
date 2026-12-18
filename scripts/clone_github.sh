#!/usr/bin/env bash
# 镜像克隆 GitHub 个人仓库（默认跳过 fork）。
set -euo pipefail
source "$(dirname "$0")/common.sh"

owner=""; workdir="$DEFAULT_WORKDIR"; include_forks=0; dry_run=0; jobs="${JOBS:-6}"

while [ $# -gt 0 ]; do
  case "$1" in
    --owner) owner="${2:-}"; shift 2 ;;
    --workdir) workdir="${2:-}"; shift 2 ;;
    --include-forks) include_forks=1; shift ;;
    --dry-run) dry_run=1; shift ;;
    --jobs) jobs="${2:-6}"; shift 2 ;;
    *) die "未知参数: $1" ;;
  esac
done
[ -n "$owner" ] || die "缺少 --owner"
require_cmd gh; require_cmd git
ensure_workdir "$workdir"

repos_json="$workdir/.repos.jsonl"
: > "$repos_json"
for i in 1 2 3 4; do
  if list_github_repos "$owner" > "$repos_json" && [ -s "$repos_json" ]; then break; fi
  sleep 2
done
[ -s "$repos_json" ] || die "无法获取 $owner 的仓库列表"

# 过滤 fork
if [ "$include_forks" -eq 1 ]; then
  cp "$repos_json" "$workdir/repos.tsv"
else
  awk -F'\t' '$2=="false"' "$repos_json" > "$workdir/repos.tsv"
fi

total=$(wc -l < "$workdir/repos.tsv")
info "目标仓库: $total（fork: $([ "$include_forks" -eq 1 ] && echo 包含 || echo 跳过)）"

if [ "$dry_run" -eq 1 ]; then
  awk -F'\t' '{print $1"\t"(($2=="true")?"fork":"")"\t"(($3=="true")?"private":"")}' "$workdir/repos.tsv"
  exit 0
fi

: > "$workdir/clone.err"; : > "$workdir/clone.fail"
awk -F'\t' '{print $1}' "$workdir/repos.tsv" | while IFS= read -r name; do
  [ -d "$workdir/repos/$name.git" ] || printf '%s\n' "$name"
done | xargs -r -P "$jobs" -I{} bash -c '
  name="$1"; workdir="$2"; owner="$3"
  if git -c credential.helper="!gh auth git-credential" clone --mirror --quiet \
      "https://github.com/$owner/$name.git" "$workdir/repos/$name.git" 2>>"$workdir/clone.err"; then
    :
  else
    echo "$name" >> "$workdir/clone.fail"
  fi
' _ "{}" "$workdir" "$owner"

ok=$(find "$workdir/repos" -maxdepth 1 -name '*.git' -type d | wc -l)
fail=$(wc -l < "$workdir/clone.fail" 2>/dev/null || echo 0)
info "克隆完成: 成功 $ok, 失败 $fail"
[ "$fail" -eq 0 ] || info "失败列表: $workdir/clone.fail"