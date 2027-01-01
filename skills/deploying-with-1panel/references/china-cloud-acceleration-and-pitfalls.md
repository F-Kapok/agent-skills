# Mainland China Cloud Server Acceleration & Production Pitfalls Guide

## 1. Windows-to-Linux Non-Interactive SSH Discipline

- **Strip UTF-8 BOM & CRLF**: PowerShell pipelines inject `\ufeff` and `\r\n` into `ssh root@ip "bash -s"`, breaking shebangs and heredocs. Pipe through Python `script.lstrip("\ufeff").replace("\r\n", "\n").encode("utf-8")`.
- **Prevent Stdin Hijacking (`< /dev/null`)**: Inside `bash -s`, commands like `docker exec` (without heredoc), `docker pull`, `ssh -n`, and `flutter` read remaining script lines from `stdin` unless redirected with `</dev/null`!
- **Always Clean Local Askpass**: If using a temporary `SSH_ASKPASS` helper in a scratch directory during deployment, **delete the askpass file containing the password immediately after deployment finishes**.

---

## 2. Unmounted Data Disk + `/var/lib/docker` + SELinux (`enforcing`)

Cloud VMs often ship with a 40–50 GB `/` root disk plus an unmounted 100–500 GB data disk (`/dev/vdb` or `/dev/sda`). Always check `lsblk -f` first!
Mount the data disk directly at `/opt` (default home of 1Panel, middleware data, and `/opt/<project>`) and bind-mount `/opt/docker` → `/var/lib/docker` while keeping SELinux `enforcing`:

```bash
# Verify blank disk name via lsblk -f before partitioning!
parted -s /dev/vdb mklabel gpt mkpart primary xfs 0% 100%
mkfs.xfs -f /dev/vdb1
DATA_UUID=$(blkid -s UUID -o value /dev/vdb1)
echo "UUID=${DATA_UUID} /opt xfs defaults,noatime 0 0" >> /etc/fstab
mkdir -p /opt && mount -a

mkdir -p /opt/docker /var/lib/docker
echo "/opt/docker /var/lib/docker none defaults,bind 0 0" >> /etc/fstab
mount -a
restorecon -Rv /opt /var/lib/docker
```

---

## 3. Cloud ISP Dead DNS Fix (`5s` Lookup Lag Killer)

Many cloud images place a flaky intranet DNS first in `/etc/resolv.conf`, causing every ACME check, Docker pull, Gradle dependency resolution, and npm fetch to stall 5–15 seconds per lookup. Fix permanently **without restarting `eth0`** (never drop the active SSH link):

```bash
mkdir -p /etc/NetworkManager/conf.d
cat > /etc/NetworkManager/conf.d/99-fast-dns.conf <<'EOF'
[main]
dns=none
EOF
cat > /etc/resolv.conf <<'EOF'
nameserver 223.5.5.5
nameserver 119.29.29.29
options timeout:1 attempts:2
EOF
systemctl reload NetworkManager || true
```

---

## 4. Battle-Tested Domestic Mirrors (Docker, Base Images, Java, Node, Flutter)

| Ecosystem | Broken / Throttled Source | Proven High-Speed China Configuration |
| --- | --- | --- |
| **Docker CE RPM (CentOS/RHEL 9)** | `download.docker.com` (timeout), `mirrors.aliyun.com/docker-ce` (~50 KB/s throttle) | **Tsinghua Tuna**: `sed -i 's+https://download.docker.com+https://mirrors.tuna.tsinghua.edu.cn/docker-ce+' /etc/yum.repos.d/docker-ce.repo` |
| **Docker Hub Mirrors (`daemon.json`)** | `docker.1ms.run` first (throttles large JDK layers to ~10–30 KB/s); `docker.xuanyuan.me` free tier busy | Set `"dns": ["223.5.5.5", "119.29.29.29"]` and `"registry-mirrors": ["https://docker.m.daocloud.io", "https://hub.rat.dev", "https://docker.1ms.run"]` + `50m × 3` `json-file` logs |
| **Heavy JDK/JRE/Node/Base Images** | Cold layers on public Docker proxies timing out BuildKit | Pre-pull directly from **Huawei Cloud SWR BGP mirror** (~15–25 MB/s): `docker pull swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/library/eclipse-temurin:25-jdk` and `docker tag` to canonical name |
| **Ubuntu `apt-get` inside Dockerfiles** | `archive.ubuntu.com` (~3–4 min for `curl tzdata`) | `sed -i 's\|http://archive.ubuntu.com\|http://mirrors.aliyun.com\|g; s\|http://security.ubuntu.com\|http://mirrors.aliyun.com\|g' /etc/apt/sources.list.d/ubuntu.sources 2>/dev/null \|\| true` (~4s!) |
| **Gradle / Maven** | Bare `mavenCentral()` / `services.gradle.org` | Wrapper: `https\://mirrors.cloud.tencent.com/gradle/gradle-<ver>-bin.zip`; Repos: prepend `https://maven.aliyun.com/repository/public` and `https://mirrors.cloud.tencent.com/nexus/repository/maven-public/` **before** `mavenCentral()` fallback |
| **Node.js & `pnpm`** | `registry.npmmirror.com` 404 on brand-new packages or `ERR_PNPM_MINIMUM_RELEASE_AGE_VIOLATION` | Use **Tencent npm mirror** `https://mirrors.cloud.tencent.com/npm/` (or sync npmmirror via `PUT https://registry-direct.npmmirror.com/<pkg>/sync`), and export `pnpm_config_minimum_release_age="0"` |
| **Flutter SDK & Web Artifacts** | `storage.flutter-io.cn` frequently returns Cloudflare `522` timeout | Download SDK & set `FLUTTER_STORAGE_BASE_URL="https://mirror.nju.edu.cn/flutter"` (Nanjing Univ mirror), while keeping **`PUB_HOSTED_URL="https://pub.flutter-io.cn"`** (must match `pubspec.lock`!) |

