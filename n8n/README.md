# Connectia'm n8n Flows

n8n workflow exports for the Connectia'm AI assistants. The bots live inside [Raven](https://github.com/The-Commit-Company/Raven) (the chat module of the [Frappe](https://frappeframework.com/)-based Connectia'm platform) and answer beneficiaries, volunteers, coordinators, and program staff in their respective workspaces.

## Contents

- [`connectiam_bots.json`](connectiam_bots.json) — the full workflow export. Import it into n8n (`Workflows → Import from File`) to load all 56 nodes.

## How it works

Raven posts every new chat message to a single n8n webhook. The flow then decides whether the bot should answer at all, picks the right agent based on the user's workspace and role (or whether the channel is a moderated activity channel), runs the agent, and posts the reply back to Raven.

```
Raven new message  ─►  check if bot channel  ─►  routing (DM / activity / @mention)
                                                          │
                                                          ├──► Activity dinamization AI  (activity channels)
                                                          │       └── + OpenAI moderation ──► moderation agent on flagged content
                                                          │
                                                          └──► workspace switch ──► role switch ──► one of:
                                                                                                Organization 2 Beneficiary / Volunteer / Coordination AI
                                                                                                Organization 3 Beneficiary / Dynamizer / Referent / Manager AI
                                                                                                                                ──► respond in channel (Raven send_message)
```

### Entry point

- **Webhook**: `POST /raven-new-message` (header-auth). Raven calls this on every new message; the body carries `channel_id`, `owner`, `content`, and the `message` object.

### Gating: is the bot supposed to answer?

1. **`check if bot channel`** — `GET https://connectiam.example.com/api/method/connectiam.api.raven_ai_bot.check_bot_channel_membership` returns whether the bot is a member of the channel and metadata about the channel/owner (workspaces, roles, activity, nickname).
2. The flow then branches on three IFs, any of which lets the message through:
   - **`is bot in channel and is DM`** — direct message with the bot.
   - **`is activity channel`** — a channel attached to a Connectia'm activity (handled by the dedicated Activity AI + moderation pipeline).
   - **`assistent mentioned`** — the bot is `@`-mentioned in a group channel.

### Routing: which agent?

- **Activity channels** go to **Activity dinamization AI**, plus every message is checked against the OpenAI **`/v1/moderations`** endpoint. If `flagged === true`, the **moderation** agent posts a warning instead.
- **DMs / mentions** are routed by two switches:
  - **`workspace`** switch on `owner_connectiam_workspaces` — `Organization 2`, `Organization 3` and `Organization 1` (routed but no agent wired up). Each rule matches a placeholder (`ORGANIZATION_1_WORKSPACE_ID`, `ORGANIZATION_2_WORKSPACE_ID`, `ORGANIZATION_3_WORKSPACE_ID`); replace them with your own Connectiam Workspace IDs after import.
  - **`organization 2 roles` / `organization 3 roles`** switch on `owner_roles` to pick the role-specific agent.

### Agents

The agents' system prompts in this export are short placeholders — write your own instructions for each one before using the flow. All agents format output as restricted HTML (no markdown) and share a per-channel sliding memory window (`Window Buffer Memory*`, `sessionKey = channel_id`, last 10 messages).

| Agent | Workspace | Audience / mission |
|---|---|---|
| **Activity dinamization AI** | shared | Dinamizes and moderates activity channels; nudges participants as the start time approaches. |
| **moderation** | shared | Replies when OpenAI moderation flags a message in an activity channel. |
| **Organization 2 Beneficiary AI** | Organization 2 | Assistant for beneficiaries. |
| **Organization 2 Volunteer AI** | Organization 2 | Assistant for volunteers. |
| **Organization 2 Coordination AI** | Organization 2 | Explains how the Connectia'm apps work to coordinators. |
| **Organization 3 Beneficiary AI** | Organization 3 | Assistant for program participants. |
| **Organization 3 Dynamizer AI** | Organization 3 | Assistant for activity facilitators. |
| **Organization 3 Referent AI** | Organization 3 | Assistant for referents. |
| **Organization 3 Manager AI** | Organization 3 | Assistant for program managers. |

### Tools available to agents

- **`get_activities`** (HTTP request tool) — `GET https://connectiam.example.com/api/method/connectiam.api.activity_api.get_activities`. Returns activities/events as JSON.
- **MCP Client** — SSE endpoint `https://mcp.example.com/sse`, exposing `get_document`, `list_documents`, `get_doctype_schema`, `find_doctypes`.

### Reply

Every agent terminates in a `respond in channel*` HTTP node:
- `POST https://connectiam.example.com/api/method/raven.api.raven_message.send_message` with `channel_id` and `text` (the agent's HTML output).

## Models

- **OpenAI** — `gpt-4o` (and default chat model) for the activity / moderation pipeline.
- **Mistral Cloud** — used by the workspace agents, with separate credentials per workspace (`Mistral organization 2`, `Mistral organization 3`, `Mistral shared`).

## Required n8n credentials

Before activating the imported workflow, create these credentials and rebind the nodes that reference them:

| Credential name | Type | Used for |
|---|---|---|
| `Connectia'm Bot n8n webhook token` | HTTP Header Auth | Auth on the inbound Raven webhook. |
| `Frappe admin token` | HTTP Header Auth | `check if bot channel` lookup. |
| `Connectia'm Bot credential` | HTTP Header Auth | Posting replies via `raven.api.raven_message.send_message`. |
| `Activities tool user` | HTTP Header Auth | `get_activities` tool. |
| `OpenAi account` | OpenAI API | Activity / moderation models + `/v1/moderations`. |
| `Mistral organization 2` | Mistral Cloud API | Organization 2 agents. |
| `Mistral organization 3` | Mistral Cloud API | Organization 3 agents. |
| `Mistral shared` | Mistral Cloud API | Shared model used by some agents. |

The MCP Client node uses header auth against your MCP server — set this up in the node after import.

## Importing / updating

1. In n8n: **Workflows → Import from File** → select [`connectiam_bots.json`](connectiam_bots.json).
2. Open each credential-bearing node and select its credential.
3. Replace the placeholder hosts (`https://connectiam.example.com`, `https://mcp.example.com/sse`) with your own Connectiam site and MCP server.
4. Point the webhook (`/raven-new-message`) at the Raven webhook configuration on the Frappe side.
5. Activate the workflow.

To update this repo after editing in n8n, export the workflow (`⋯ → Download`) and replace the JSON file. Diffs on the export are noisy (node IDs, positions) — review meaningful changes (system messages, URLs, switch rules) rather than the whole file.
