# Dependencies

## Frappe Apps

### Raven (required, not included)
- **What:** Real-time messaging platform used as the primary communication channel between beneficiaries, volunteers, coordinators, and the system bot.
- **License:** [Raven](https://github.com/The-Commit-Company/Raven) is a separate third-party project licensed under AGPL-3.0. It is not included in this repository and is not covered by this repository's MIT license.
- **Modified version required:** Connectiam was built against a modified version of Raven (Catalan translations, polls with server-side callbacks, custom notification behavior). That modified version is not published here. With upstream Raven, the features that rely on poll callbacks (survey delivery, activity recommendations, absence follow-up) will not work until equivalent changes are made.
- **Integration points:**
  - Survey questions are delivered as interactive Raven polls via DM
  - Activity channels are auto-created in Raven for each activity
  - User creation in Connectiam auto-creates a Raven user and a DM channel with the bot
  - Profile images are synced bidirectionally between Connectiam doctypes and Raven users

### Insights (optional, not included)
- [Frappe Insights](https://github.com/frappe/insights) can be installed alongside Connectiam for reporting. It is a separate third-party project licensed under AGPL-3.0, is not included in this repository, and is not covered by this repository's MIT license. Connectiam works without it.

### Frappe Framework
- Version 15+ (MIT license, installed by bench)
- Provides the ORM, permission system, background jobs (RQ), real-time (Socket.IO), and web framework.

## Python Packages

| Package | Version | Purpose |
|---------|---------|---------|
| `sinch` | ~1.0.0 | SMS delivery for phone-based login (see [SMS Login](./sms-login.md)) |

## External Services

### Sinch (SMS)
Used for sending SMS login links to users. Requires the following configuration in `Connectiam Global Settings` or site config:
- `sinch_key_id` - API key ID
- `sinch_key_secret` - API secret
- `sinch_project_id` - Project identifier
- `sinch_phone_number` - Sender phone number

### Frappe Infrastructure
- **MariaDB** - Primary database
- **Redis** - Caching, real-time pub/sub, and background job queue
- **Nginx** - Reverse proxy (in production)
- **Supervisor / systemd** - Process management for Frappe workers and web server
