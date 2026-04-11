# OpenHive Platform Identity Model

This document defines the minimal identity model needed to support account
binding, duplicate prevention, and the next onboarding step after the
activation-first rollout completed in PRs #137 and #141.

Alignment note (2026-04-09):

- the current identity examples are Feishu-specific because that is the current
  implementation baseline
- the model is intended to generalize to future external providers under the
  provider-neutral channel direction in `docs/ROADMAP.md`

Related docs:

- `docs/onboarding-flow.md`
- `docs/ROADMAP.md`
- `docs/CHANNELS.md`
- `docs/DOC-ALIGNMENT.md`

It exists to guide issue `#148` and the implementation work that follows.

---

## Why This Exists

OpenHive now supports:

- invite-code admission through `GatewayBot`
- pending activation users
- admin-created pending users
- activation link reissue

Those pieces are enough for a clean "new user creates a new account" path.

They are not yet enough for the next product requirement:

- a person already has a Dashboard account
- the same person later receives a new invite or admission path
- the system should bind that admission to the existing account instead of
  encouraging a duplicate account

To support that safely, OpenHive needs explicit identity rules.

---

## Identity Objects

OpenHive should treat the following concepts as distinct.

### 1. Platform account

The platform account is the primary identity inside OpenHive.

Today this is the `platform_authorized_users` row.

It owns:

- username
- password hash
- role
- status
- display name
- activation state

This is the identity used for Dashboard login and admin authorization.

### 2. External identity

The first external identity currently in scope is Feishu.

Today that is represented by `feishu_user_id` on the platform user row.

Conceptually, Feishu identity is not the primary account. It is a bound
external identity that may grant:

- GatewayBot admission continuity
- project or platform message routing
- PM recognition inside Feishu flows

### 3. Admission state

Admission is not the same as a completed account identity.

Admission means:

- the platform has decided this person may enter
- a temporary activation or binding flow may now begin

Examples:

- invite-code redemption through `GatewayBot`
- admin-created pending activation account

### 4. Project-scoped PM binding

Project-scoped Keeper pairing is not a platform identity.

It is a project-level operational relationship used after the account exists.

This distinction must remain explicit in product copy and backend rules.

---

## Source of Truth Rules

### Rule 1: platform account is the canonical user identity

The OpenHive platform account is the source of truth for:

- authentication
- role and permissions
- activation status
- admin lifecycle operations

External identities attach to a platform account. They do not replace it.

### Rule 2: one Feishu identity may bind to at most one platform account

`feishu_user_id` must stay globally unique across platform accounts.

This avoids:

- ambiguous GatewayBot routing
- duplicate admissions for the same person
- accidental split-brain identity between Dashboard and Feishu

### Rule 3: admission may exist before final identity completion

A user may be admitted but still incomplete.

That incomplete state should be represented by a pending platform account or
equivalent binding context, not by silently treating the person as fully set
up.

### Rule 4: activation and binding are sibling completion paths

After admission, the system should support two completion outcomes:

- create a new platform account
- bind the admission to an existing platform account

These are different outcomes of the same admission context.

### Rule 5: project pairing never upgrades or replaces platform identity

Keeper pairing must not be used to infer that a user has completed platform
onboarding.

Project pairing is downstream of platform identity, not a substitute for it.

---

## Supported User States

The minimal user/account states should be understood as:

- `pending_activation`
  - admitted, but not yet fully attached to a usable account outcome
- `active`
  - fully usable platform account
- `disabled`
  - account exists but is blocked from normal use

For the next step, OpenHive should also think in terms of admission outcomes:

- `create_new_account`
- `bind_existing_account`

These do not need to become permanent database enums yet, but the product flow
should treat them as first-class outcomes.

---

## Conflict Cases the Product Must Handle

### Case 1: invite redeemed by a Feishu user already bound to an account

Expected behavior:

- do not create a duplicate account
- treat the person as already known
- return navigation guidance or refreshed activation only if they are still
  pending

### Case 2: admitted user tries to activate into a username that already exists

Expected behavior:

- reject the activation
- tell the user the username is unavailable
- offer existing-account binding if appropriate in the future flow

### Case 3: admin tries to bind a Feishu ID already attached elsewhere

Expected behavior:

- reject with a clear conflict
- do not silently override the prior binding

### Case 4: person already has a Dashboard account and receives a new admission

Expected behavior:

- they should not have to create another account
- they should be able to log in and bind the new admission to the existing
  account

### Case 5: activation link expires mid-flow

Expected behavior:

- activation should fail safely
- admin can reissue the link
- the user should not be forced into creating a second account

---

## Minimal Product Model for Existing-Account Binding

The next onboarding increment should work like this:

1. User arrives on `/activate` from an admission link.
2. OpenHive asks:
   - create a new account
   - or bind to an existing account
3. If the user creates a new account:
   - current activation flow continues
4. If the user binds an existing account:
   - user proves control of the existing account
   - OpenHive attaches the admitted Feishu identity or admission context to
     that platform account
   - duplicate pending account outcome is resolved instead of expanded

This is intentionally a bind flow, not a full merge engine.

---

## Recommended Backend Constraints

The implementation following this design should preserve these constraints:

- `feishu_user_id` remains unique
- activation token remains single-use and superseded on reissue
- a pending admission cannot bind to multiple platform accounts
- an existing active account cannot be silently overwritten by a later pending
  admission
- admin override operations must remain explicit and auditable

---

## Recommended UX Rules

### Activation page

The activation page should stop assuming "new account only."

It should make the user choose the right path:

- "I am new to OpenHive"
- "I already have an OpenHive account"

### Admin UI

Admin should continue to expose:

- pending activation status
- activation expiry
- reissue activation
- Feishu binding visibility

It should not ask admins to solve every duplicate-identity problem manually.

### GatewayBot

GatewayBot should remain a navigation layer.

It should say things like:

- finish activation in Dashboard
- if you already have an OpenHive account, use the existing-account path
- contact admin if your binding looks wrong

It should not become the place where users complete complex identity merges.

---

## What This Design Deliberately Does Not Solve Yet

This document does not define:

- full multi-identity account merge
- multiple external providers beyond Feishu
- historical migration of duplicate legacy accounts
- self-service unlink flows

Those can come later if needed.

The immediate goal is smaller:

- no accidental duplicate account creation
- a clear bind-existing-account path
- explicit invariants for current code and the next implementation step

---

## Immediate Follow-up

This design directly enables the next implementation issue:

- `#147` Add existing-account binding path to activation flow

After that, GatewayBot guidance can be updated in:

- `#149` Improve GatewayBot guidance for existing-account and binding cases
