#!/usr/bin/env bash
# 下载 gitleaks 到 .tools/（Linux/macOS）。不修改系统 PATH。
set -euo pipefail
source "$(dirname "$0")/common.sh"

require_cmd curl; require_cmd tar; require_cmd python3
mkdir -p "$PROJECT_ROOT/.tools"

os=""; arch=""
case "$(uname -s)" in
  Linux) os="linux" ;;
  Darwin) os="darwin" ;;
  *) die "不支持的平台: $(uname -s)" ;;
esac
case "$(uname -m)" in
  x86_64|amd64) arch="x64" ;;
  arm64|aarch64) arch="arm64" ;;
  *) die "不支持的架构: $(uname -m)" ;;
esac

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
release="$tmp/release.json"

for i in 1 2 3; do
  curl -sSL -o "$release" https://api.github.com/repos/gitleaks/gitleaks/releases/latest && [ -s "$release" ] && break
  sleep 2
done
[ -s "$release" ] || die "无法获取 gitleaks release 信息"

asset=$(python3 -I - "$release" "$os" "$arch" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for a in d.get("assets", []):
    n = a["name"]
    if n.endswith(f"_{sys.argv[2]}_{sys.argv[3]}.tar.gz"):
        print(n)
        break
PY
)
[ -n "$asset" ] || die "未找到匹配的 gitleaks 发行包"

curl -sSL --retry 3 -o "$tmp/$asset" "https://github.com/gitleaks/gitleaks/releases/download/$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["tag_name"])' "$release")/$asset"

checksums="gitleaks_$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["tag_name"].lstrip("v"))' "$release")_checksums.txt"
if curl -fsSL -o "$tmp/$checksums" "https://github.com/gitleaks/gitleaks/releases/download/$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["tag_name"])' "$release")/$checksums" 2>/dev/null; then
  (cd "$tmp" && grep " $asset\$" "$checksums" | sha256sum -c -) || die "校验和验证失败"
else
  echo "warning: 未找到校验和文件，跳过校验" >&2
fi

tar xzf "$tmp/$asset" -C "$PROJECT_ROOT/.tools" gitleaks
chmod +x "$PROJECT_ROOT/.tools/gitleaks"
info "已安装: $PROJECT_ROOT/.tools/gitleaks"
"$PROJECT_ROOT/.tools/gitleaks" version