# Doctypes

Connectiam has 65 custom doctypes organized by domain.

## Core User Roles

These represent the different types of people in the system. Each one (except User) triggers automatic Frappe User + Raven User creation on insert.

| Doctype | Description |
|---------|-------------|
| **Beneficiary** | Individuals receiving social services. Includes demographics, contact info, health conditions, activities. |
| **Volunteer** | Volunteers assisting beneficiaries. Tracks hobbies, expertise, skills, and assigned beneficiaries. |
| **Coordinator** | Coordination staff managing program execution. |
| **Dynamizer** | Support staff who facilitate and energize activities. |
| **Referent** | Community referents who manage beneficiaries within their assigned communities. |
| **Community Agent** | Community-level agents facilitating services; linked to activities. |
| **Community Agent Commitment** | Tracks commitment entries for community agents. |
| **Community Agent Type** | Classification types for community agents. |

## Activity Management

| Doctype | Description |
|---------|-------------|
| **Activity** | Core doctype for activities with scheduling, capacity limits, location, and participant tracking. Supports recurrence (daily/weekly/monthly). |
| **Activity Blueprint** | Templates for creating standardized activities. |
| **Activity Blueprint Type** | Categories for activity blueprints. |
| **Beneficiary_Activity** | Junction table linking beneficiaries to activities. Tracks enrollment, attendance, recommendations. |

## Surveys & Assessments

| Doctype | Description |
|---------|-------------|
| **Survey** | Questionnaire template supporting up to 20 questions. |
| **Survey Question** | Individual question with up to 4 answer options. |
| **Survey_User** | Assignment of a survey to a specific user. Tracks per-question answers, send counts, and timestamps. |
| **Survey Scheduling** | Rules for automated survey assignment (e.g., assign survey X to all beneficiaries in activity Y). |
| **Qualitative Interview** | Intake interview per beneficiary. Ships with placeholder questions; define your own questionnaire fields. |

## Community & Organization

| Doctype | Description |
|---------|-------------|
| **Community** | Geographic or organizational community groupings. |
| **Collective** | Collections or groups of resources/services. |
| **Contribution Type** | Types of contributions users can make. |
| **Service** | Services offered by the organization. |
| **Resource** | Available resources for activities. |

## Program & Workflow

| Doctype | Description |
|---------|-------------|
| **Program Phase** | Phases/stages within a program. |
| **Program Deregistration** | Records when beneficiaries leave programs, with motives. |
| **Beneficiary Absence Workflow** | Automated workflow for detecting and handling beneficiary absence patterns. |

## Workspace & Multi-tenancy

| Doctype | Description |
|---------|-------------|
| **Connectiam Workspace** | Top-level tenant container. All data is scoped to a workspace. |
| **Connectiam Workspace Member** | Links users to workspaces. |
| **Connectiam Global Settings** | App-wide singleton config (bot_user, Sinch credentials, etc.). |
| **Workspace Custom Field** | Maps Frappe Custom Fields to specific workspaces for conditional visibility. |
| **Workspace Role** | Role definitions scoped to a workspace. |

## Communication

| Doctype | Description |
|---------|-------------|
| **General Communication** | Communication records between parties. |
| **Calendar Event** | Events on user calendars. |

## Reference / Lookup Doctypes (Fixtures)

These are auto-populated via fixtures on app install/migrate:

Age Range, Municipality, User Gender, Level of Education, ID Document Type, Relative Type, Marital Status, Deregistration Motive, Social Network Platform, Support Type, Chronic Illness, Community Access Challenge, Activity Blueprint Type, Hobby, Expertise, Skill.

## Child Tables

Child Beneficiary Contact, Child Skill, Child Hobby, Child Expertise, Child Service, Child Resource, Child Social Network Platform, Child Support Type, Child Deregistration Motive, Child Chronic Illness, Child Community Access Challenge, Entity - Volunteer Commitment.