### Flutter `--enforce-lockfile` & Modern Web Build Discipline
- Server Flutter SDK version MUST match the project's `.fvmrc` / `pubspec.lock` version, and `PUB_HOSTED_URL` MUST match the host recorded inside `pubspec.lock`.
- If a repo bumped `.fvmrc` without re-locking SDK-pinned transitive deps (`test_api`, `listen`), re-lock cleanly with `PUB_HOSTED_URL=https://pub.flutter-io.cn flutter pub get` and commit `pubspec.lock`.
- Use modern flags: `flutter --no-version-check pub get --enforce-lockfile` and `flutter --no-version-check build web --release --no-pub --no-wasm-dry-run` (do NOT pass removed `--no-web-resources-cdn` on Flutter 3.50+).

---

## 5. Container Runtime Traps Caught Only by Real Endpoint Probes

1. **Java AWT `Fontconfig head is null` on Kaptcha / POI Excel / PDF**:
   - Alpine musl OpenJRE (`bellsoft/liberica-openjre-alpine`, etc.) throws `RuntimeException: Fontconfig head is null` on `DefaultKaptcha.createImage` even with DejaVu installed, and breaks glibc native libs (Playwright, RocksDB).
   - **Fix**: Standardize runtime stage on glibc **`eclipse-temurin:<ver>-jre`** and install `curl tzdata fontconfig fonts-dejavu-core`. Always probe `GET /api/captcha` after deploy!
2. **Non-Root Container User vs Named Volume UID Mismatch (`Permission denied` on `/app/logs`)**:
   - Docker initializes named volumes (`app-admin-logs:/app/logs`) using the image directory's UID **only on first volume creation**. Switching base distro (e.g. Alpine `UID 100` → Ubuntu `UID 999`) leaves the existing volume owned by `100:101`, causing Logback startup crash.
   - **Fix**: Verify `docker run --rm --entrypoint sh <image> -c 'echo "$(id -u):$(id -g)"'` matches `ls -ldn /var/lib/docker/volumes/<vol>/_data`, or fix explicit UID (`-u 10001`) across images.
3. **1Panel Container Hostnames on `1panel-network`**:
   - 1Panel App Store names containers `1Panel-mysql` (or `1Panel-mysql-xxxx`), `1Panel-redis`, `1Panel-rustfs` — NOT `mysql` or `redis`. Always run `docker network inspect 1panel-network --format '{{range .Containers}}{{println .Name}}{{end}}'` and write the exact container names into `common.env`.
4. **RustFS / MinIO Private Bucket Pre-Creation**:
   - Pre-create all business buckets via S3 SigV4 API or Console **with zero anonymous public policy** before first app startup (prevents legacy upload code from auto-creating buckets with public-read policy). Verify `curl -o /dev/null -w '%{http_code}' https://files.<domain>/<bucket>` returns **`403`**.
5. **Domestic Cloud Port 25 Outbound Block (SMTP)**:
   - Domestic cloud providers block outbound TCP `25`. Pre-configure SMTP defaults for port **`465` SSL** (`SSL_ENABLE=true`, `STARTTLS_ENABLE=false`, 10s timeouts), include clear comments for port `587` STARTTLS international providers, and set **`SPRING_MAIL_HEALTH_ENABLED=false`** so `/actuator/health` stays `UP` before the user fills in SMTP credentials.
