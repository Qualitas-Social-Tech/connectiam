# Development Environment Setup

## Option 1: frappe-docker (Recommended)

The official Frappe Docker setup is the recommended way to get a dev environment running.

### Official Resources
- **frappe-docker repo:** https://github.com/frappe/frappe_docker
- **Frappe development guide:** https://frappeframework.com/docs/user/en/getting-started/installation
- **Frappe Docker dev setup:** https://github.com/frappe/frappe_docker/blob/main/docs/development.md

### Quick start

1. Clone the frappe-docker repo:
   ```bash
   git clone https://github.com/frappe/frappe_docker.git
   cd frappe-docker
   ```

2. Start the development containers:
   ```bash
   docker compose -f compose.yaml -f overrides/compose.devcontainer.yaml up -d
   ```

3. Enter the container and initialize:
   ```bash
   docker compose exec frappe bash
   bench init --skip-redis-config-generation frappe-bench
   cd frappe-bench
   ```

4. Create a site:
   ```bash
   bench new-site dev.localhost --mariadb-root-password 123 --admin-password admin
   bench use dev.localhost
   ```

5. Get the apps:
   ```bash
   bench get-app --branch main https://github.com/<org>/raven
   bench get-app --branch main https://github.com/<org>/connectiam

   bench --site dev.localhost install-app raven
   bench --site dev.localhost install-app connectiam
   bench --site dev.localhost migrate
   ```

6. Start the dev server:
   ```bash
   bench start
   ```

   Site is now available at `http://dev.localhost:8000`.

## Option 2: Bench (native)

If you prefer a native install (Ubuntu/Debian):

### Official docs
- https://frappeframework.com/docs/user/en/installation

```bash
# Install bench CLI
pip install frappe-bench

# Initialize bench
bench init frappe-bench --frappe-branch version-15
cd frappe-bench

# Create site
bench new-site dev.localhost
bench use dev.localhost

# Get apps
bench get-app raven --branch main
bench get-app connectiam --branch main

bench --site dev.localhost install-app raven
bench --site dev.localhost install-app connectiam

bench start
```

## Raven Frontend Development

The Raven frontend is a React app. To develop it with hot-reload:

```bash
cd apps/raven/frontend
yarn install
yarn dev
```

This starts a Vite dev server. The Raven UI is served at the path configured in `vite.config.ts`.

## Useful Commands

```bash
# Run migrations after code changes
bench --site dev.localhost migrate

# Clear cache
bench --site dev.localhost clear-cache

# Open Frappe console (Python REPL with site context)
bench --site dev.localhost console

# Run a specific background job manually
bench --site dev.localhost execute connectiam.api.survey_api.rqjob_send_questions_to_raven

# Check scheduler status
bench doctor

# Watch logs
bench --site dev.localhost show-error-log
tail -f logs/frappe.log
```

## Fixtures

Reference data (Age Range, Gender, etc.) is managed via fixtures. After modifying fixture data:

```bash
# Export fixtures
bench --site dev.localhost export-fixtures --app connectiam

# Import fixtures (happens automatically on migrate)
bench --site dev.localhost migrate
```

## Key Files to Know

| File | Purpose |
|------|---------|
| `hooks.py` | App configuration: scheduled jobs, doc_events, fixtures, permissions |
| `permissions.py` | Custom permission queries and has_permission checks |
| `boot.py` | Data injected into client on page load |
| `bot_setup.py` | Auto-creates bot user and role on migrate |
| `integration_hooks/integration_hooks.py` | User lifecycle hooks (create Frappe/Raven users) |
