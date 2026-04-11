# OpenHive Onboarding Flow

This document records the recommended onboarding and identity flow for
OpenHive based on the current `main` branch implementation and the product
gaps observed in the existing user journey.

Alignment note (2026-04-09):

- this document describes the current baseline Feishu onboarding path
- it should not be read as a claim that OpenHive will remain single-provider
- the long-term provider-neutral direction is defined in `docs/ROADMAP.md`

Related docs:

- `docs/platform-identity-model.md`
- `docs/ROADMAP.md`
- `docs/CHANNELS.md`
- `docs/DOC-ALIGNMENT.md`

It is intended to answer four questions:

1. What is broken or confusing in the current flow?
2. What role should GatewayBot, Dashboard, Keeper, Scout, and Queen play?
3. What should the target onboarding journey look like?
4. What is the smallest practical rollout plan to get there?

---

## Summary

OpenHive should adopt a clear dual-entry model:

- `Dashboard` is the primary entry point for account activation, project
  creation, project configuration, and platform operations.
- `GatewayBot` is a platform reception desk for admission, lightweight
  guidance, account binding, and navigation.
- `Keeper` is the project-scoped working entry point for PMs.
- `Scout` is the group-scoped working entry point for group collaboration.
- `Queen` remains an internal platform-monitoring role and should not be
  presented as a user-facing bot.

In short:

- enter the platform through `GatewayBot` or Admin invitation
- finish account activation in the `Dashboard`
- do project setup in the `Dashboard`
- do project work with `Keeper`
- do group work with `Scout`

---

## Current Situation

The current `main` branch supports both:

- a baseline Feishu path via `GatewayBot`
- a web-first path via username/password `Dashboard` login

Technically, both paths work. Product-wise, they do not yet form a clean
single journey.

### What exists today

- `GatewayBot` can:
  - redeem invite codes
  - answer help requests
  - list projects
  - run a multi-turn "create project" flow
- `Dashboard` can:
  - authenticate with username/password
  - create projects
  - manage Feishu channels and Scouts
  - generate Keeper pairing codes
  - inspect sessions, runs, prompt tests, usage, and audit history
- project-specific Keeper bots can:
  - pair with a PM Feishu account using a one-time pairing code
  - handle ongoing project conversations
- `Queen` runs as an internal scheduled monitoring agent

### What is confusing today

The confusion comes from four overlapping concepts:

- platform admission
- platform login account
- project-scoped PM binding
- Feishu bot entry points

From a user's perspective, the following points are unclear:

- Who is the platform bot? GatewayBot or Queen?
- If invite-code redemption succeeds in Feishu, do I now have a web account?
- If I have a PM account in the Dashboard, how does that relate to my Feishu ID?
- What is the difference between an invite code and a Keeper pairing code?
- Should I create my project in Feishu or in the Dashboard?

---

## Core Product Problems

### 1. Entry-point ambiguity

The product currently mixes two possible "main flows":

- the current Feishu onboarding path via `GatewayBot`
- Dashboard-first onboarding via Admin-created accounts

Both are present, but neither is clearly defined as the recommended path.

### 2. Invite-code redemption is not a complete onboarding flow

Today, redeeming an invite code can create a PM user record, but it does not
give the user a clean, intentional account-activation experience.

This creates a product gap:

- the user is "allowed in"
- but they have not explicitly activated their dashboard identity
- and they cannot naturally understand how to set or manage login credentials

### 3. GatewayBot does too much for a reception bot, but not enough for a full entry point

GatewayBot currently supports project creation and other platform actions, but
it does not own the rest of the account lifecycle:

- activation
- password setup
- account recovery
- account binding clarity
- transition into the Dashboard

As a result, it feels like a partial entry point rather than a complete one.

### 4. Identity semantics are muddy

The current system effectively mixes:

- platform user identity
- Feishu external identity
- project-scoped PM binding identity

Those are valid technical concepts, but they should not be exposed to users as
an accidental byproduct of the data model.

---

## Recommended Role Definitions

To simplify both product language and implementation direction, use the
following role definitions consistently.

### GatewayBot

GatewayBot is the platform reception bot.

It should be responsible for:

- invite-code redemption
- admission status checks
- lightweight help
- navigation to the correct dashboard page
- guiding users toward the correct project Keeper
- platform-level notifications when appropriate

It should not be the primary surface for complex project setup.

### Dashboard

