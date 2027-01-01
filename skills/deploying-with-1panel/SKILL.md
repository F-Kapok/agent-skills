---
name: deploying-with-1panel
description: >-
  Use when deploying any web, mobile-backend, or multi-repository software project to a Linux cloud server managed by 1Panel (or when initializing a fresh server with 1Panel, Docker Compose, OpenResty reverse proxy, SSL certificates, and one-click release tasks), especially when the user asks to set up a production environment, configure subdomains/HTTPS/env files, or automate one-click deployment on 1Panel（1Panel面板部署、云服务器初始化、线上环境搭建、多端容器化一键部署）.
---

# Deploying Projects to Production with 1Panel (1Panel 全自动生产部署与一键发布)

## Overview

End-to-end discipline and automation runbook for analyzing arbitrary single-repo or multi-repo projects and deploying them cleanly onto a Linux cloud server managed natively through **1Panel v2** (containers, OpenResty websites, Let's Encrypt HTTPS, Compose orchestration, and one-click scheduled release tasks).

**Core principle:** Auto-discover everything from code, auto-fill every machine-generatable secret and internal config, consolidate human dependencies into ONE clear checklist, verify every public/internal endpoint with real probes before claiming success, and leave behind a permanent project deployment manual plus a complete credentials & operations handover card.

**Violating the letter of these gates is violating the spirit of production reliability.**

---

## Non-Negotiable Architecture Rules

1. **100% Native 1Panel Visibility**:
   - Install middleware (**OpenResty** in `host` network mode; **MySQL / PostgreSQL**, **Redis**, **RustFS / MinIO** bound to `127.0.0.1` on `1panel-network`) via 1Panel App Store.
   - Register custom backend `compose.yaml` in 1Panel **Containers → Compose**, create all sites in **Websites**, manage certificates in **Websites → Certificates**, and register the release script in **Scheduled Tasks** (`status: Disable`, manual click to deploy).
   - Automate 1Panel v2 operations directly via root local Unix socket `/etc/1panel/agent.sock` (see [references/1panel-v2-api-and-nginx.md](references/1panel-v2-api-and-nginx.md)).
2. **Public Port Minimalism**:
   - Final public firewall / security group exposes **ONLY `80/tcp`, `443/tcp` (and admin `22/tcp`)**.
   - All databases, caches, object storage (`9000`/`9001`), and backend containers (`8080`, `8082`, etc.) bind strictly to `127.0.0.1` or stay internal on `1panel-network`.
   - Once `https://panel.<domain>/<entrance>` is verified `HTTP 200` over HTTPS, **immediately remove the raw 1Panel port from `firewalld`** (and instruct user to close it in cloud security group if opened).
3. **Complete Subdomain Coverage (Never Omit Object Storage Console & API)**:
   - Reserve `@` and `www` for the user's official website unless instructed otherwise.
   - Plan clean 3rd-level subdomains for every user-facing and ops surface:
     - `panel.<domain>` → 1Panel management UI (`127.0.0.1:<panel_port>`)
     - Frontend/App subdomains (e.g., `admin.<domain>`, `app.<domain>`, `card.<domain>`) → 1Panel static sites +同源 `/api/*` & WebSocket reverse proxy
     - **Whenever RustFS / MinIO is used, ALWAYS plan BOTH subdomains**:
       - `rustfs.<domain>` (or `oss.<domain>`) → Web Console (`127.0.0.1:9001`, preserving `Host $http_host` + WebSocket)
       - `files.<domain>` (or `s3.<domain>`) → S3 API (`127.0.0.1:9000`, preserving `Host $http_host` + unbuffered streaming, with private buckets verified `403` on anonymous access).
4. **SSL-Safe Nginx Customization (`proxy/*.conf`)**:
   - NEVER overwrite 1Panel's main `/opt/1panel/www/conf.d/<domain>.conf` directly without preserving its structure. Put all custom `location` blocks (API proxy, WebSocket exact match, internal `/actuator`/`/internal`/`/swagger` `404` guards, SPA `try_files`, S3 SigV4 headers) inside `/opt/1panel/www/sites/<domain>/proxy/*.conf`, which survives 1Panel SSL issuance, renewal, and HTTP→HTTPS changes.

---

## Five-Phase Execution Workflow

### Phase 1: Deep Automatic Project Analysis (Before Touching the Server)

Inspect all repositories in the workspace yourself — NEVER ask the user questions the codebase already answers:
1. **Topology & Branches**: Map every repo, deployment branch, build tool, runtime version (e.g. JDK 25 Gradle/Maven, Node 24 + pinned `pnpm@x.y.z` from `packageManager`, Flutter exact version from `.fvmrc` / `pubspec.lock`, Python/Go), and static output dir (`dist/`, `build/web/`).
2. **Configuration & Secrets Audit**: Read `application*.yml`, `.env*`, `Dockerfile`, `compose*.yaml`, and config classes to extract:
   - Exact environment variable names, minimum key lengths (e.g. ≥32 bytes for JWT / AES-256 / HMAC), shared secrets across services (e.g. `GC_CRYPTO_KEY` or internal RPC tokens), Redis logical DB separation, CORS origins, WebSocket paths, and DB migration mechanism (Liquibase/Flyway/Prisma/SQL).
   - Third-party credentials that only the human owns (SMTP host/auth code, SMS AK/templates, payment keys, WeCom/DingTalk webhooks, proxies) and how to set **safe startup defaults** (e.g. `SPRING_MAIL_HEALTH_ENABLED=false`, `REAL_SEND_ENABLED=false`) so services start `healthy` immediately before external keys are filled.
3. **Pre-Flight Code & Dockerfile Hardening**:
   - Fix obvious container blockers before pushing: missing multi-module `COPY` in Dockerfile, Alpine musl AWT `Fontconfig head is null` crash on Kaptcha/POI (prefer glibc `eclipse-temurin:<ver>-jre` + `fontconfig fonts-dejavu-core`), lockfile drift (`flutter pub get --enforce-lockfile` parity), and domestic build mirrors (see [references/china-cloud-acceleration-and-pitfalls.md](references/china-cloud-acceleration-and-pitfalls.md)).

### Phase 2: Server Provisioning, Auto-Filled `.env` & Consolidated User Checklist

Connect via BOM/CRLF-clean SSH helper (`< /dev/null` on non-heredoc commands; see [references/china-cloud-acceleration-and-pitfalls.md](references/china-cloud-acceleration-and-pitfalls.md)) and execute in parallel where possible:
1. **Disk, DNS & SELinux Baseline**:
   - Check `lsblk`! If an unmounted data disk exists while `/` is small, partition/format XFS, mount at `/opt` (UUID in `/etc/fstab`, `noatime`), bind-mount `/opt/docker` → `/var/lib/docker`, and run `restorecon -Rv /opt /var/lib/docker` (keep SELinux `enforcing`).
   - Fix flaky cloud ISP `/etc/resolv.conf` timeouts (`NetworkManager` `dns=none` + `223.5.5.5` / `119.29.29.29`).
2. **Toolchain, 1Panel & Middleware**:
   - Install Docker CE (Tsinghua mirror + fast domestic registry mirror config + `50m × 3` JSON log rotation; pre-pull heavy base images from Huawei Cloud SWR `swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/...` when available), 1Panel v2, OpenResty, DB, Redis, RustFS, and host frontend build tools (pinned Node/pnpm, Flutter via NJU mirror `https://mirror.nju.edu.cn/flutter` + `PUB_HOSTED_URL=https://pub.flutter-io.cn`).
   - Initialize dedicated app DB user (never run apps as DB `root`) and **pre-create all S3 buckets as PRIVATE** (zero anonymous public-read policy).
   - Generate server deploy SSH key (`/root/.ssh/id_ed25519.pub`).
3. **Auto-Fill Annotated `/etc/<project>/*.env` (`chmod 0600`)**:
   - Split into `common.env` + per-service `<service>.env` by least privilege.
   - Auto-generate and fill EVERY secret (`openssl rand -hex 32`), DB/Redis/RustFS password, real `1panel-network` container hostname (`docker network inspect 1panel-network`), CORS origin, and public URL.
   - Annotate **every single variable** in Chinese using the mandatory template in [references/deploy-script-and-handover-templates.md](references/deploy-script-and-handover-templates.md) (`# 【已自动配置】...` vs `# 【必填/选填-待你填写】...` with concrete domestic/international examples).
4. **Present ONE Consolidated User Action Checklist**:
   - Output the complete **《需你配合准备的步骤清单》** (exact format in [references/deploy-script-and-handover-templates.md](references/deploy-script-and-handover-templates.md)):
     1) **完整 DNS 解析表**（含 `panel`、各业务前后端、**`rustfs` 控制台与 `files` S3 API** 全部 `A` 记录）
     2) **Git 部署公钥**（附上刚生成的 `/root/.ssh/id_ed25519.pub` 全文，请用户添加到代码平台只读部署公钥）
     3) **云安全组端口核对**（`22` / `80` / `443`）
     4) **后续按需补填的第三方凭据预告**（明确说明不阻塞本次上线）。

