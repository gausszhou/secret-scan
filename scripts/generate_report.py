#!/usr/bin/env python3
"""生成自包含 HTML 扫描报告。

输入:
  <workdir>/reports/repo_stats.json          collect_stats.py 生成
  <workdir>/reports/gitleaks*/​*.json         原始命中（自动脱敏展示）
  --triage triage.json                       人工分级结果（可选）

triage.json 结构见 README。
"""
import argparse
import datetime
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

MASKS = re.compile(r"[A-Za-z0-9+/=_-]{20,}")
INLINE_CODE = re.compile(r"`([^`]+)`")


def esc(v) -> str:
    return html.escape(str(v), quote=True)


def inline(v) -> str:
    s = esc(v)
    s = INLINE_CODE.sub(r"<code>\1</code>", s)
    return s.replace("\n", "<br>")


def mask_secret(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return "***"
    if "PRIVATE KEY" in s or "BEGIN " in s:
        return "***"
    if len(s) <= 8:
        return "***"
    return s[:4] + "…" + s[-3:]


def load_raw_findings(workdir: Path):
    rows = []
    for sub, source in (("gitleaks", "GitHub"), ("gitleaks-gitcode", "GitCode"), ("gitleaks-local", "Local")):
        for p in sorted((workdir / "reports" / sub).glob("*.json")):
            repo = p.stem
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            for f in data:
                secret = f.get("Secret") or f.get("Match") or ""
                rows.append({
                    "source": source,
                    "repo": repo,
                    "rule": f.get("RuleID", "?"),
                    "file": f.get("File", ""),
                    "line": f.get("StartLine", ""),
                    "commit": (f.get("Commit") or "")[:8],
                    "date": (f.get("Date") or "")[:10],
                    "author": f.get("Author", ""),
                    "secret": mask_secret(secret),
                })
    seen, out = set(), []
    for r in rows:
        key = (r["source"], r["repo"], r["rule"], r["file"], r["line"], r["commit"])
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    out.sort(key=lambda r: (r["repo"].lower(), r["rule"]))
    return out


CSS = r"""
:root{
  --bg:#f5f6fa;--panel:#fff;--ink:#151a26;--muted:#6b7280;--line:#e5e7ef;
  --brand:#4f46e5;--brand-soft:#eef2ff;--red:#dc2626;--red-soft:#fef2f2;
  --amber:#d97706;--amber-soft:#fffbeb;--blue:#0284c7;--blue-soft:#f0f9ff;
  --green:#059669;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
.wrap{max-width:1120px;margin:0 auto;padding:32px 22px 64px}
header.hero{background:linear-gradient(135deg,#312e81,#4f46e5 55%,#6366f1);color:#fff;border-radius:18px;padding:34px 36px;box-shadow:0 18px 40px rgba(49,46,129,.22)}
header.hero h1{margin:0 0 8px;font-size:30px;letter-spacing:.3px}
header.hero p{margin:0;color:#e0e7ff;max-width:820px}
.chips{margin-top:18px;display:flex;flex-wrap:wrap;gap:8px}
.chip{background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.22);padding:5px 11px;border-radius:999px;font-size:12.5px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin:18px 0 26px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px 20px;box-shadow:0 2px 6px rgba(16,24,40,.04)}
.kpi .label{color:var(--muted);font-size:12.5px;letter-spacing:.4px;text-transform:uppercase}
.kpi .value{font-size:30px;font-weight:700;margin-top:4px;line-height:1.15}
.kpi .hint{color:var(--muted);font-size:12.5px;margin-top:2px}
.kpi.red .value{color:var(--red)}.kpi.amber .value{color:var(--amber)}.kpi.green .value{color:var(--green)}
h2{font-size:20px;margin:34px 0 14px;letter-spacing:.2px}
h2 .count{color:var(--muted);font-weight:500;font-size:14px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:22px 24px;box-shadow:0 2px 6px rgba(16,24,40,.04);margin-bottom:14px}
.card.sev-high{border-left:5px solid var(--red)}
.card.sev-med{border-left:5px solid var(--amber)}
.card.sev-low{border-left:5px solid var(--blue)}
.sev{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;letter-spacing:.6px;padding:3px 9px;border-radius:999px;text-transform:uppercase}
.sev-high .sev{background:var(--red-soft);color:var(--red)}
.sev-med .sev{background:var(--amber-soft);color:var(--amber)}
.sev-low .sev{background:var(--blue-soft);color:var(--blue)}
.card h3{margin:10px 0 6px;font-size:17.5px}
.card .sub{color:var(--muted);font-size:13px;margin-bottom:12px}
dl.kv{display:grid;grid-template-columns:96px 1fr;gap:7px 14px;margin:12px 0 0}
dl.kv dt{color:var(--muted);font-size:13px}
dl.kv dd{margin:0}
code{font-family:var(--mono);font-size:12.8px;background:#f3f4f8;border:1px solid #e8eaf2;border-radius:5px;padding:1px 5px;word-break:break-all}
ul.locations{margin:6px 0 0;padding-left:20px}ul.locations li{margin:3px 0}
.note{background:var(--brand-soft);border:1px solid #dfe3ff;border-radius:10px;padding:12px 14px;font-size:13.5px;color:#3730a3;margin-top:14px}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden}
th,td{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{background:#fafbff;color:var(--muted);font-size:12px;letter-spacing:.4px;text-transform:uppercase;font-weight:600}
tr:last-child td{border-bottom:none}
td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.badge{display:inline-block;min-width:22px;text-align:center;border-radius:999px;padding:2px 7px;font-size:12px;font-weight:700}
.badge-red{background:var(--red-soft);color:var(--red)}
.muted{color:var(--muted)}.small{font-size:12.5px}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:1px}
.dot-on{background:var(--green)}.dot-off{background:#b6bcc9}
.coverage{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.cov{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px 20px}
.cov h3{margin:0 0 10px;font-size:16px}
.cov .row{display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px dashed var(--line);font-size:13.5px}
.cov .row:last-child{border-bottom:none}
ol.actions{margin:8px 0 0;padding-left:22px}ol.actions li{margin:8px 0}
ul.plain{margin:6px 0 0;padding-left:20px}ul.plain li{margin:5px 0}
.filter{display:flex;gap:10px;align-items:center;margin:10px 0}
.filter input{flex:1;max-width:360px;padding:9px 12px;border:1px solid var(--line);border-radius:9px;font:inherit;font-size:13.5px;background:#fff}
.filter input:focus{outline:2px solid #c7d2fe;border-color:#a5b4fc}
.table-wrap{max-height:640px;overflow:auto;border-radius:12px}
.table-wrap thead th{position:sticky;top:0;z-index:1}
details{margin-top:10px}
summary{cursor:pointer;color:var(--brand);font-weight:600;font-size:14px;padding:6px 0}
footer{margin-top:40px;color:var(--muted);font-size:12.5px;border-top:1px solid var(--line);padding-top:18px}
@media print{body{background:#fff}.wrap{max-width:none;padding:0}header.hero{box-shadow:none}.table-wrap{max-height:none;overflow:visible}details{display:block}details>summary{display:none}}
"""


def render(triage, stats, raw, workdir: Path) -> str:
    meta = (triage or {}).get("meta", {})
    findings = (triage or {}).get("findings", [])
    fps = (triage or {}).get("false_positives", [])
    completed = (triage or {}).get("completed", [])
    recs = (triage or {}).get("recommendations", [])
    limits = (triage or {}).get("limitations", [])
    cov_meta = meta.get("coverage", {})

    gh = [r for r in stats if r["platform"] == "GitHub"]
    gc = [r for r in stats if r["platform"] == "GitCode"]
    local = [r for r in stats if r["platform"] == "Local"]
    commits = sum(r["commits"] for r in stats)
    raw_total = len(raw)
    severity_counts = Counter(f.get("severity", "info") for f in findings)

    title = meta.get("title", "仓库密钥与隐私数据扫描报告")
    subject = meta.get("subject") or "扫描对象：workdir 中的镜像仓库。报告中的命中值已脱敏。"
    scan_date = meta.get("scan_date") or datetime.date.today().isoformat()
    tools = meta.get("tools", "gitleaks")
    chips = meta.get("chips", [])

    parts = []
    parts.append(f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title><style>{CSS}</style></head><body><div class="wrap">
<header class="hero"><h1>{esc(title)}</h1>
<p>{inline(subject)}</p><div class="chips">
<span class="chip">扫描日期 {esc(scan_date)}</span><span class="chip">{esc(tools)}</span>
{''.join(f'<span class="chip">{esc(c)}</span>' for c in chips)}
</div></header>""")

    parts.append(f"""<div class="kpis">
<div class="kpi"><div class="label">已扫描仓库</div><div class="value">{len(stats)}</div><div class="hint">{esc(' · '.join(x for x in [f'GitHub {len(gh)}', f'GitCode {len(gc)}', f'Local {len(local)}' if local else ''] if x))}</div></div>
<div class="kpi"><div class="label">扫描提交</div><div class="value">{commits:,}</div><div class="hint">全分支 / tag / PR refs</div></div>
<div class="kpi"><div class="label">原始命中</div><div class="value">{raw_total}</div><div class="hint">gitleaks 结果，需人工核实</div></div>
<div class="kpi red"><div class="label">分级问题</div><div class="value">{len(findings)}</div><div class="hint">高 {severity_counts.get('high',0)} · 中 {severity_counts.get('medium',0)} · 低 {severity_counts.get('low',0)}</div></div>
</div>""")

    if findings:
        parts.append('<h2>发现概览</h2><div class="card"><table><thead><tr><th>级别</th><th>问题</th><th>位置</th><th>状态</th></tr></thead><tbody>')
        for f in findings:
            sev = f.get("severity", "info")
            label = f.get("label") or {"high": "高", "medium": "中", "low": "低"}.get(sev, "信息")
            color = {"high": "var(--red-soft);color:var(--red)", "medium": "var(--amber-soft);color:var(--amber)", "low": "var(--blue-soft);color:var(--blue)"}.get(sev, "var(--line);color:var(--muted)")
            locs = f.get("locations", [])
            loc_html = "<br>".join(f"<code>{esc(x)}</code>" for x in locs) if locs else '<span class="muted">—</span>'
            parts.append(f'<tr><td><span class="badge" style="background:{color}">{esc(label)}</span></td>'
                         f'<td>{inline(f.get("title",""))}</td><td>{loc_html}</td><td>{inline(f.get("status",""))}</td></tr>')
        parts.append('</tbody></table></div>')

        parts.append(f'<h2>问题详情 <span class="count">{len(findings)} 项</span></h2>')
        for f in findings:
            sev = f.get("severity", "info")
            css_cls = {"high": "sev-high", "medium": "sev-med", "low": "sev-low"}.get(sev, "")
            label = f.get("label") or {"high": "高危", "medium": "中危", "low": "低危"}.get(sev, "信息")
            fields = f.get("fields", [])
            kv = ""
            if fields:
                kv = "<dl class=\"kv\">" + "".join(
                    f"<dt>{esc(x.get('label',''))}</dt><dd>{inline(x.get('value',''))}</dd>" for x in fields
                ) + "</dl>"
            locs = f.get("locations", [])
            loc_block = ""
            if locs and not any(x.get("label") == "位置" for x in fields):
                loc_block = '<dt>位置</dt><dd><ul class="locations">' + "".join(
                    f"<li><code>{esc(x)}</code></li>" for x in locs) + "</ul></dd>"
            if loc_block:
                kv = kv.replace("</dl>", loc_block + "</dl>") if kv else f'<dl class="kv">{loc_block}</dl>'
            action = f.get("action", "")
            parts.append(f'''<div class="card {css_cls}"><span class="sev">{esc(label)}</span>
<h3>{inline(f.get("title",""))}</h3><div class="sub">{inline(f.get("summary",""))}</div>{kv}
{f'<div class="note"><b>处置建议：</b>{inline(action)}</div>' if action else ''}</div>''')

    # 原始命中
    if raw:
        parts.append(f'<h2>原始 gitleaks 命中 <span class="count">{raw_total} 条（已脱敏）</span></h2><div class="card"><div class="note" style="margin:0 0 10px">以下为未经人工分类的原始结果，可能包含测试假值与上游代码。</div><div class="table-wrap"><table><thead><tr><th>仓库</th><th>规则</th><th>文件</th><th>行</th><th>提交</th><th>日期</th><th>作者</th><th>命中值</th></tr></thead><tbody>')
        for r in raw[:500]:
            parts.append(f'<tr><td><code>{esc(r["source"])}/{esc(r["repo"])}</code></td><td>{esc(r["rule"])}</td><td><code>{esc(r["file"])}</code></td>'
                         f'<td class="num">{esc(r["line"])}</td><td><code>{esc(r["commit"])}</code></td><td>{esc(r["date"])}</td>'
                         f'<td class="small">{esc(r["author"])}</td><td><code>{esc(r["secret"])}</code></td></tr>')
        parts.append('</tbody></table></div></div>')
        if raw_total > 500:
            parts.append(f'<div class="note">仅展示前 500 条，共 {raw_total} 条；完整数据见 reports/gitleaks/*.json。</div>')

    if fps:
        parts.append('<h2>已排除的误报</h2><div class="card"><table><thead><tr><th>仓库</th><th>命中</th><th>判定</th></tr></thead><tbody>')
        for x in fps:
            parts.append(f'<tr><td><code>{esc(x.get("repo",""))}</code></td><td class="num">{esc(x.get("count",""))}</td><td>{inline(x.get("reason",""))}</td></tr>')
        parts.append('</tbody></table></div>')

    # 覆盖
    gh_enabled = sum(1 for r in gh if r["alerts"] == "enabled")
    gh_disabled = sum(1 for r in gh if r["alerts"] == "disabled")
    gh_unknown = len(gh) - gh_enabled - gh_disabled
    local_cov = ''
    if local:
        local_cov = f'''<div class="cov"><h3>Local</h3>
<div class="row"><span>已扫描仓库</span><b>{len(local)}</b></div>
<div class="row"><span>扫描提交</span><b>{sum(r['commits'] for r in local):,}</b></div>
<div class="row"><span>镜像目录</span><b><code>repos-local/</code></b></div>
<div class="row"><span>官方告警能力</span><b>不适用</b></div>
</div>'''
    parts.append(f'''<h2>扫描覆盖</h2><div class="coverage">
<div class="cov"><h3>GitHub</h3>
<div class="row"><span>已扫描仓库</span><b>{len(gh)}</b></div>
<div class="row"><span>扫描提交</span><b>{sum(r['commits'] for r in gh):,}</b></div>
<div class="row"><span>跳过的 fork</span><b>{esc(cov_meta.get('github_forks_skipped','-'))}</b></div>
<div class="row"><span>Secret scanning</span><b>启用 {gh_enabled} · 未启用 {gh_disabled} · 未知 {gh_unknown}</b></div>
</div>
<div class="cov"><h3>GitCode</h3>
<div class="row"><span>已扫描仓库</span><b>{len(gc)}</b></div>
<div class="row"><span>扫描提交</span><b>{sum(r['commits'] for r in gc):,}</b></div>
<div class="row"><span>跳过的 fork</span><b>{esc(cov_meta.get('gitcode_forks_skipped','-'))}</b></div>
<div class="row"><span>官方告警能力</span><b>不适用</b></div>
</div>{local_cov}</div>''')

    if completed:
        parts.append('<h2>已完成</h2><div class="card"><ul class="plain">' + "".join(f"<li>{inline(x)}</li>" for x in completed) + '</ul></div>')
    if recs:
        parts.append('<h2>建议</h2><div class="card"><ol class="actions">' + "".join(f"<li>{inline(x)}</li>" for x in recs) + '</ol></div>')
    if limits:
        parts.append('<h2>限制与未覆盖项</h2><div class="card"><ul class="plain">' + "".join(f"<li>{inline(x)}</li>" for x in limits) + '</ul></div>')

    # 附录
    rows = []
    for r in stats:
        badge = f'<span class="badge badge-red">{r["hits"]}</span>' if r["hits"] else '<span class="muted">0</span>'
        rules = "，".join(f"{k} × {v}" for k, v in sorted(r["rules"].items(), key=lambda x: -x[1])) or "—"
        alerts = {"enabled": '<span class="dot dot-on"></span>已启用', "disabled": '<span class="dot dot-off"></span>未启用',
                  "error": '<span class="muted">错误</span>'}.get(r["alerts"], '<span class="muted">—</span>')
        rows.append(f'<tr data-name="{esc(r["repo"].lower())}"><td><code>{esc(r["repo"])}</code></td>'
                    f'<td class="num">{r["commits"]:,}</td><td class="num">{badge}</td>'
                    f'<td><span class="muted small">{esc(rules)}</span></td><td class="small">{alerts}</td></tr>')
    parts.append(f'''<h2>附录：逐仓库明细 <span class="count">{len(stats)} 个仓库</span></h2>
<div class="card"><div class="filter"><input id="repoFilter" type="search" placeholder="按仓库名过滤…" aria-label="过滤仓库"><span class="muted small">命中数为 gitleaks 原始结果。</span></div>
<details open><summary>展开 / 收起全部仓库</summary><div class="table-wrap"><table id="repoTable"><thead><tr><th>仓库</th><th class="num">提交数</th><th class="num">命中</th><th>命中规则</th><th>告警</th></tr></thead><tbody>
{''.join(rows)}</tbody></table></div></details></div>''')

    parts.append(f'''<footer><p><b>工作目录：</b><code>{esc(workdir)}</code></p>
<p><b>注意：</b>本报告对命中值做了脱敏；reports/ 下的原始 JSON 可能包含明文，请勿提交或公开。</p>
<p>由 secret-scan 生成 · gitleaks 全历史扫描 · 仅用于授权范围内的安全自查。</p></footer>
</div><script>
(function(){{var q=document.getElementById('repoFilter');var rows=document.querySelectorAll('#repoTable tbody tr');
q.addEventListener('input',function(){{var v=q.value.trim().toLowerCase();rows.forEach(function(tr){{tr.style.display=(!v||tr.dataset.name.indexOf(v)>=0)?'':'none';}});}});}})();
</script></body></html>''')

    return "".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=str(Path(__file__).resolve().parent.parent / "work"))
    ap.add_argument("--triage", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    workdir = Path(args.workdir).resolve()
    stats_path = workdir / "reports" / "repo_stats.json"
    if not stats_path.exists():
        raise SystemExit(f"缺少 {stats_path}，请先运行 ./scan.sh stats --workdir {workdir}")
    stats = json.loads(stats_path.read_text(encoding="utf-8"))

    triage = None
    if args.triage:
        triage = json.loads(Path(args.triage).read_text(encoding="utf-8"))

    raw = load_raw_findings(workdir)
    out = Path(args.out) if args.out else workdir / "reports" / "secret-scan-report.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(triage, stats, raw, workdir), encoding="utf-8")
    print(f"报告已生成: {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())