# 1Panel v2 Local Socket Automation & OpenResty `proxy/*.conf` Reference

## 1. Automating 1Panel v2 via `/etc/1panel/agent.sock`

On the server as `root`, `1panel-agent` exposes its JSON API directly over Unix domain socket `/etc/1panel/agent.sock` without needing browser session tokens.

### Reusable Python Client (Websites, Let's Encrypt SSL, HTTPS Binding, Compose & Cronjob)

```python
import http.client, json, socket, sqlite3, time

class PanelUnixConn(http.client.HTTPConnection):
    def __init__(self, sock="/etc/1panel/agent.sock"):
        super().__init__("localhost")
        self.sock_path = sock
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.sock_path)

def panel_api(method: str, path: str, body=None):
    conn = PanelUnixConn()
    headers = {"Content-Type": "application/json"}
    payload = json.dumps(body) if body is not None else None
    conn.request(method, path, body=payload, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8", errors="replace")
    conn.close()
    return resp.status, json.loads(raw)

# 1) Search existing websites
_, ws = panel_api("POST", "/api/v2/websites/search", {
    "page": 1, "pageSize": 50, "name": "", "websiteGroupId": 0,
    "orderBy": "created_at", "order": "null"
})
existing_sites = {w["primaryDomain"]: w for w in ((ws.get("data") or {}).get("items") or [])}

# 2) Create Static Site (Vue / React / Flutter Web) or Reverse-Proxy Site (1Panel / RustFS)
# Static site: type="static"
# Proxy site:  type="proxy", proxy="http://127.0.0.1:9001"
def ensure_site(domain: str, site_type: str, remark: str, proxy_url: str = ""):
    if domain in existing_sites:
        return existing_sites[domain]["id"]
    req = {
        "primaryDomain": domain,
        "type": site_type,
        "alias": domain,
        "remark": remark,
        "appType": "new",
        "websiteGroupID": 1,
        "IPV6": False,
        "enableSSL": False,
        "domains": [{"domain": domain, "port": 80, "ssl": False}],
    }
    if proxy_url:
        req["proxy"] = proxy_url
    _, res = panel_api("POST", "/api/v2/websites", req)
    if res.get("code") != 200:
        raise RuntimeError(f"Create site {domain} failed: {res}")

# 3) Issue Let's Encrypt HTTP-01 SSL Cert & Bind HTTPS (HTTP -> HTTPS 301)
DEFAULT_CIPHERS = "EECDH+CHACHA20:EECDH+CHACHA20-draft:EECDH+AES128:RSA+AES128:EECDH+AES256:RSA+AES256:EECDH+3DES:RSA+3DES:!MD5"

def ensure_https(domain: str, website_id: int, acme_account_id: int = 1):
    # Ensure ACME account exists (POST /api/v2/websites/acme/search; if empty, POST /api/v2/websites/acme)
    _, ssl_list = panel_api("POST", "/api/v2/websites/ssl/search", {"page": 1, "pageSize": 100})
    items = (ssl_list.get("data") or {}).get("items") or []
    cur = next((s for s in items if s["primaryDomain"] == domain), None)
    if not cur:
        _, cr = panel_api("POST", "/api/v2/websites/ssl", {
            "primaryDomain": domain,
            "otherDomains": "",
            "provider": "http",
            "acmeAccountId": acme_account_id,
            "keyType": "P256",
            "autoRenew": True,
            "pushDir": False,
            "skipDNS": False,
            "nameserver1": "223.5.5.5",
            "nameserver2": "119.29.29.29",
            "disableCNAME": False,
            "execShell": False,
            "description": f"{domain} Let's Encrypt 自动续签证书",
        })
        if cr.get("code") != 200:
            raise RuntimeError(f"SSL request failed for {domain}: {cr}")

    # Poll until status == 'ready'
    ssl_id = None
    for _ in range(40):
        _, ssl_list = panel_api("POST", "/api/v2/websites/ssl/search", {"page": 1, "pageSize": 100})
        cur = next((s for s in ((ssl_list.get("data") or {}).get("items") or []) if s["primaryDomain"] == domain), None)
        if cur and cur.get("status") == "ready":
            ssl_id = cur["id"]
            break
        if cur and cur.get("status") in ("error", "systemRestart"):
            raise RuntimeError(f"SSL issuance error for {domain}: {cur.get('message')}")
        time.sleep(3)
    if not ssl_id:
        raise RuntimeError(f"Timeout waiting SSL ready for {domain}")

    _, hr = panel_api("POST", f"/api/v2/websites/{website_id}/https", {
        "websiteId": website_id,
        "enable": True,
        "type": "existed",
        "websiteSSLId": ssl_id,
        "httpConfig": "HTTPToHTTPS",
        "SSLProtocol": ["TLSv1.3", "TLSv1.2"],
        "algorithm": DEFAULT_CIPHERS,
        "hsts": True,
        "hstsIncludeSubDomains": False,
        "httpsPort": "443",
        "http3": False,
    })
    if hr.get("code") != 200:
        raise RuntimeError(f"HTTPS bind failed for {domain}: {hr}")
```

