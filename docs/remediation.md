# 凭据泄露处置 runbook

适用于在公开仓库的代码或历史中发现 AK/SK、数据库密码、Token、私钥等情况。

> **第一原则：先轮换，再清理。**
> 凭据一旦进入公开历史，就应视为已泄露。删除代码、重写历史只能减少后续暴露，不能替代轮换。

## 1. 立即轮换

### MySQL / 数据库

```sql
-- 先确认账号的 host 范围
SELECT user, host FROM mysql.user WHERE user = '<user>';

-- 轮换实际使用的 host（示例）
ALTER USER '<user>'@'%' IDENTIFIED BY '<new-strong-password>';
FLUSH PRIVILEGES;
```

- 检查该实例的登录日志，确认是否存在异常来源。
- 业务不要继续使用 `root`；按库创建最小权限账号。
- 同一密码在其他系统复用时，一并轮换。

### MQTT / 消息队列

- 在 Broker（Mosquitto/EMQX 等）侧修改或删除共享账号。
- 检查 ACL：设备只能发布/订阅自己的主题。
- 更新所有客户端配置。

### 云厂商 AK/SK

- 在控制台禁用旧 Key → 新建最小权限 Key → 更新部署 → 观察一段时间后删除旧 Key。
- 检查云审计日志（ActionTrail / CloudAudit / CloudTrail）中的异常调用。

## 2. 代码修复

目标：仓库中不出现任何真实凭据，运行时从环境或构建配置注入。

### Spring Boot

```properties
spring.datasource.url=${DB_URL:jdbc:mysql://localhost:3306/app}
spring.datasource.username=${DB_USERNAME:root}
spring.datasource.password=${DB_PASSWORD}
```

`${DB_PASSWORD}` 不设默认值时，缺少环境变量会启动失败，这是期望行为。

### 普通 Java

优先读环境变量，未设置时回退到本地 properties：

```java
private static String getConfig(Properties p, String key, String envKey) {
    String v = System.getenv(envKey);
    return (v == null || v.trim().isEmpty()) ? p.getProperty(key) : v;
}
```

### Node.js / NestJS

```ts
const dbPassword = process.env.DB_PASSWORD;
if (!dbPassword) throw new Error('缺少环境变量 DB_PASSWORD');
// TypeORM: password: dbPassword
```

### Android

Gradle 从 `local.properties`（已 gitignore）或环境变量生成 `BuildConfig`：

```groovy
def localProperties = new Properties()
def f = rootProject.file('local.properties')
if (f.exists()) { f.withInputStream { localProperties.load(it) } }

def mqttConfig = { key, fallback -> System.getenv(key) ?: localProperties.getProperty(key, fallback) }
def escape = { v -> v.replace('\\', '\\\\').replace('"', '\\"') }

android {
  defaultConfig {
    buildConfigField "String", "MQTT_PASSWORD", "\"${escape(mqttConfig('MQTT_PASSWORD', ''))}\""
  }
}
```

`local.properties`、`.env`、`*.pem`、`keystore` 必须加入 `.gitignore`。

## 3. 重写历史

需要 `git-filter-repo`（单文件脚本即可，不必全局安装）：

```bash
curl -sSLo /tmp/git-filter-repo https://raw.githubusercontent.com/newren/git-filter-repo/main/git-filter-repo
chmod +x /tmp/git-filter-repo
```

### 3.1 替换文本（密码、Token）

```bash
printf 'OLD_SECRET==>***REMOVED***\n' > /tmp/replacements.txt
git clone --mirror https://github.com/<owner>/<repo>.git /tmp/repo.git
cd /tmp/repo.git
python3 /tmp/git-filter-repo --replace-text /tmp/replacements.txt --force
```

### 3.2 移除整个文件（私钥、证书）

```bash
python3 /tmp/git-filter-repo --invert-paths \
  --path ssl/key.pem --path ssl/cert.pem --force
```

### 3.3 校验

```bash
git log --all -p | grep -c 'OLD_SECRET'           # 期望 0
git log --all --full-history -- ssl/key.pem      # 期望为空
git rev-list --all --count                       # 与清理前比较
git rev-parse 'refs/heads/main^{tree}'           # 与清理前一致（HEAD 未变）
```

### 3.4 强制推送

```bash
git push --force https://github.com/<owner>/<repo>.git \
  'refs/heads/*:refs/heads/*' 'refs/tags/*:refs/tags/*'
```

- `refs/pull/*` 是 GitHub 只读 ref，不能推送。
- force-push 前记录远端 `git ls-remote`，确认没有并发提交。
- 通知协作者重新克隆；旧克隆仍保留旧历史。

## 4. 清理后的残留

force-push **不等于**彻底删除：

| 残留 | 说明 | 处理 |
|---|---|---|
| 旧提交 SHA | GitHub 会保留不可达对象，按 SHA 仍可能访问 | GitHub Support 清除缓存 |
| `refs/pull/*` | 已合并 PR 的只读 ref 仍指向旧提交 | GitHub Support 删除 refs |
| fork | fork 网络保留旧对象 | 逐个处理或用 Support |
| Release 源码包 | 基于旧 tag 生成 | 删除/重建 release |
| 本地克隆 | 协作者电脑上仍有旧历史 | 通知重新克隆 |
| 搜索引擎缓存 | 已抓取的页面 | 请求删除或等待过期 |

### GitHub Support 请求模板

```text
Subject: Purge leaked credential from repository history

Repositories: <owner>/<repo1>, <owner>/<repo2>
Leaked data: <type>, commits <sha1>, <sha2>, ...
The credential has been rotated.
History was rewritten with git filter-repo and force-pushed on <date>, but old
commits are still accessible by SHA, and the following pull refs still reference
the old commits: refs/pull/<n>/head, ...

Please purge cached views/unreachable commits and remove the stale pull refs.
```

> 只有完成轮换后，再在请求中写 “has been rotated”。

官方文档：<https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository>

## 5. 本机清理

- 删除含旧历史的镜像/工作副本（`work/repos`、临时重写目录）。
- 报告 JSON 中的 `Secret` / `Match` 字段做脱敏或删除。
- 不要将 `work/` 提交到任何仓库。
- 视需要清理 shell 历史、CI 日志、聊天记录中的凭据片段。

## 6. 检查清单

- [ ] 凭据已轮换，旧凭据已失效
- [ ] 登录/审计日志已检查
- [ ] 当前代码已移除凭据
- [ ] 部署环境已注入新变量
- [ ] 历史已重写并 force-push
- [ ] 新克隆验证：目标字符串 0 次
- [ ] 旧 SHA / PR refs 已提交 Support
- [ ] 协作者已重新克隆
- [ ] 本机扫描产物已清理
- [ ] Secret scanning + Push protection 已开启