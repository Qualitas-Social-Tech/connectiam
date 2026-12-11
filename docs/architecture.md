# Architecture

## Multi-tenancy

Connectiam supports multiple tenants (organizations) on a single Frappe site via the **Connectiam Workspace** system.

### How it works

- Every data record (Beneficiary, Activity, Survey, etc.) has a `workspace` link field.
- A `Connectiam Workspace` doctype acts as the tenant container.
- `Connectiam Workspace Member` links users to one or more workspaces.
- On login, the user's active workspace is injected into `frappe.boot.connectiam_workspace`.
- **All list queries are automatically filtered** by workspace via custom `permission_query_conditions` defined in `permissions.py` for 22+ doctypes.

### Workspace switching

Admin users can switch between workspaces using a workspace switcher component in the Frappe desk UI (see `public/js/workspace_switcher.js`).

### Custom Fields per workspace

Custom Fields created in one workspace are scoped to that workspace via the `Workspace Custom Field` doctype. A `depends_on` expression is set so that fields only appear when the user is in the correct workspace.

## Roles

Connectiam uses Frappe's built-in role system. The key roles are:

| Role | Scope | Description |
|------|-------|-------------|
| **Beneficiary** | Own data | Can view their own surveys, activities, and profile. |
| **Volunteer** | Assigned beneficiaries | Can view and assist their assigned beneficiaries. |
| **Dynamizer** | Activities | Facilitates and manages activities they are assigned to. |
| **Referent** | Community-scoped | Manages beneficiaries within their assigned communities. Has filtered views -- only sees beneficiaries in their communities. |
| **Coordinator** | Workspace-wide | Full management access within a workspace. Can create activities, assign surveys, manage users. |
| **AI Bot** | System | Auto-created role for the Connectia'm Bot user. Used for sending automated messages via Raven. |
| **System Manager** | Global | Frappe admin role. Full access to all workspaces and configuration. |

### Permission model

Permissions are enforced at two levels:

1. **Workspace filtering** -- `permissions.py` adds `workspace = '<current_workspace>'` to all list queries.
2. **Role-based restrictions** -- Referents additionally get community-based filtering (only see beneficiaries in their communities). Coordinators and System Managers bypass restrictions.

The `has_permission` hooks provide document-level checks for create/read/write/delete operations.

## Data Flow

### User creation
```
Create Beneficiary (or Volunteer, Referent, etc.)
  -> after_insert hook fires
  -> Creates Frappe User with random password
  -> Assigns appropriate role (e.g., "Beneficiary")
  -> Creates Raven User (via Frappe User role)
  -> Creates Connectiam Workspace Member
  -> Creates DM channel between new user and bot
  -> (Optional) Sends welcome email (not for Beneficiaries)
```

### Survey flow
```
Survey Scheduling rule triggers (every 10 min)
  -> Creates Survey_User records for eligible users
  -> schedule_send_questions_to_raven runs (every 10 min)
  -> For each Survey_User without finished_date:
     -> Gets all unanswered questions (times_sent < 1)
     -> Sends each as an interactive Raven poll via DM
     -> Updates times_sent counter
  -> User answers poll in Raven
  -> Poll callback fires handle_survey_question_response
  -> Answer is saved to Survey_User
  -> When all questions answered, finished_date is set
```

### Activity flow
```
Coordinator creates Activity
  -> Raven channel auto-created for the activity
  -> Beneficiaries enrolled via Beneficiary_Activity
  -> Members added to Raven channel
  -> Hourly: activity_reminders sends upcoming activity alerts
  -> After activity ends: activity_channel_archiver archives the channel
```

## Bot

The system has an automated bot user (`connectiambot@example.com`) that:
- Is auto-created on migration via `bot_setup.py`
- Has a DM channel with every user
- Sends survey questions as interactive polls
- Sends activity reminders and absence workflow notifications
- Is kept online with a 10-minute heartbeat (`bot_status.keep_bot_user_online`)