### Phase 3: 1Panel Websites, Let's Encrypt HTTPS & Panel Lockdown

Once DNS + Git SSH key are active:
1. Verify all subdomains resolve (`223.5.5.5`) and `ssh -T git@...` authenticates.
2. Create all static and reverse-proxy sites in 1Panel via `/etc/1panel/agent.sock` and write `proxy/*.conf` rules (exact templates in [references/1panel-v2-api-and-nginx.md](references/1panel-v2-api-and-nginx.md)).
3. Issue Let's Encrypt HTTP-01 certificates (`autoRenew: true`, `nameserver1: "223.5.5.5"`) for **every** subdomain and bind HTTPS (`HTTPToHTTPS`, `TLSv1.2` + `TLSv1.3`).
4. Verify `https://panel.<domain>/<entrance>` returns `HTTP/2 200` and HTTP `80` redirects `301` to HTTPS, then **immediately remove the raw 1Panel port from `firewalld`**.

### Phase 4: Atomic One-Click Deployment & 1Panel Cronjob Integration

1. Clone all repos cleanly into `/opt/<project>-src` on their production branches.
2. Install `/opt/<project>/compose.yaml` (registered in 1Panel Compose UI) and `/opt/<project>/deploy-<project>.sh` (`0750`, pure LF, `bash -n` checked; template in [references/deploy-script-and-handover-templates.md](references/deploy-script-and-handover-templates.md)):
   - `flock` concurrency lock, clean Git working tree check, shared secret ≥32-byte parity check.
   - Build all backend images & frontend bundles **while old containers keep serving**; tag previous images `:prev-<release_id>` and snapshot static sites.
   - Roll out backends in dependency order waiting for real `/actuator/health` (`status == "UP"`), then atomic `rsync` static sites preserving `/.well-known` and `/.user.ini`.
