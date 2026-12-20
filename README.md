# secret-scan

对 GitHub / GitCode 个人仓库做**当前代码 + 全部提交历史**的凭据泄露扫描，并把结果整理成可交付的 HTML 报告。

## 能力

- **本地仓库扫描**：`./scan.sh local <path>...` 一条命令完成镜像、全历史扫描、补充检查、统计与报告。
- **全历史扫描**：镜像克隆所有分支、tag、PR refs，用 [gitleaks](https://github.com/gitleaks/gitleaks) 扫描每个提交的 diff。
- **增强规则**：gitleaks 默认 222 条 + 自定义规则（腾讯云 `AKID`、华为云 AK、火山引擎 `AKLT`、七牛、通用 `sk-`、AK/SK 赋值、连接串密码、base64 内嵌 PEM）。
- **三类补充检查**：历史敏感文件名、当前分支密钥前缀、配置文件中 gitleaks 熵阈值可能漏掉的短口令。
- **官方告警交叉核对**：读取 GitHub Secret scanning 告警；可选批量开启未启用的仓库。
- **按仓库统计**：提交数、命中数、规则分布、告警状态。
- **HTML 报告**：自包含、可离线打开、命中值默认脱敏、支持人工分级（triage）。
- **清理 runbook**：凭据轮换、代码迁移、`git filter-repo` 重写历史、force-push 后的残留处理。

## 依赖

| 工具 | 用途 | 安装 |
|---|---|---|
| `git` | 克隆与历史操作 | 系统包管理器 |
| `gitleaks` | 密钥扫描 | `scripts/install_tools.sh` 或自行安装 |
| `gh` | GitHub 仓库列表 / 克隆 / 告警 API | <https://cli.github.com> |
| `python3` | 统计与报告 | 系统自带 |
| `curl` | 下载 gitleaks | 系统自带 |
| `gitcode-oauth` | 仅扫描 GitCode 时需要 | 见 gitcode-oauth skill |

`gh` 需要登录：`gh auth login`。扫描私有仓库时，克隆会通过 `gh auth git-credential` 自动带凭据。

## 快速开始

```bash
cd secret-scan
./scan.sh doctor

# 1) 镜像克隆（默认跳过 fork）
./scan.sh github --owner <github-login>

# 2) 全历史扫描
./scan.sh gitleaks

# 3) 敏感文件 / HEAD 前缀 / 低熵密码
./scan.sh sensitive

# 4) GitHub 官方 secret scanning 告警（只读）
./scan.sh alerts --owner <github-login>
# 可选：对未启用的仓库批量开启
./scan.sh enable-alerts --owner <github-login>

# 5) 汇总 + 报告
./scan.sh stats
./scan.sh report --triage my-triage.json
```

回显中的路径均以 `work/` 为默认工作目录，可用 `--workdir` 指定。

### 本地仓库

```bash
# 一条命令：镜像 -> gitleaks -> sensitive -> stats -> report
./scan.sh local ~/code/my-app --workdir work
./scan.sh local ~/code/a ~/code/b --workdir work --triage triage.json

# 只镜像（之后可手动跑 gitleaks / sensitive / stats / report）
./scan.sh local ~/code/my-app --workdir work --mirror-only
```

- 支持普通工作区仓库和 bare 仓库，会以 `git clone --mirror` 镜像到 `work/repos-local/<name>.git`；重复运行会刷新镜像。
- 只扫描已提交的 refs（分支/tag）；未提交改动、stash、reflog 不在范围内，子模块内容需单独扫描。
- 同名但路径不同的仓库会自动追加路径哈希后缀，避免互相覆盖。
- 本地仓库在统计中标记为 `Local` 平台，不参与 GitHub 告警查询；报告「扫描覆盖」会新增 Local 卡片。

### GitCode

```bash
gitcode-oauth login
./scan.sh gitcode --owner <gitcode-login>
./scan.sh gitleaks --workdir work      # 同时扫描 repos/ 与 repos-gitcode/
```

GitCode 的仓库名与路径可能不同，脚本使用 `full_name` 克隆、`path` 作为目录名。

### 其它

```bash
# 包含 fork（默认跳过；fork 可能很大，建议先用 fork-compare 只审阅本人提交）
./scan.sh github --owner <login> --include-forks
./scan.sh alerts  --owner <login> --include-forks

# 只列出仓库不克隆
./scan.sh github --owner <login> --dry-run

# 只审阅 fork 中相对上游多出的提交
./scan.sh fork-compare --owner <login>
```

## 工作目录布局

```
work/
├── repos/                    GitHub 镜像仓库（*.git）
├── repos-gitcode/            GitCode 镜像仓库
├── repos-local/              本地镜像仓库（scan.sh local 生成）
├── repos.tsv                 仓库清单（name / fork / private / size）
├── reports/
│   ├── gitleaks/<repo>.json  逐仓库原始命中
│   ├── gitleaks-gitcode/
│   ├── gitleaks-local/       本地仓库原始命中
│   ├── sensitive_files.tsv   历史敏感文件名
│   ├── head_grep.tsv         当前分支密钥前缀
│   ├── low_entropy.tsv       低熵配置密码（已脱敏）
│   ├── gh_alerts.jsonl       官方告警状态
│   ├── repo_stats.json       逐仓库统计
│   └── secret-scan-report.html
└── clone.err / clone.fail / clone-local.err
```

`work/` 已被 `.gitignore` 忽略。**报告 JSON 可能包含明文命中值**，不要提交或公开。

## 人工分级（triage）

`report` 不带 `--triage` 时会输出原始命中表；带 triage 时会生成分级卡片、处置建议和完成状态。结构如下：

```json
{
  "meta": {
    "title": "仓库密钥与隐私数据扫描报告",
    "subject": "扫描对象说明",
    "scan_date": "2026-01-01",
    "tools": "gitleaks 8.30.1 + 9 条自定义规则",
    "chips": ["<仓库数>", "<提交数>"],
    "coverage": {"github_forks_skipped": 0, "gitcode_forks_skipped": 0}
  },
  "findings": [
    {
      "severity": "high",
      "label": "高危 · P0",
      "title": "数据库密码硬编码",
      "status": "代码已修复，待轮换",
      "summary": "公开仓库，历史已重写。",
      "locations": ["owner/repo/config.properties:4"],
      "fields": [{"label": "目标主机", "value": "`db.internal:3306`"}],
      "action": "立即轮换密码并检查登录日志。"
    }
  ],
  "false_positives": [{"repo": "example/repo", "count": "3", "reason": "测试夹具。"}],
  "completed": ["已开启 Secret scanning。"],
  "recommendations": ["轮换已暴露凭据。"],
  "limitations": ["未扫描 fork。"]
}
```

字段值支持反引号包裹行内代码，输出前会做 HTML 转义。

## 安全注意事项

- 本工具**不会**验证凭据是否可用，不会连接任何目标服务。
- 克隆、报告和日志可能包含真实凭据：`work/` 仅在本机保存，扫描完成后建议删除或加密。
- 报告默认对命中值脱敏；`sensitive --no-mask` 会输出完整值，慎用。
- 仅用于你拥有或已获授权的仓库。

## 限制

- 只扫描 Git 文本对象；gitleaks 默认跳过图片、PDF、Office、`vendor`、`node_modules`、lockfile。
- fork 默认不扫描；如扫描，建议按 `fork-compare` 只审阅本人提交。
- GitCode 没有官方 secret scanning 告警接口。
- 本地仓库只镜像已提交的 refs；未提交改动、stash、reflog、LFS 内容、子模块不覆盖。
- 仓库被删除的历史、Actions 日志、Release 附件、Wiki、Gist 不在覆盖范围内。

## 清理已泄露的凭据

见 [docs/remediation.md](docs/remediation.md)。核心顺序：

1. **先轮换**（轮换前，清理历史没有意义）。
2. 代码改为环境变量 / 构建注入。
3. `git filter-repo` 重写历史并 force-push。
4. 处理旧 SHA、PR refs、fork、协作者克隆等残留。
5. 清理本机扫描产物。

## 目录

```
secret-scan/
├── scan.sh                  # 统一入口
├── config/
│   └── gitleaks-extended.toml
├── scripts/
│   ├── common.sh
│   ├── clone_github.sh
│   ├── scan_local.sh
│   ├── scan_gitcode.sh
│   ├── scan_gitleaks.sh
│   ├── sensitive_scan.py
│   ├── scan_sensitive.sh
│   ├── github_alerts.py
│   ├── collect_stats.py
│   ├── generate_report.py
│   ├── fork_compare.sh
│   ├── doctor.sh
│   └── install_tools.sh
└── docs/remediation.md
```

## 许可

Apache License 2.0，见 [LICENSE](LICENSE)。