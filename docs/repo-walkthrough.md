# Repo Walkthrough

## Directory Structure

```
connectiam/
|-- connectiam/
|   |-- hooks.py                          # App config: jobs, doc_events, fixtures, permissions
|   |-- permissions.py                    # Permission queries for 22+ doctypes (workspace filtering)
|   |-- boot.py                           # Injects roles & workspace into client bootinfo
|   |-- bot_setup.py                      # Creates bot user & AI Bot role on migrate
|   |
|   |-- api/                              # 25 API modules (~6,200 lines total)
|   |   |-- activity_api.py               # Activity CRUD, scheduling, recurrence
|   |   |-- calendar_api.py               # Calendar view and event queries
|   |   |-- survey_api.py                 # Survey delivery via Raven polls
|   |   |-- survey_scheduling_scheduler.py # Auto-assigns surveys based on rules
|   |   |-- phone_login.py               # SMS login via Sinch
|   |   |-- beneficiary_absence_workflow.py # Absence detection and notifications
|   |   |-- raven_ai_bot.py              # Bot interaction logic
|   |   |-- bot_status.py                # Bot heartbeat (10-min cycle)
|   |   `-- ...                           # 16 more modules
|   |
|   |-- custom_hooks/
|   |   `-- custom_field_hooks.py         # Links Custom Fields to workspaces
|   |
|   |-- integration_hooks/
|   |   `-- integration_hooks.py          # User lifecycle: create Frappe/Raven users on insert
|   |
|   |-- connectiam/
|   |   |-- doctype/                      # 65 doctype definitions
|   |   |   |-- beneficiary/
|   |   |   |-- volunteer/
|   |   |   |-- activity/
|   |   |   |-- survey/
|   |   |   |-- survey_user/
|   |   |   |-- connectiam_workspace/
|   |   |   `-- ...
|   |   |
|   |   |-- workspace/                    # 2 Frappe desk workspace layouts
|   |   |   |-- connectia'm_administration/
|   |   |   `-- coordination/
|   |   |
|   |   |-- page/
|   |   |   `-- calendar_view/            # Custom calendar page
|   |   |
|   |   |-- dashboard_chart/             # Dashboard visualizations
|   |   |-- number_card/                  # KPI number cards
|   |   `-- scripts/                      # One-off data creation scripts
|   |
|   |-- fixtures/                         # 13 reference data JSON files
|   |
|   |-- public/
|   |   |-- js/
|   |   |   |-- workspace_switcher.js     # Admin workspace switching UI
|   |   |   |-- connectiam_boot.js        # Boot initialization
|   |   |   `-- calendar_button.js        # Calendar shortcut button
|   |   `-- css/                          # Matching stylesheets
|   |
|   |-- templates/pages/                  # Jinja page templates
|   |-- www/phone_login/                  # Phone login web page with app deep-linking
|   |-- translations/                     # i18n files
|   `-- patches.txt                       # Migration patches (currently empty)
|
|-- docs/                                 # This documentation
|-- pyproject.toml                        # Python dependencies (sinch~=1.0.0)
|-- license.txt                           # MIT license
`-- README.md
```

## Key Patterns

### Permission filtering
Almost every doctype list query goes through `permissions.py`, which appends `workspace = '<current>'` and role-specific filters (e.g., referent community scoping).

### Doc event lifecycle
Creating a Beneficiary/Volunteer/etc. triggers a chain in `integration_hooks.py` that creates a Frappe User, Raven User, workspace memberships, and a bot DM channel -- all automatically.

### Scheduled jobs
The app relies heavily on background jobs. The 10-minute cron cycle handles survey delivery, absence detection, bot status, and channel archival. See [API Reference](./api-reference.md) for the full list.

### Fixtures
Reference data (age ranges, genders, etc.) lives in `fixtures/` as JSON and is auto-imported on every `bench migrate`.
