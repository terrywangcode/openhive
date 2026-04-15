# OpenHive Channels And Provider Model

This document defines the provider-neutral channel model for OpenHive.

OpenHive currently uses Feishu as the baseline messaging implementation, but
the platform should evolve toward a shared channel abstraction that supports
multiple providers through adapters rather than by embedding provider-specific
logic in the core runtime.

## Related Docs

- `docs/ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/DOC-ALIGNMENT.md`
- `docs/IMPLEMENTATION-BACKLOG.md`
- `docs/ISSUE-DRAFTS.md`
- `docs/onboarding-flow.md`
- `docs/platform-identity-model.md`
- `docs/EXTENSIONS.md`
- `docs/WEB-CHANNEL.md`

## Goals

The channel model should support:

- direct conversations
- group or channel conversations
- threaded conversations where the provider supports them
- provider-specific rich interaction where available
- current Feishu flows without regressions
- future provider support such as DingTalk, Telegram, and Discord

At the same time, it should avoid:

- leaking provider-specific IDs and payload shapes into the core runtime
- making Keeper and Scout impossible to generalize beyond Feishu
- forcing every future provider into Feishu's exact object model

## Core Design Principle

OpenHive should separate:

- runtime logic
- trust and routing policy
- provider transport details

The runtime should reason about generic message and binding objects.
Provider adapters should handle provider-specific payload parsing and delivery.

## Channel Concepts

### Channel Provider

A channel provider is the integration adapter for one external messaging or
interaction system.

Examples:

- Feishu
- Web / Local Chat
- DingTalk
- Telegram
- Discord

### Conversation Kind

OpenHive should normalize provider conversations into a small shared set:

- `direct`
- `group`
- `thread`
- `channel`

Not every provider will support every kind, but the shared runtime should use
these generic categories.

### Endpoint Binding

An endpoint binding connects an OpenHive agent to an external conversation or
identity boundary.

Examples:

- a Keeper bound to one person's direct conversation path
- a Scout bound to one registered group or channel
- a future API-facing agent bound to a token or service identity

### Trust Model

The trust model defines the primary security boundary for the interaction.

Recommended values:

- `person_bound`
- `group_bound`
- `token_bound`
- `schedule_bound`

## Current Interpretation Of Keeper And Scout

Keeper and Scout remain valid product concepts, but they should now be read as
archetypes on top of the shared channel model.

- `Keeper`
  - usually `direct`
  - usually `person_bound`
  - project-owner or operator facing
- `Scout`
  - usually `group` or `channel`
  - usually `group_bound`
  - collaboration or monitoring facing

This preserves current behavior while allowing more interaction patterns later.

## Provider-Neutral Objects

### Inbound Message

An inbound message is the normalized object passed into routing and agent
selection logic.

Suggested shape:

```python
class InboundMessage(BaseModel):
    provider: str
    conversation_kind: Literal["direct", "group", "thread", "channel"]
    provider_app_id: str | None = None
    conversation_id: str
    thread_id: str | None = None
    sender_id: str
    sender_display_name: str | None = None
    text: str
    raw_payload_ref: str | None = None
```

### Outbound Message

An outbound message is the normalized object the runtime asks a provider to
send.

Suggested shape:

```python
class OutboundMessage(BaseModel):
    provider: str
    conversation_id: str
    thread_id: str | None = None
    text: str | None = None
    markdown: str | None = None
    attachment_artifact_ids: list[str] = []
    action_payload: dict = {}
```

### Endpoint Binding

Suggested shape:

```python
class EndpointBinding(BaseModel):
    agent_id: str
    provider: str
    trust_model: Literal[
        "person_bound",
        "group_bound",
        "token_bound",
        "schedule_bound",
    ]
    provider_app_id: str | None = None
    conversation_id: str | None = None
    actor_id: str | None = None
```

## Provider Adapter Interface

OpenHive should route all provider-specific work through a provider interface.

Suggested shape:

```python
class ChannelProvider(Protocol):
    async def parse_inbound(self, raw_payload: dict) -> InboundMessage: ...
    async def send_message(self, outbound: OutboundMessage) -> dict: ...
    async def bind_endpoint(self, binding: EndpointBinding) -> None: ...
```

This interface is intentionally narrow:

- parse inbound provider payloads
- send outbound messages
- support provider-specific binding operations if needed

The runtime should not depend on the raw provider SDK beyond the adapter.

## Feishu As The Current Baseline

Feishu remains the current baseline implementation.

Today, Feishu-specific concerns include:

