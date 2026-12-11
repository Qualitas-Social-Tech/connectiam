# SMS Login (Phone-based Authentication)

Connectiam supports passwordless login via SMS for users (primarily beneficiaries) who may not have email accounts.

## Flow

1. **User requests login** with their phone number:
   ```
   POST /api/method/connectiam.api.phone_login.request_login_link
   Body: { "phone_number": "+346XXXXXXXX" }
   ```

2. **Server resolves the user** by searching the `mobile` field across Beneficiary, Volunteer, Coordinator, Dynamizer, and Referent doctypes.

3. **A secure token is generated** (16-byte URL-safe) and stored in Redis cache with a **180-minute expiry**.

4. **An SMS is sent** via the Sinch API with the login link:
   ```
   Inicia sessin en Connectiam: https://<site>/phone_login?token=<token>
   ```

5. **User clicks the link**, which:
   - First attempts to open the mobile app via deep link (`connectiam://login?token=<token>`)
   - Falls back to browser login after 3 seconds

6. **Token verification**:
   ```
   GET /api/method/connectiam.api.phone_login.verify_login_link?token=<token>
   ```
   - Validates token exists and hasn't expired
   - Checks user is enabled
   - Creates a Frappe session via `login_manager.login_as()`
   - Returns bootinfo, roles, and home page

## Rate Limiting

- **3 SMS requests per 5 minutes** per phone number
- Tracked via Redis cache key

## Configuration

Required in `Connectiam Global Settings` or site config:

| Setting | Description |
|---------|-------------|
| `sinch_key_id` | Sinch API key ID |
| `sinch_key_secret` | Sinch API secret |
| `sinch_project_id` | Sinch project identifier |
| `sinch_phone_number` | Sender phone number |

## Phone Number Normalization

The system normalizes phone numbers by adding a hyphen after the country code (e.g., `+346XXXXXXXX` becomes `+34-6XXXXXXXX`) to match the format stored in user records.