The Dashboard is the primary control plane.

It should be responsible for:

- account activation
- username/password setup
- project creation
- project configuration
- channel and Scout management
- prompt review
- sessions, runs, usage, audit, and admin management

### Keeper

Keeper is the project-level PM agent.

It should be the primary conversational entry point for:

- project-level requests
- project operations
- PM collaboration inside a single project

### Scout

Scout is the group-level assistant.

It should be the primary conversational entry point for:

- group chat interaction
- question answering in registered groups
- collecting feedback from operational conversations

### Queen

Queen is an internal platform-monitoring agent.

It should:

- continue to monitor platform health
- remain an internal runtime concept
- not be presented as a user-facing bot in onboarding material

---

## Recommended Product Principle

OpenHive should use a dual-entry model:

- `GatewayBot` for admission, identity binding, and lightweight navigation
- `Dashboard` for account activation, project setup, and platform operations

Project work then shifts to project-scoped `Keeper` and group-scoped `Scout`.

This principle preserves the value of Feishu as a natural entry channel
without forcing a half-finished Feishu-only primary flow.

---

## Target User Journey

The target onboarding journey should look like this.

### Phase A: Platform admission

Users can enter the system through one of two paths:

#### Path 1: Admin-created account

1. Admin creates a PM account in the Dashboard.
2. Admin optionally binds the PM's Feishu identity.
3. User receives login or activation instructions.
4. User enters the Dashboard as the primary onboarding path.

#### Path 2: Invite-code redemption via GatewayBot

1. User privately messages GatewayBot in Feishu.
2. User sends `invite code XXXX`.
3. GatewayBot validates the code.
4. GatewayBot replies with an account-activation link and next-step guidance.

Important: invite-code redemption should mean "you now have access eligibility",
not "your account setup is fully complete."

### Phase B: Account activation

After admission, the user completes activation in the Dashboard.

Activation should include:

- confirming the linked Feishu account
- choosing a username
- setting a password
- optionally setting a display name

After activation, the user becomes a normal active platform PM user.

### Phase C: Project creation

Project creation should happen primarily in the Dashboard.

Recommended flow:

1. Open `Projects`
2. Create a new project
3. Choose a template
4. Enter project name and business keywords
5. Open the project detail page
6. Configure channels and Scouts as needed

Bot-based project creation may remain available as a legacy or secondary path,
but it should not be the recommended main journey.

### Phase D: Project Keeper pairing

After the project exists:

1. PM opens the project detail page
2. PM generates a Keeper pairing code
3. PM sends `pair YOUR_CODE` to the project-specific Keeper bot in Feishu
4. The project binding becomes active

From this point on, the PM can use Keeper normally for project work.

### Phase E: Daily usage

After onboarding:

- use `Dashboard` for management and observability
- use `Keeper` for project-level conversation
- use `Scout` in registered groups

---

## What GatewayBot Should Keep

GatewayBot should remain in the product, but with a narrower and clearer role.

Recommended retained capabilities:

- invite-code redemption
- help
- account status checks
- project list / lightweight status
- "open dashboard" links
- "how do I pair my Keeper?" guidance
- platform-level notification entry point

These capabilities fit a reception bot well.

---

## What GatewayBot Should Stop Owning as the Main Flow

GatewayBot should no longer be presented as the main route for:

- full project setup
- core account setup
- complex configuration tasks

These interactions are better suited to the Dashboard because they involve:

- multiple fields
- stateful edits
- visibility into configuration
- follow-up observability and governance

GatewayBot may keep some of these powers internally or for fallback purposes,
but they should not define the recommended onboarding story.

---

## Identity Model Recommendation

### Product-level rule

Feishu identity should not be treated as the final web-login identity.

Instead:

- Feishu is an external identity source
- the Dashboard account is the platform identity
- Keeper pairing is a project-scoped binding

### Preferred conceptual model

Long-term, the clean model is:

- `PlatformUser`
  - internal platform identity
  - username
  - password
  - role
  - status
- `ExternalIdentity`
  - provider = `feishu`
  - external user id
  - linked platform user
- `ProjectPmBinding`
  - which Feishu account is paired to which project's Keeper

### Preview-compatible simplification

Without a full identity rewrite, OpenHive can still improve the current flow by
adding activation state to the existing authorized-user model.

Recommended additions:

