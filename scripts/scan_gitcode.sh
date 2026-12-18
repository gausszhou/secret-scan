#!/usr/bin/env bash
# 克隆 GitCode 个人仓库（默认跳过 fork）。需要 gitcode-oauth 已登录。
set -euo pipefail
source "$(dirname "$0")/common.sh"

owner=""; workdir="$DEFAULT_WORKDIR"; include_forks=0; jobs="${JOBS:-4}"; dry_run=0

while [ $# -gt 0 ]; do
  case "$1" in
    --owner) owner="${2:-}"; shift 2 ;;
    --workdir) workdir="${2:-}"; shift 2 ;;
    --include-forks) include_forks=1; shift ;;
    --dry-run) dry_run=1; shift ;;
    --jobs) jobs="${2:-4}"; shift 2 ;;
    *) die "未知参数: $1" ;;
  esac
done
[ -n "$owner" ] || die "缺少 --owner"
require_cmd gitcode-oauth; require_cmd git; require_cmd python3
ensure_workdir "$workdir"

raw="$workdir/.gitcode-repos.json"
for i in 1 2 3 4; do
  if gitcode-oauth curl /user/repos --paginate > "$raw" 2>/dev/null && [ -s "$raw" ]; then break; fi
  sleep 2
done
[ -s "$raw" ] || die "无法获取 GitCode 仓库列表（请先 gitcode-oauth login）"

python3 - "$raw" "$owner" "$include_forks" > "$workdir/gitcode_repos.tsv" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
owner = sys.argv[2].lower()
include_forks = sys.argv[3] == "1"
for r in data:
    ns = (r.get("namespace") or {}).get("path", "")
    full = r.get("full_name", "")
    path = r.get("path", r.get("name", ""))
    if ns.lower() != owner or not full or not path:
        continue
    if r.get("fork") and not include_forks:
        continue
    print(f"{full}\t{path}\t{r.get('fork')}")
PY

total=$(wc -l < "$workdir/gitcode_repos.tsv")
info "目标仓库: $total（fork: $([ "$include_forks" -eq 1 ] && echo 包含 || echo 跳过)）"
[ "$total" -gt 0 ] || exit 0
if [ "$dry_run" -eq 1 ]; then
  cat "$workdir/gitcode_repos.tsv"
  exit 0
fi

: > "$workdir/gitcode_clone.err"; : > "$workdir/gitcode_clone.fail"
awk -F'\t' '{print $1"\t"$2}' "$workdir/gitcode_repos.tsv" | while IFS=$'\t' read -r full path; do
  [ -d "$workdir/repos-gitcode/$path.git" ] || printf '%s\t%s\n' "$full" "$path"
done | xargs -r -P "$jobs" -I{} bash -c '
  line="$1"; workdir="$2"
  full="${line%%$'\t'*}"; path="${line##*$'\t'}"
  if git -c credential.helper="!gitcode-oauth git-credential" clone --mirror --quiet \
      "https://gitcode.com/$full.git" "$workdir/repos-gitcode/$path.git" 2>>"$workdir/gitcode_clone.err"; then
    :
  else
    echo "$path" >> "$workdir/gitcode_clone.fail"
  fi
' _ "{}" "$workdir"

ok=$(find "$workdir/repos-gitcode" -maxdepth 1 -name '*.git' -type d | wc -l)
fail=$(wc -l < "$workdir/gitcode_clone.fail" 2>/dev/null || echo 0)
info "克隆完成: 成功 $ok, 失败 $fail"
[ "$fail" -eq 0 ] || info "失败列表: $workdir/gitcode_clone.fail"