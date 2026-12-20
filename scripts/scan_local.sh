#!/usr/bin/env bash
# 扫描本地 Git 仓库：镜像到 workdir/repos-local 后执行完整流水线。
set -euo pipefail
source "$(dirname "$0")/common.sh"

workdir="$DEFAULT_WORKDIR"; mirror_only=0; triage=""
paths=()

usage() {
  cat <<'EOF'
用法: ./scan.sh local <repo-path>... [--workdir DIR] [--mirror-only] [--triage FILE]

  <repo-path>     本地 Git 仓库路径（普通工作区或 bare 仓库均可）
  --workdir DIR   工作目录（默认 work/）
  --mirror-only   只镜像到 <workdir>/repos-local，不执行扫描
  --triage FILE   生成报告时附带人工分级 JSON

默认流程: 镜像克隆 -> gitleaks 全历史 -> sensitive 补充检查 -> stats -> report。
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --workdir) workdir="${2:-}"; shift 2 ;;
    --mirror-only) mirror_only=1; shift ;;
    --triage) triage="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    -*) die "未知参数: $1" ;;
    *) paths+=("$1"); shift ;;
  esac
done
[ ${#paths[@]} -gt 0 ] || { usage; die "缺少本地仓库路径"; }
require_cmd git
ensure_workdir "$workdir"

dest_dir="$workdir/repos-local"
mkdir -p "$dest_dir"

# 先统一校验路径，避免扫描到一半才发现无效输入。
declare -a abs_paths=() names=()
declare -A seen_names=()
for src in "${paths[@]}"; do
  abs="$(cd "$src" 2>/dev/null && pwd)" || die "路径不存在: $src"
  git -C "$abs" rev-parse --git-dir >/dev/null 2>&1 || die "不是 Git 仓库: $src"
  name="$(basename "$abs")"; name="${name%.git}"
  if [ -n "${seen_names[$name]:-}" ] && [ "${seen_names[$name]}" != "$abs" ]; then
    name="$name-$(printf '%s' "$abs" | git hash-object --stdin | cut -c1-8)"
  fi
  seen_names["$name"]="$abs"
  abs_paths+=("$abs"); names+=("$name")
done

# 镜像到 repos-local；同名但来源不同的仓库追加路径哈希避免覆盖。
ok=0
for i in "${!abs_paths[@]}"; do
  abs="${abs_paths[$i]}"; name="${names[$i]}"
  dest="$dest_dir/$name.git"
  if [ -d "$dest" ]; then
    old_url="$(git --git-dir="$dest" config --get remote.origin.url 2>/dev/null || true)"
    if [ -n "$old_url" ] && [ "$old_url" != "$abs" ]; then
      name="$name-$(printf '%s' "$abs" | git hash-object --stdin | cut -c1-8)"
      dest="$dest_dir/$name.git"
      seen_names["$name"]="$abs"
    fi
  fi
  tmp="$dest_dir/.$name.git.tmp.$$"
  rm -rf "$tmp"
  if ! git clone --mirror --quiet "$abs" "$tmp" 2>>"$workdir/clone-local.err"; then
    rm -rf "$tmp"
    die "镜像克隆失败: $abs（见 $workdir/clone-local.err）"
  fi
  rm -rf "$dest"
  mv "$tmp" "$dest"
  info "已镜像: $abs -> $dest"
  ok=$((ok + 1))
done

info "本地仓库镜像完成: $ok 个（$dest_dir）"
[ "$mirror_only" -eq 1 ] && exit 0

info "1/4 全历史扫描（gitleaks）"
bash "$PROJECT_ROOT/scripts/scan_gitleaks.sh" --workdir "$workdir"
info "2/4 补充检查（敏感文件名 / HEAD 前缀 / 低熵密码）"
bash "$PROJECT_ROOT/scripts/scan_sensitive.sh" --workdir "$workdir"
info "3/4 汇总统计"
python3 "$PROJECT_ROOT/scripts/collect_stats.py" --workdir "$workdir"
info "4/4 生成报告"
if [ -n "$triage" ]; then
  python3 "$PROJECT_ROOT/scripts/generate_report.py" --workdir "$workdir" --triage "$triage"
else
  python3 "$PROJECT_ROOT/scripts/generate_report.py" --workdir "$workdir"
fi
