# OpenHive Web Channel And Local Chat

This document defines the first-party web channel for OpenHive and the Local
Chat product surface that exposes it.

The goal is to make the provider-neutral channel model usable without any
external IM setup, so a public-preview user can evaluate the core Keeper and
Scout loop with only the dashboard.

## Related Docs

- `docs/CHANNELS.md`
- `docs/ROADMAP.md`
- `docs/VERSIONING.md`
- `docs/ISSUE-DRAFTS.md`
- `docs/IMPLEMENTATION-BACKLOG.md`

## Product Role

Use the following naming consistently:

- architecture name: `Web Channel`
- provider id: `web_local`
- product/UI name: `Local Chat`

Do not use `Sandbox` in the canonical product name for this feature. The repo
already uses `sandbox` for governed workspace execution, and reusing that term
for chat would be confusing.

## Why This Exists

OpenHive currently has:

- a baseline Feishu integration for real external messaging
- dashboard-native Keeper web sessions for limited follow-up chat
- a provider-neutral channel model that still needs a first fully generalized
  local implementation

That is not enough for public onboarding. A public user should be able to:

- create a project
- talk to Keeper
- create a Scout-facing collaboration room
- send a few group messages
- inspect runs, traces, and transcripts

without provisioning Feishu, Telegram, or any other external IM.

## Public Preview Positioning

For public preview:

- present `Local Chat` as the recommended first-run evaluation path
- describe Feishu as an optional baseline integration for real external traffic
- avoid implying that Feishu is the product definition or a prerequisite for
  trying Keeper and Scout together

## Provider Definition

`web_local` is a first-party provider, not a dashboard-only shortcut.

It should:

- use the same normalized channel concepts as external providers
- support direct and group conversation kinds
- persist transcripts through the same session model used elsewhere
- surface runs and traces through existing inspection views
- act as the zero-dependency public-preview path

It does not replace the need for a second external provider proof of concept.
That remains a separate roadmap requirement.

## Supported Interaction Modes

### `web_direct`

Use `web_direct` for Keeper chat initiated from the dashboard.

Properties:

- provider: `web_local`
- conversation kind: `direct`
- trust model: `person_bound`
- counterparty: current authenticated dashboard user

This path supersedes the current generic `web` source value. Existing
conversation-session rows that use `source = "web"` should migrate to
`source = "web_direct"`.

### `web_group`

Use `web_group` for Scout collaboration rooms inside Local Chat.

Properties:

- provider: `web_local`
- conversation kind: `group`
- trust model: `group_bound`
- counterparty: a synthetic local room plus an explicit sender identity

`web_group` is the first zero-dependency way to exercise Scout behavior without
Feishu.

## Routing And Transcript Rules

Use the following routing contract:

- `web_direct` routes to the project Keeper
- `web_group` routes to the Scout bound to the local room's `groups` row
- Scout replies, follow-up tool messages, and audit-linked transcript entries
  stay in the same local-room transcript flow
- runs and traces continue to link through the existing session, run, and trace
  inspection pages

Use the following session-source compatibility rule:

- treat existing `source = "web"` rows as legacy direct-chat sessions
- use `web_direct` for new normalized Keeper direct-chat source values
- use `web_group` for new normalized Scout room source values
- keep compatibility wrappers until direct-chat creation and transcript lookup
  have migrated fully

## Data Model And Reuse Rules

Do not add a new dedicated room table in the first implementation slice.

Instead:

- reuse `groups` to represent Local Chat rooms
- set `Group.im_platform = "web_local"`
- use a synthetic `chat_id` such as `webgrp:{uuid}`
- leave `channel_id = NULL`
- keep `agents` and scoped routing aligned with the existing Scout model

This keeps Local Chat grounded in the same operational concepts as external
providers.

## API Surface

The first slice should expose explicit Local Chat endpoints instead of hiding
all behavior behind the generic session pages.

Recommended endpoints:

- `GET /api/projects/{project_id}/local-chat`
- `POST /api/projects/{project_id}/local-chat/direct/messages`
- `POST /api/projects/{project_id}/local-chat/rooms`
- `GET /api/projects/{project_id}/local-chat/rooms/{room_id}`
- `POST /api/projects/{project_id}/local-chat/rooms/{room_id}/messages`

Recommended shared types:

- `LocalChatOverview`
- `LocalChatRoomSummary`
- `LocalChatRoomDetail`
- `CreateLocalChatRoomRequest`
- `PostLocalChatRoomMessageRequest`

Keep the existing Keeper session endpoints for compatibility during migration,
but treat them as legacy wrappers around the new `web_direct` behavior.

## Sender Identity Rules

The first slice does not need a dedicated participant directory.

For room messages, accept explicit sender identity in the request:

- `sender_id`
- `sender_name`
- `content_text`

The frontend can ship with:

- a few preset actors such as `Alice`, `Bob`, and `Operator`
- a custom display-name input

This is enough to simulate realistic Scout interactions without introducing a
new account or membership model.

## UI Rules

`Local Chat` should be a project-level product surface, not just an archive
utility.

The UI should expose:

- a `Keeper DM` pane for direct chat
- a `Scout Rooms` pane for group-style collaboration
- transcript views that link to runs and traces
- room creation and sender selection controls

The existing sessions pages remain useful for historical inspection, but they
should not be the only way a public user discovers chat.

## Acceptance Criteria

The first production slice is complete when a new dashboard user can:

1. create a project
2. open Local Chat
3. send a message to Keeper
4. create one Scout room
5. send at least two room messages from explicit local actors
6. receive Scout replies
7. inspect the resulting run and trace data

without external IM credentials.

## Explicit Non-Goals

The first slice does not need:

- rich-card parity with Feishu
- thread support
- real-time typing or presence
- a dedicated participant-management subsystem
- to count as the second external provider proof of concept
