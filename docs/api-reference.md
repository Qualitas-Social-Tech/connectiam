# API Reference

All API endpoints are exposed via `@frappe.whitelist()` and called as:
```
POST/GET https://<site>/api/method/connectiam.api.<module>.<function>
```

Authentication is via Frappe session cookies or API token (`Authorization: token <api_key>:<api_secret>`).

## API Modules

### Activity Management
| Module | Lines | Description |
|--------|-------|-------------|
| `activity_api.py` | ~989 | Activity CRUD, scheduling, recurrence (daily/weekly/monthly), calendar event creation, participant management. |
| `calendar_api.py` | ~802 | Calendar view queries, event scheduling, time-based filtering. |
| `beneficiary_activity_api.py` | ~299 | Manage beneficiary enrollment in activities, attendance tracking, recommendations. |
| `activity_blueprints.py` | ~253 | Activity template CRUD and instantiation. |
| `activity_reminders.py` | ~205 | Scheduled reminders for upcoming activities sent via Raven. |
| `activity_channel_archiver.py` | ~178 | Archives Raven channels for completed activities. |

### Surveys
| Module | Lines | Description |
|--------|-------|-------------|
| `survey_api.py` | ~647 | Survey assignment, question delivery to Raven as interactive polls, answer handling via poll callbacks. |
| `survey_scheduling_scheduler.py` | ~448 | Processes Survey Scheduling rules to auto-create Survey_User records. |
| `survey_alarms.py` | ~242 | Evaluates alarm conditions on surveys (deadlines, low response rates). |
| `overdue_survey_alerts.py` | ~188 | Daily digest alerts to referents about overdue surveys. |
| `qualitative_interview.py` | ~110 | Generic read/save API for the interview questionnaire defined on the DocType. |

### User & Role Management
| Module | Lines | Description |
|--------|-------|-------------|
| `beneficiary_api.py` | - | Beneficiary CRUD and queries. |
| `volunteer_api.py` | - | Volunteer operations. |
| `community_agent_api.py` | - | Community agent management. |
| `role_api.py` | - | Role and permission management. |
| `workspace_api.py` | - | Workspace operations and user-workspace queries. |
| `interests.py` | - | Hobby, expertise, and skill management. |

### Authentication
| Module | Lines | Description |
|--------|-------|-------------|
| `phone_login.py` | ~250 | SMS-based login via Sinch. See [SMS Login](./sms-login.md). |

### Bot & AI
| Module | Lines | Description |
|--------|-------|-------------|
| `raven_ai_bot.py` | ~242 | Bot channel membership checks, AI bot interaction logic. |
| `bot_status.py` | - | Keeps bot user online with 10-minute refresh cycle. |

### Workflow & Automation
| Module | Lines | Description |
|--------|-------|-------------|
| `beneficiary_absence_workflow.py` | ~317 | Tracks absence patterns, sends escalating notifications via Raven polls. |

### Maintenance
| Module | Lines | Description |
|--------|-------|-------------|
| `cleanup_jobs.py` | - | General maintenance and cleanup jobs. |
| `settings_api.py` | - | Application settings management. |
| `boot_api.py` | - | Client bootstrap information. |

## Scheduled Jobs

### Every 10 Minutes (`*/10 * * * *`)
| Job | Purpose |
|-----|---------|
| `bot_status.keep_bot_user_online` | Refreshes bot user's online status in Raven |
| `survey_scheduling_scheduler.scheduled_process_survey_scheduling` | Processes survey scheduling rules |
| `survey_api.schedule_send_questions_to_raven` | Sends unsent survey questions as Raven polls |
| `beneficiary_absence_workflow.scheduled_absence_workflow_tick` | Checks absence patterns and sends notifications |
| `survey_alarms.schedule_evaluate_survey_alarms` | Evaluates survey alarm conditions |
| `activity_channel_archiver.process_activity_channels_archival` | Archives old activity channels |

### Hourly
| Job | Purpose |
|-----|---------|
| `survey_api.scheduled_assign_surveys` | Assigns surveys to eligible users |
| `activity_reminders.send_activity_reminders` | Sends reminders for upcoming activities |

### Daily
| Job | Purpose |
|-----|---------|
| `overdue_survey_alerts.process_overdue_surveys_for_referents` | Sends digest of overdue surveys to referents |

## Document Event Hooks

Key lifecycle hooks that trigger automatically:

- **Beneficiary/Volunteer/Dynamizer/Referent/Coordinator `after_insert`:** Creates Frappe User, Raven User, and DM channel with bot.
- **Same doctypes `on_trash`:** Cleans up Frappe User, workspace memberships, and Raven user.
- **Raven User `on_update`:** Syncs profile image back to Connectiam user doctypes.
- **User `after_insert`:** Creates Connectiam Workspace Member.
- **Custom Field `after_insert`/`on_trash`:** Links/unlinks custom fields to workspaces.