- webhook or websocket event handling
- direct-message vs group routing
- card-based interaction
- app-level channel selection
- Keeper pairing and Scout registration flows

Those remain valid current features, but they should increasingly live behind
the provider adapter and endpoint-binding model.

## Current Secondary Providers

OpenHive still treats Feishu as the baseline provider, but Telegram is no
longer only a webhook proof of concept.

The current Telegram surface now supports:

- direct-message routing through the same provider-neutral auth and PM-binding path used by GatewayBot and Keeper
- registered group and forum-topic routing through the shared Scout path
- topic-aware outbound replies that preserve `message_thread_id`
- reply-to preservation for normal inbound-response turns
- Markdown send attempts with plain-text fallback when Telegram rejects formatting
- long text chunking inside Telegram message length limits

Telegram-specific rich UI features such as inline keyboards remain optional and
outside the shared channel contract.

## Future Providers

The next providers should be selected based on user and ecosystem value, not
only implementation similarity.

Likely candidates:

- DingTalk
  - strong relevance for enterprise collaboration
- Telegram
  - useful for developer-centric and community-facing automation
- Discord
  - useful for community, support, and developer workflows

OpenHive should not require all providers to support every rich interaction
feature before they can be integrated.

## First-Party Web Channel

OpenHive should also support a first-party web channel for local operation and
public onboarding.

That provider should:

- behave like a real channel provider rather than a dashboard-only shortcut
- support direct Keeper chat and group-style Scout collaboration
- require no external IM credentials
- make the zero-dependency public preview path concrete
- split normalized transcript sources into `web_direct` and `web_group` while
  treating legacy `web` rows as compatibility aliases during migration

See `docs/WEB-CHANNEL.md` for the specific Local Chat design.

## Shared Feature Surface Vs Optional Enhancements

The core channel contract should cover the shared feature surface:

- receive message
- send text or markdown-like message
- identify conversation kind
- bind an endpoint
- route by trust model

Provider-specific enhancements should remain optional:

- Feishu cards
- Telegram inline keyboards
- Discord embeds
- DingTalk action cards

The shared runtime should not depend on these enhanced features being present.

## Routing Model

OpenHive routing should move toward this order:

1. provider adapter parses inbound event into `InboundMessage`
2. gateway applies binding and trust rules
3. router resolves target entrypoint or agent
4. runtime executes agent turn
5. outbound response is rendered into `OutboundMessage`
6. provider adapter sends provider-native output

This preserves the control-plane role of gateway while decoupling routing from
provider-specific payload semantics.

## Identity And Binding Interaction

The channel model must align with the identity model.

Important distinctions:

- platform account is not the same as external provider identity
- provider identity is not the same as project-scoped binding
- Keeper pairing is not the same as account admission

See `docs/platform-identity-model.md` for identity semantics and
`docs/onboarding-flow.md` for the current baseline Feishu user journey.

## Recommended Migration Strategy

The migration should be incremental.

### Step 1

Introduce shared channel objects and provider interfaces while Feishu remains
the only concrete implementation.

### Step 2

Move Feishu parsing and sending behind the provider interface.

### Step 3

Refactor routing logic to operate on normalized inbound messages and endpoint
bindings.

### Step 4

Add one more provider proof of concept.

### Step 5

Generalize dashboard and extension metadata to expose provider compatibility.

## Extension And Marketplace Interaction

Extensions should be able to declare channel compatibility metadata.

Examples:

- a notification plugin may support only Feishu and Telegram
- a bundle may be designed for Discord community workflows
- a blueprint may require a group-capable provider

That compatibility should be visible in:

- the local Extension Hub
- the community marketplace catalog
- project and agent assignment flows

## Dashboard Implications

The dashboard should eventually expose:

- configured providers
- provider health and configuration state
- channel bindings
- compatible extensions and bundles by provider

This should not require users to understand provider-specific implementation
details before they can operate the system.

## Preview-Era Recommendation

For the current `0.x` phase:

- treat Feishu as the baseline external provider
- define the provider-neutral contract now
- define a first-party `web_local` provider for zero-dependency onboarding and
  local evaluation
- migrate Feishu to the contract before adding too much more provider-specific
  logic
- add one additional external provider as a proof of concept before `1.0`

## Non-Goals

This document does not attempt to define:

- every provider's full payload schema
- card/interactive UI parity across providers
- final database schema for all binding records
- every operational detail of webhook verification

Those should be documented in follow-up implementation or provider-specific
design notes.
