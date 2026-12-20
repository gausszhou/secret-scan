#!/usr/bin/env bash
# 对 workdir 下的所有镜像仓库做 gitleaks 全历史扫描。
set -euo pipefail
source "$(dirname "$0")/common.sh"

workdir="$DEFAULT_WORKDIR"; config="$PROJECT_ROOT/config/gitleaks-extended.toml"; jobs="${JOBS:-6}"

while [ $# -gt 0 ]; do
  case "$1" in
    --workdir) workdir="${2:-}"; shift 2 ;;
    --config) config="${2:-}"; shift 2 ;;
    --jobs) jobs="${2:-6}"; shift 2 ;;
    *) die "未知参数: $1" ;;
  esac
done
[ -f "$config" ] || die "规则文件不存在: $config"
GL="$(gitleaks_bin)"
ensure_workdir "$workdir"

log="$workdir/reports/gitleaks.log"
fail="$workdir/reports/gitleaks.fail"
: > "$log"; : > "$fail"

scan_dir() {
  local dir="$1" out="$2"
  [ -d "$dir" ] || return 0
  find "$dir" -maxdepth 1 -name '*.git' -type d -print0 | \
    xargs -0 -r -P "$jobs" -I{} bash -c '
      repo="$1"; outdir="$2"; gl="$3"; config="$4"; log="$5"; fail="$6"
      name=$(basename "$repo" .git)
      "$gl" detect --source "$repo" --config "$config" \
        --report-format json --report-path "$outdir/$name.json" \
        --log-opts="--all" --no-banner --exit-code 0 >> "$log" 2>&1 \
        || echo "$name" >> "$fail"
    ' _ "{}" "$out" "$GL" "$config" "$log" "$fail"
}

scan_dir "$workdir/repos" "$workdir/reports/gitleaks"
scan_dir "$workdir/repos-gitcode" "$workdir/reports/gitleaks-gitcode"
scan_dir "$workdir/repos-local" "$workdir/reports/gitleaks-local"

reports=$(find "$workdir/reports/gitleaks" "$workdir/reports/gitleaks-gitcode" "$workdir/reports/gitleaks-local" -name '*.json' 2>/dev/null | wc -l)
fails=$(wc -l < "$fail" 2>/dev/null || echo 0)
info "扫描完成: 报告 $reports 份, 失败 $fails"
[ "$fails" -eq 0 ] || info "失败列表: $fail"