3. Create **1Panel Scheduled Task `一键部署`** (`timeout: 3600`, `retryTimes: 0`, explicit `PATH` + domestic mirror env vars, schedule `Disable` for manual trigger) and **trigger it via 1Panel (`POST /api/v2/cronjobs/handle`)** so the panel execution path itself is battle-tested!

### Phase 5: Real Verification Gate, Documentation & Handover Card

1. **Mandatory Verification Gate (Run Fresh Commands — Zero Assumptions)**:
   - `docker compose ps` (all `healthy`) + local health probes returning `UP`.
   - Every HTTPS subdomain returning `HTTP 200` with `ssl_verify_result=0` and HTTP `80` → `301` HTTPS.
   - Real business public APIs + **AWT/Kaptcha image endpoint** (`/api/captcha` returning `200` base64 image, NEVER `500 Fontconfig`!) + Logback `/app/logs` writable (verify volume UID matches container `id -u`!).
   - Security boundary probes: public `/api/internal/*`, `/api/actuator/*`, `/api/swagger-ui/*` MUST return `404`; anonymous GET on private RustFS bucket URL `https://files.<domain>/<bucket>` MUST return `403`; AWS SigV4 signed `ListBuckets` via `Host: files.<domain>` and `Host: rustfs.<domain>` MUST return `200`; WebSocket handshake on `/api/.../ws` reaches backend (returns `101` or auth `400/401`, never `502/404`).
   - Run a second/incremental deploy (or verify `prev-*` tags) to confirm rollback points exist.
