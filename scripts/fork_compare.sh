#!/usr/bin/env bash
# 可选：找出 fork 中相对上游多出的提交，便于只审阅本人改动。
set -euo pipefail
source "$(dirname "$0")/common.sh"

owner=""; workdir="$DEFAULT_WORKDIR"; jobs="${JOBS:-4}"
while [ $# -gt 0 ]; do
  case "$1" in
    --owner) owner="${2:-}"; shift 2 ;;
    --workdir) workdir="${2:-}"; shift 2 ;;
    --jobs) jobs="${2:-4}"; shift 2 ;;
    *) die "未知参数: $1" ;;
  esac
done
[ -n "$owner" ] || die "缺少 --owner"
require_cmd gh
mkdir -p "$workdir/reports"

forks=$(gh api --paginate "users/$owner/repos?per_page=100&type=owner" --jq '.[] | select(.fork==true) | .name')
[ -n "$forks" ] || { info "没有 fork 仓库"; exit 0; }
out="$workdir/reports/fork_compare.jsonl"; : > "$out"

printf '%s\n' "$forks" | while IFS= read -r name; do
  info=""
  for i in 1 2 3; do
    info=$(gh api "repos/$owner/$name" --jq '[.default_branch, (.parent.full_name // ""), (.parent.default_branch // "")] | @tsv' 2>/dev/null) && [ -n "$info" ] && break
    sleep 2
  done
  [ -n "$info" ] || { echo "{\"name\":\"$name\",\"error\":\"fetch failed\"}" >> "$out"; continue; }
  IFS=$'\t' read -r branch parent pbranch <<< "$info"
  [ -n "$parent" ] || { echo "{\"name\":\"$name\",\"error\":\"no parent\"}" >> "$out"; continue; }
  powner=${parent%%/*}
  cmp=""
  for i in 1 2 3; do
    cmp=$(gh api "repos/$owner/$name/compare/$powner:$pbranch...$owner:$branch" \
      --jq '{status:.status,ahead_by:.ahead_by,behind_by:.behind_by,commits:[.commits[]|{sha:.sha,author:(.author.login // ""),name:.commit.author.name,email:.commit.author.email,date:.commit.author.date,message:(.commit.message|split("\n")[0])}]}' 2>/dev/null) && [ -n "$cmp" ] && break
    sleep 2
  done
  if [ -z "$cmp" ]; then
    echo "{\"name\":\"$name\",\"error\":\"compare failed\",\"parent\":\"$parent\"}" >> "$out"
  else
    python3 -I -c "import json,sys;d=json.loads(sys.argv[1]);d['name']=sys.argv[2];d['parent']=sys.argv[3];print(json.dumps(d))" "$cmp" "$name" "$parent" >> "$out"
  fi
done

info "输出: $out"