- `status`: `pending_activation` | `active` | `disabled`
- `activation_token`
- `activation_expires_at`
- `display_name`
- optional `must_reset_password`

Then:

- invite-code redemption creates a `pending_activation` user
- the user finishes setup in the Dashboard
- login is allowed only after activation

---

## Invite Code vs Keeper Pairing Code

These two concepts should be clearly separated in docs and UI.

### Invite code

- scope: platform-level
- purpose: grant admission to OpenHive
- entry point: GatewayBot
- outcome: eligible to activate a dashboard account

### Keeper pairing code

- scope: project-level
- purpose: bind a specific Feishu account to a project's Keeper bot
- entry point: project detail page + project Keeper bot
- outcome: the PM can privately message the project Keeper

Recommended UI wording should reinforce this difference everywhere.

---

## Recommended UX Changes

### 1. Change GatewayBot success messaging

After successful invite redemption, GatewayBot should not primarily push
`create project`.

Instead, it should say:

- your access has been approved
- here is your activation link
- complete account setup in the Dashboard
- after login, create your first project there

### 2. Add a first-time activation page

Add a dedicated account-activation page in the Dashboard.

It should:

- verify the activation token
- display the linked Feishu identity
- let the user choose username and password
- finalize account activation

### 3. Clarify terminology in Dashboard UI

Add short explanatory text to:

- Admin / Invite Codes
- Project detail / Keeper Pairing
- Project settings / Channels

Suggested messages:

- invite codes are for platform admission
- pairing codes are for project Keeper binding
- project channels are project bots, separate from the platform GatewayBot

### 4. Rewrite help content

GatewayBot help should explicitly distinguish:

- platform onboarding via GatewayBot
- dashboard management via Dashboard
- project work via Keeper
- group work via Scout

---

## First Rollout Plan

The first rollout should improve continuity without a large identity-system rewrite.

### First-rollout goals

- remove the largest product confusion
- preserve existing capabilities where possible
- establish Dashboard as the recommended primary onboarding path

### First-rollout scope

#### Backend

- add activation state to authorized users
- add activation token fields
- update invite-code redemption to create `pending_activation` users
- add activation API
- reject normal login for unactivated users
- update GatewayBot replies to include activation links

#### Frontend

- add activation page
- add invite-code explanatory copy in Admin
- add explanatory copy for Keeper pairing and project channels
- update login page with activation guidance

#### Product behavior

- keep GatewayBot available
- stop presenting bot-based project creation as the recommended path
- route users from Feishu admission into Dashboard activation

### First-rollout user journey

1. User gets invite code
2. User sends invite code to GatewayBot
3. GatewayBot returns activation link
4. User opens Dashboard activation page
5. User sets username and password
6. User logs in
7. User creates project in Dashboard
8. User generates Keeper pairing code
9. User pairs with project Keeper bot
10. User starts normal project work

This journey is much more coherent than the current mixed model.

---

## Full Rollout Plan

Once the first rollout is stable, OpenHive can expand to a cleaner long-term identity and
onboarding system.

### Full-version goals

- unify Admin-created users and GatewayBot-admitted users
- support account linking and account merge flows cleanly
- keep Feishu as a natural admission channel without making it the only real
  source of truth

### Full-version additions

- explicit external-identity model
- account merge or bind-to-existing-account flow
- activation links for both Admin-created users and GatewayBot-admitted users
- richer GatewayBot navigation commands:
  - open dashboard
  - my projects
  - how to pair keeper
  - open pending approvals

### Full-version rule

Even in the full version, the Dashboard should remain the primary surface for
complex setup and governance.

GatewayBot should become better at admission and navigation, not become the
main control plane.

---

## Recommended Priorities

### P0

- decide and document that Dashboard is the main onboarding path
- change GatewayBot invite-success messaging
- add explanatory copy for invite codes vs pairing codes

### P1

- add account activation flow
- add pending-activation user status
- connect invite-code redemption to activation links

### P2

- support account merge / bind existing user flows
- improve GatewayBot navigation links and status commands

### P3

- re-evaluate whether bot-based project creation should remain a supported
  secondary workflow

---

## Final Recommendation

Do not remove GatewayBot.

Instead:

- narrow its responsibility
- make it a reception and navigation layer
- move full onboarding completion into the Dashboard
- reserve project-specific work for Keeper and Scout

The simplest guiding sentence is:

`GatewayBot gets you in; Dashboard gets you set up; Keeper gets the work done.`