2. **Clean Up Temporary Credentials**:
   - Delete any temporary plaintext SSH password / `askpass` helper scripts on the local workspace/scratch machine and `/tmp` installers on the server.
3. **Deliver Two Permanent Artifacts** (templates in [references/deploy-script-and-handover-templates.md](references/deploy-script-and-handover-templates.md)):
   - **Project Deployment Manual (`docs/DEPLOY-<PROJECT>.md`)** written/updated inside the workspace, recording the exact live architecture, mirror/disk/DNS setup, annotated `.env` reference, Nginx `proxy/*.conf`, 1Panel one-click deploy/rollback/backup commands, native App build commands, and real troubleshooting table (with zero dead links).
   - **User-Facing Handover Summary & Credentials Card (`《项目线上资料与凭据交付卡》`)** in your final response: all HTTPS URLs, 1Panel & RustFS & DB/Redis credentials (plus server backup paths), exact `.env` fields awaiting user fill-in + how to restart Compose in 1Panel, and daily one-click release instructions.

---

## Red Flags — STOP Immediately If You Catch Yourself Thinking

- "I'll leave `JWT_KEY=REPLACE_ME` / `CRYPTO_KEY=REPLACE_ME` for the user to generate." → **STOP.** Generate 64-char hex keys with `openssl rand -hex 32` and fill them automatically.
- "RustFS/MinIO Console `:9001` only needs SSH tunnel, no need for a DNS record." → **STOP.** Always configure `rustfs.<domain>` (`:9001`) AND `files.<domain>` (`:9000`) over HTTPS with `Host $http_host`.
- "I'll ask the user for SMTP / SMS keys before setting up the server." → **STOP.** Provision everything first with health-safe defaults (`SPRING_MAIL_HEALTH_ENABLED=false`), bring the whole stack online, and list third-party `.env` items clearly for non-blocking fill-in.
- "The server is 40G `/` + unmounted `/dev/vdb` / `/dev/sda`, `/opt` on `/` is fine for tonight." → **STOP.** Mount the data disk to `/opt` and bind `/var/lib/docker` first, or Docker + DB + RustFS will blow up `/`.
- "Container is `healthy`, no need to test `/api/captcha`, `/api/internal/*`, or anonymous bucket `403`." → **STOP.** Run every Phase 5 verification probe.
- "Deployment succeeded, a quick chat message is enough without updating `DEPLOY.md`." → **STOP.** Always write/update the permanent deployment manual AND output the complete Project Credentials & Operations Handover Card.

## Rationalization Counter-Table

| Excuse | Reality |
| --- | --- |
| "Time is tight tonight, skip mounting the data disk or fixing `/etc/resolv.conf`." | Flaky ISP DNS adds 5s per lookup and causes 30-min build timeouts; unmounted data disk forces painful migration once DB has live data. Takes 60s upfront. |
| "Putting custom locations directly in `/opt/1panel/www/conf.d/<domain>.conf` works right now." | Enabling or renewing SSL in 1Panel regenerates `conf.d/<domain>.conf` and wipes custom locations unless placed in `sites/<domain>/proxy/*.conf`. |
| "A single shared `.env` for all backend containers is simpler." | Causes Redis logical DB collisions, leaks admin JWT secrets into public API containers, and confuses the user on which service uses what. Split `common.env` + `<service>.env`. |
| "`chunked_transfer_encoding off;` was in an old MinIO snippet." | Breaks AWS SDK v2 streaming SigV4 uploads on RustFS/MinIO. Keep HTTP/1.1 with `Host $http_host` and `proxy_request_buffering off`. |
| "`docker compose up -d --build` in 1Panel Cronjob is enough for one-click deploy." | Has no `flock` lock, no clean-repo/secret preflight, no `:prev-*` rollback image tags, no static-site rollback snapshot, and takes containers down during build errors. Use the atomic release script. |
