# Atomic Deploy Script & User-Facing Handover Templates

## 1. Template: Consolidated User Action Checklist (`《需你配合准备的步骤清单》`)

Present this **once** right after Phase 1 project analysis + Phase 2 server initialization:

```markdown
### 需你配合准备的步骤清单（共 3 项必做 + 1 项上线后按需补填）

服务器基础环境、1Panel 面板、数据库/缓存/对象存储中间件及高强度随机密钥均已在后台初始化。请配合完成以下准备：

#### 1. 添加域名 DNS 解析（保留 `@` 与 `www` 给官网）
请在域名控制台添加以下 `A` 记录指向 `<SERVER_IP>`：

| 主机记录 | 类型 | 记录值 | 完整域名 | 用途说明 |
| --- | --- | --- | --- | --- |
| `panel` | `A` | `<SERVER_IP>` | `panel.<domain>` | 1Panel 运维管理面板（HTTPS 签发后将关闭原始面板端口） |
| `admin` | `A` | `<SERVER_IP>` | `admin.<domain>` | 管理后台前端及管理端 `/api/*` |
| `<app>` | `A` | `<SERVER_IP>` | `<app>.<domain>` | 客户端 Web 前端及移动端 `/api/*` |
| `rustfs` | `A` | `<SERVER_IP>` | `rustfs.<domain>` | RustFS 对象存储 Web 管理控制台（反代 `:9001`） |
| `files` | `A` | `<SERVER_IP>` | `files.<domain>` | RustFS S3 API 及外部文件服务地址（反代 `:9000`，业务桶全私有） |

#### 2. 配置 Git 仓库只读部署公钥
请将以下服务器公钥添加到代码托管平台（Gitee / GitHub / GitLab）对应仓库的 **部署公钥**（只读权限即可）：
```text
<粘贴服务器 /root/.ssh/id_ed25519.pub 完整单行内容>
```

#### 3. 确认云厂商安全组放行端口
- 对公网放行：**`80/tcp`**、**`443/tcp`**（及管理员 SSH **`22/tcp`**）。
- 其余中间件与后端端口（`3306`/`6379`/`9000`/`9001`/`8080` 等）均已限制在宿主机 `127.0.0.1` 回环与容器内网，**无需也切勿在安全组放行**。

#### 4. 第三方外部凭据预告（不阻塞本次部署上线）
我已在 `/etc/<project>/*.env` 中填好全部数据库、缓存、对象存储及 64 位随机安全密钥，并写好了详细中文注释；系统将先以安全默认态启动上线。部署完成后，你可随时在 1Panel 文件管理中打开对应 `.env` 补填：
- `<列出项目实际发现的外部凭据，例如：SMTP 465 邮箱账号与客户端授权码、短信 AK/签名/模板、支付商户号、企微告警 Webhook 等>`

**上面第 1、2 步配好后告诉我一声，我立即为全部域名签发 HTTPS 证书并执行一键部署上线！**
```

---

## 2. Convention: Annotated `/etc/<project>/*.env` Files (`chmod 0600`)

Split by service boundary (`common.env` + `<service>.env`). Every variable MUST carry an explicit status tag in Chinese:

```dotenv
# =============================================================================
# <项目名> 公共环境变量配置（多后端容器共享加载）
# 路径：/etc/<project>/common.env（权限 0600，属主 root:root）
# 修改后生效方式：在 1Panel「容器 -> 编排 -> <project>-app」点击重启
# =============================================================================

# 【已自动配置】生产运行 Profile 与 1Panel 共享网络（1panel-network）数据库连接
SPRING_PROFILES_ACTIVE=prod
DB_HOST=1Panel-mysql
DB_PORT=3306
DB_NAME=<db_name>
DB_USERNAME=<db_app_user>
DB_PASSWORD=<auto_generated_strong_password>

# 【已自动配置】跨端共享主加密密钥（openssl rand -hex 32 生成，64 字节 ≥ 32 字节强校验）
# ⚠️ 核心资产警告：正式产生业务加密数据后切勿更换，否则历史加密数据将无法解密！
APP_CRYPTO_KEY=<auto_generated_64_hex_chars>

# 【必填（启用真实发信时）-待你填写】SMTP 发信配置（当前已设 SPRING_MAIL_HEALTH_ENABLED=false，留空不影响服务健康启动）：
#   - 国内企业邮推荐 465 SSL（如腾讯 smtp.exmail.qq.com / 阿里 smtp.qiye.aliyun.com）：PORT=465, SSL_ENABLE=true, STARTTLS_ENABLE=false
#   - 国际邮件商推荐 587 STARTTLS（如 Resend / SES / SendGrid）：PORT=587, SSL_ENABLE=false, STARTTLS_ENABLE=true
#   - 注意：PASSWORD 填邮箱后台生成的「客户端专用密码/授权码」，FROM 须与发信账号一致
SPRING_MAIL_HOST=
SPRING_MAIL_PORT=465
SPRING_MAIL_USERNAME=
SPRING_MAIL_PASSWORD=
```

---

## 3. Skeleton: Zero-Downtime Atomic One-Click Deploy & Rollback Script (`/opt/<project>/deploy-<project>.sh`)

Adapt repository names, build functions, health URLs, and shared-secret preflight checks to the target project. Ensure pure LF line endings (`0750`, `bash -n` verified):

Key structural invariants every generated `compose.yaml` & `deploy-<project>.sh` MUST preserve:
0. **Compose Network Isolation & Migration Ordering (`compose.yaml`)**:
   - Attach backend services to BOTH `default` (private inter-service RPC network) and `panel-deps` (`external: true`, `name: 1panel-network`, for DB/Redis/RustFS access), binding host ports strictly to `127.0.0.1:<port>:<port>`.
   - When multiple services share one database, chain `depends_on: <primary-migration-service>: { condition: service_healthy }` so schema migrations finish cleanly before dependent APIs start.
1. `set -Eeuo pipefail` + `umask 077` + `exec > >(tee -a "$log_file") 2>&1` started **before** `exec 9>"$history/deploy.lock"; flock -n 9` (so `tee` does not inherit the lock FD).
2. **Preflight gates before touching any image or site**:
   - `docker compose -f "$compose_file" config -q`
   - Validate required ≥32-byte secrets & cross-service secret equality via `docker compose config --format json`
   - Validate every git repo in `/opt/<project>-src/` has `git status --porcelain` empty, then `git pull --ff-only` and record `repo commit_sha` into `$record/commits`.
3. **Zero-downtime build-then-switch**:
   - Tag running service images as `<service>:prev-$release_id` and record in `$record/backend`.
   - Build all backend Docker images (`docker build --progress=plain -t <service>:local ...`) and all frontend static outputs into `$release/<site-name>/` while existing containers continue serving traffic.
   - Snapshot existing `/opt/1panel/www/sites/<domain>/index/` into `$record/<site-name>/` (excluding `/.well-known` and `/.user.ini`).
   - Recreate backend containers sequentially (`docker compose up -d --no-build --no-deps <service>`) and poll health endpoints until JSON `{"status":"UP"}` (on failure: dump container inspect + last 60 lines of `docker logs` AND `/app/logs/*.log`, aborting before touching frontends!).
   - Atomic `rsync -rtp --chmod=D755,F644 --delay-updates --delete-delay --exclude='/.well-known' --exclude='/.user.ini'` from `$release/<site-name>/` to `/opt/1panel/www/sites/<domain>/index/`.
   - Prune old `:prev-*` images beyond `KEEP_IMAGES` (default `3`).
4. **One-command `--rollback <release_id> [--confirm-db-compatible]`**:
   - Retags `<service>:prev-<release_id>` back to `<service>:local`, `--force-recreate`s containers with health checks, and restores site snapshots.

---

## 4. Mandatory Final Deliverables After Verification Passes

### Deliverable A: Permanent Project Manual (`docs/DEPLOY-<PROJECT>.md` in Workspace)
Write or update a self-contained Markdown manual in the project's docs directory (zero broken links, zero placeholder `example.com` where real production domains exist) containing:
0. **线上域名与服务拓扑总览表**（所有 HTTPS 域名、对应仓库/分支、容器回环端口与反代路径规则）
1. **服务器初始化基线**（数据盘 `/opt` + `/var/lib/docker` + SELinux `restorecon`、国内公共 DNS `223.5.5.5`、清华源 Docker CE + 华为云 SWR 基础镜像预拉取、1Panel 四个应用安装参数、Node/pnpm/Flutter 国内镜像工具链）
2. **数据库与私有对象存储初始化命令**（独立业务库账号、RustFS/MinIO 私有桶无匿名读策略要求）
3. **环境变量逐项参考（`common.env` / 各服务 `.env`）与 `compose.yaml` 全文**
4. **1Panel 站点 `proxy/*.conf` 反代配置全文、HTTPS 证书与面板原始端口收敛命令、原生 App 正式包编译指令（若有移动端）**
5. **五/多仓库检出与 1Panel 计划任务「一键部署」脚本全文及单侧发布参数表**
6. **上线全链路健康与安全边界验收命令、MySQL/RustFS/`/etc/<project>` 热备命令与 `--rollback` 回退命令**
7. **实战常见故障排查速查表**（覆盖本次部署实测遇到的真实坑点与排障命令）。

### Deliverable B: User Handover Summary (`《项目线上资料与凭据交付卡》` in Chat Reply)
Present concisely in your final reply:
1. **线上 HTTPS 访问入口与实测验收状态表**（面板、各业务 Web/API、RustFS 控制台、RustFS S3 API）
2. **核心运维登录凭据汇总**（1Panel 安全入口 URL + 账密、RustFS 控制台账密 + 已建私有桶、MySQL/Redis 内网账密及服务器备存文件路径）
3. **`/etc/<project>/*.env` 待用户按需补填项清单与重启生效路径**（明确哪些已自动配好切勿乱改，哪些待填第三方凭据及在 1Panel `容器 -> 编排` 一键重启方式）
4. **日常 1Panel 一键发版操作指引、移动端正式包打包命令（如适用）与已归档部署文档链接**。
