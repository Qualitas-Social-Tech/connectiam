# Deployment

## Production Stack

Connectiam runs on the standard Frappe production stack:

| Component | Role |
|-----------|------|
| **Nginx** | Reverse proxy, SSL termination, static files |
| **Gunicorn** | Python WSGI server for the Frappe web process |
| **Redis** (x3) | Cache, queue (RQ background jobs), and real-time (Socket.IO) |
| **MariaDB** | Primary database |
| **Supervisor** or **systemd** | Process management |
| **Node.js** | Socket.IO server for real-time events |

## Frappe Cloud (Recommended)

Connectiam can be deployed on [Frappe Cloud](https://frappecloud.com), which provides managed hosting for Frappe apps with zero infrastructure setup.

### Setup

1. **Add apps** — in the FC dashboard, add the GitHub repos for `raven` and `connectiam`.
2. **Create a bench** — select Frappe v15 and add both apps.
3. **Create a site** — FC handles MariaDB, Redis, Nginx, SSL, and process management automatically.
4. **Install apps** — install `raven` and `connectiam` on the site from the dashboard.

### Site config

Set the required site config fields (see [Site Config Fields](#site-config-fields-production) below) via **Site > Site Config** in the FC dashboard.

### Updates

Push to the configured branch and trigger a deploy from the FC dashboard, or enable auto-deploy for automatic deployments on push.

### What FC manages for you

- Nginx, Gunicorn, Redis, MariaDB, Supervisor
- SSL certificates (auto-provisioned)
- Backups and monitoring
- Scheduler and RQ workers

## Docker Deployment (Alternative)

The production environment uses [frappe-docker](https://github.com/frappe/frappe_docker).

### Custom image

Since Connectiam depends on Raven (see [Dependencies](./dependencies.md)) and the `connectiam` app, you need a custom Docker image. The typical approach uses the `apps.json` file to specify which apps to include:

```json
[
  {
    "url": "https://github.com/<org>/frappe",
    "branch": "version-15"
  },
  {
    "url": "https://github.com/<org>/raven",
    "branch": "main"
  },
  {
    "url": "https://github.com/<org>/connectiam",
    "branch": "main"
  }
]
```

Build the image:
```bash
export APPS_JSON_BASE64=$(base64 -w 0 apps.json)

docker build \
  --build-arg=APPS_JSON_BASE64=$APPS_JSON_BASE64 \
  --build-arg=FRAPPE_PATH=https://github.com/<org>/frappe \
  --build-arg=FRAPPE_BRANCH=version-15 \
  --tag=connectiam:latest \
  https://github.com/frappe/frappe_docker.git
```

### Docker Compose

Use the `compose.yaml` from frappe-docker as a base and point the image to your custom build. Key environment variables:

```yaml
x-backend-defaults:
  environment:
    DB_HOST: db
    DB_PORT: "3306"
    REDIS_CACHE: redis-cache:6379
    REDIS_QUEUE: redis-queue:6379
    REDIS_SOCKETIO: redis-socketio:6379
```

### Site creation

```bash
docker compose exec backend bench new-site <site> \
  --mariadb-root-password <password> \
  --admin-password <password>

docker compose exec backend bench --site <site> install-app raven
docker compose exec backend bench --site <site> install-app connectiam
docker compose exec backend bench --site <site> migrate
```

## Site Config Fields (Production)

The following fields must be set manually in `site_config.json` on the production site. They are **not** included in version control for security reasons.

```bash
bench --site <site> set-config <key> <value>
```

### Required

| Field | Description | Used by |
|-------|-------------|---------|
| `sinch_key_id` | Sinch API key ID (UUID) | Phone login SMS delivery |
| `sinch_key_secret` | Sinch API key secret | Phone login SMS delivery |
| `sinch_project_id` | Sinch project ID (UUID) | Phone login SMS delivery |
| `sinch_phone_number` | Sender phone number (E.164 format, e.g. `+34...`) | Phone login SMS delivery |
| `firebase_service_account` | Firebase service account JSON object (see below) | FCM push notifications |

All four Sinch fields must be set together. If any are missing, phone-based login will fail with "Sinch configuration variables are not set".

**Firebase service account:** Download from Firebase Console > Project Settings > Service Accounts > Generate New Private Key. Paste the entire JSON file contents as a single string value in site_config. On Frappe Cloud, set it via Site > Site Config.

### Optional

| Field | Description | Default | Used by |
|-------|-------------|---------|---------|
| `push_relay_server_url` | URL of the push notification relay server | *(none)* | Raven mobile push notifications |
| `server_script_enabled` | Enable/disable server scripts | `true` | Raven server-side scripting |
| `host_name` | Public-facing URL of the site | auto-detected | Frappe core, login links |
| `developer_mode` | Enable developer features (disable on production) | `0` | Frappe core |

### Connectiam Global Settings (in-app)

These are set via the Frappe desk UI, not site_config:

| Field | Description |
|-------|-------------|
| `bot_user` | Raven bot user (auto-created as `connectiambot@example.com` on migrate) |
| `gmaps_api_key` | Google Maps API key for location features |

## Post-deployment Checklist

1. **Configure site_config.json** — set all required fields from the table above
2. **Configure Connectiam Global Settings** — set `bot_user` and `gmaps_api_key` via desk

3. **Create the initial workspace:**
   - Create a `Connectiam Workspace` record
   - Add admin users as `Connectiam Workspace Member`

4. **Verify scheduled jobs:**
   - Check that the Frappe scheduler is running (`bench doctor`)
   - Confirm RQ workers are processing the `long` queue (survey jobs run there)

5. **Verify Raven:**
   - Confirm the bot user is online (should auto-start within 10 minutes)
   - Test DM channel creation by creating a test beneficiary

6. **SSL / Domain:**
   - Configure Nginx for SSL (Let's Encrypt or custom cert)
   - Set `site_config.json` → `host_name` to the production URL

## Updating

```bash
# Pull latest code
docker compose exec backend bench get-app --branch main connectiam
docker compose exec backend bench get-app --branch main raven

# Run migrations
docker compose exec backend bench --site <site> migrate

# Restart
docker compose restart
```

## Monitoring

- **Error Log:** Frappe desk > Error Log (or `bench --site <site> show-error-log`)
- **RQ Dashboard:** Monitor background jobs at `/api/method/frappe.utils.scheduler.get_scheduler_status`
- **Database size:** Watch for table bloat on `tabRaven Poll`, `tabRaven Message`, `tabRaven Poll Option`