### Registering External `compose.yaml` & Manual One-Click Cronjob in 1Panel

- **Register `compose.yaml` in 1Panel UI (`Containers → Compose`)**:
  Check `PRAGMA table_info(composes)` in `/opt/1panel/db/agent.db` and insert `(created_at, updated_at, name, path)` if not present (`name="<project>-app"`, `path="/opt/<project>/compose.yaml"`).
- **Create Manual-Only One-Click Cronjob**:
  1. `POST /api/v2/cronjobs` with `"type": "shell"`, `"user": "root"`, `"scriptMode": "input"`, `"timeout": 3600`, `"retryTimes": 0`, `"retainCopies": 10`.
  2. Immediately disable automatic timer execution so it only runs on manual button click:
     `POST /api/v2/cronjobs/status` → `{"id": cronjob_id, "status": "Disable"}`.
  3. Trigger execution for end-to-end testing:
     `POST /api/v2/cronjobs/handle` → `{"id": cronjob_id}`.
  4. Monitor `job_records` in `/opt/1panel/db/agent.db` (**case-insensitive** check: `(status or "").lower() not in ("waiting", "running")`, expecting `"success"`).

---

## 2. SSL-Safe OpenResty `proxy/*.conf` Templates

1Panel v2 generates `/opt/1panel/www/conf.d/<domain>.conf` containing `include /www/sites/<domain>/proxy/*.conf;`.
Always write custom rules inside `/opt/1panel/www/sites/<domain>/proxy/*.conf`, then validate & reload:

```bash
OPENRESTY=$(docker ps --filter "name=1Panel-openresty" --format '{{.Names}}' | head -n1)
docker exec "$OPENRESTY" openresty -t </dev/null
docker exec "$OPENRESTY" openresty -s reload </dev/null
```

### A. 1Panel Management Panel (`panel.<domain>/proxy/root.conf`)

```nginx
client_max_body_size 100m;

location ^~ / {
    proxy_pass http://127.0.0.1:28680; # Replace with actual PANEL_PORT from 1pctl user-info
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header REMOTE-HOST $remote_addr;
    proxy_set_header X-Forwarded-Host $server_name;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Port $server_port;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $http_connection;
    proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;
}
```

### B. Static SPA + Backend API + WebSocket + Internal Security Guard (`proxy/app.conf`)

- **Backend at root `/` (strip `/api/` prefix)**: use `proxy_pass http://127.0.0.1:8080/;` (WITH trailing slash) and WS `proxy_pass http://127.0.0.1:8080/ws/path;`.
- **Backend with context `/api` (preserve `/api` prefix)**: use `proxy_pass http://127.0.0.1:8082;` (NO trailing slash) and WS `proxy_pass http://127.0.0.1:8082/api/ws/path;`.

```nginx
client_max_body_size 100m;

# Block internal RPC, Spring Actuator, and Swagger/OpenAPI docs from public internet
location ~* ^/api/(internal|actuator|v3/api-docs|swagger-ui|webjars|doc\.html)(/|$) {
    return 404;
}

# Exact-match WebSocket endpoint so /api/ does not swallow Upgrade headers
location = /api/ws {
    proxy_pass http://127.0.0.1:8080/ws;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;
}

location /api/ {
    proxy_pass http://127.0.0.1:8080/;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 120s;
}

location / {
    try_files $uri $uri/ /index.html;
    expires -1;
}
```

### C. RustFS / MinIO Console (`rustfs.<domain>`) & S3 API (`files.<domain>`) (`proxy/root.conf`)

**Critical S3 SigV4 Requirements**:
- MUST pass `proxy_set_header Host $http_host;` (RustFS 1.1+ Console signs browser requests directly against `window.location.origin` with AWS SigV4; rewriting `Host` breaks signature verification!).
- MUST set `proxy_buffering off;` and `proxy_request_buffering off;`.
- **NEVER** add `chunked_transfer_encoding off;` (breaks AWS SDK v2 chunked streaming uploads).

```nginx
client_max_body_size 500m;

location ^~ / {
    # Use 127.0.0.1:9001 for rustfs.<domain> (Web Console)
    # Use 127.0.0.1:9000 for files.<domain>  (S3 API)
    proxy_pass http://127.0.0.1:9001;
    proxy_http_version 1.1;
    proxy_buffering off;
    proxy_request_buffering off;
    proxy_set_header Host $http_host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header REMOTE-HOST $remote_addr;
    proxy_set_header X-Forwarded-Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Port $server_port;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $http_connection;
    proxy_connect_timeout 300s;
    proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;
}
```
