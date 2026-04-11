# OpenHive Dashboard Implementation Design Spec

This document is the implementation-oriented design reference for the dashboard
prototype in `design-prototypes/dashboard-concept-v2_1/`.

Its job is to convert the current prototype direction into stable design rules
for future production work. Treat it as the shared contract for design,
frontend, and product reviews.

If a new page or component does not fit this document, update the document
before or together with the UI change.

## 1. How To Use This Spec

Use this document in four layers:

1. `Product intent`
   - defines what the product should feel like
2. `Tokens`
   - defines shared visual primitives
3. `Layouts` and `Components`
   - defines reusable UI structure
4. `Interaction rules`
   - defines consistent behavior across the product

When implementing production UI:

- start from tokens
- compose from shared components
- fit the page into a known layout pattern
- verify interactions against the interaction rules

## 2. Product Intent

### 2.1 Positioning

OpenHive is a management console for operating projects, agents, usage, audit
history, and settings.

It is not:

- a marketing site
- a BI dashboard
- a card-heavy executive summary product

It should feel like:

- calm
- precise
- operational
- trustworthy
- modern but restrained

### 2.2 Reference qualities

The intended quality bar is close to products like the OpenAI Platform:

- quiet visual hierarchy
- compact information density
- careful spacing
- restrained accents
- polished but low-drama interactions

### 2.3 Non-goals

Do not introduce:

- oversized hero typography
- bright SaaS gradients as the default UI style
- decorative consumer motion
- page-by-page visual drift
- different interaction logic for similar controls

## 3. Tokens

Tokens are the first implementation layer. Production UI should centralize these
as shared theme variables instead of hardcoding per-page values.

### 3.1 Color tokens

Current base tokens from the prototype:

| Token | Value | Primary usage |
| --- | --- | --- |
| `--bg` | `#f7f7f4` | page background |
| `--panel` | `#ffffff` | primary surface |
| `--panel-muted` | `#fafaf8` | quieter surface |
| `--panel-tint` | `#f0f1ee` | soft neutral fill |
| `--line` | `#e6e7e3` | default border |
| `--line-strong` | `#d7d9d3` | stronger divider or selected border |
| `--text` | `#202320` | primary text |
| `--text-soft` | `#5f665f` | secondary text |
| `--text-faint` | `#8a9088` | tertiary text and labels |
| `--accent` | `#202320` | primary emphasis |
| `--accent-soft` | `#eef0eb` | soft selected background |
| `--warn` | `#9f6a1f` | warning foreground |
| `--warn-soft` | `#f7efe3` | warning background |
| `--danger` | `#a33a2c` | destructive foreground |
| `--danger-soft` | `#fbecea` | destructive background |

### 3.2 Color rules

- Neutral colors should carry most of the UI.
- Green should be a controlled operational accent, not a brand flood color.
- Amber is for review-needed and warning states.
- Red is for destructive or critical states only.
- Never rely on color alone; pair state with copy, icon, or badge label.

### 3.3 Typography tokens

Font stacks:

- Sans: `Soehne`, `IBM Plex Sans`, `Segoe UI`, `sans-serif`
- Mono: `SFMono-Regular`, `IBM Plex Mono`, `Menlo`, `monospace`

Recommended semantic sizes:

| Role | Target range |
| --- | --- |
| Page title | `1.08rem` to `1.45rem` |
| Surface title | `0.98rem` to `1rem` |
| Body copy | `0.82rem` to `0.9rem` |
| Secondary copy | `0.78rem` to `0.84rem` |
| Labels and metadata | `0.66rem` to `0.74rem` |

Typography rules:

- Use compact hierarchy.
- Prefer semibold for titles and important actions.
- Keep operational copy short.
- Use monospaced text only for IDs, codes, and system strings.

### 3.4 Spacing tokens

Shared rhythm:

- `4px` for micro offsets
- `6px` to `8px` for chips and control internals
- `10px` to `12px` for row internals
- `14px` to `16px` for surface padding
- `18px` to `24px` for shell spacing

Rules:

- Keep density medium, not sparse.
- Use the same vertical rhythm across pages with similar content.
- Table rows and form groups should not invent their own spacing systems.

### 3.5 Radius tokens

Current scale:

- `--radius-xl: 20px`
- `--radius-lg: 16px`
- `--radius-md: 12px`
- `--radius-sm: 10px`

Usage:

- main surfaces: `16px`
- compact rows and table items: `10px` to `14px`
- pills and chips: full pill radius

### 3.6 Elevation and shadow

Default shadow is intentionally light.

Use shadows for:

- surfaces
- hover emphasis
- floating layers like tooltip and modal

Avoid:

- deep, dark consumer-style elevation
- using shadow where border contrast is enough

### 3.7 Motion tokens

Motion should be subtle and fast.

Recommended timing:

- hover and focus transitions: `140ms` to `180ms`
- layout changes like sidebar collapse: `180ms`
- tooltip fade and float: `140ms`

Motion types allowed:

- opacity
- border/background color change
- tiny translateY
- light shadow shifts

## 4. Layout Spec

Layout should be consistent before page-specific styling starts.

### 4.1 App shell

All main pages should use the same shell:

- left sidebar
- top app bar
- content canvas

Rules:

- the shell is stable across modules
- page identity should change inside the canvas, not by changing shell style
- the shell should always feel like one product

### 4.2 Sidebar layout

Sidebar responsibilities:

- top-level module navigation
- workspace-independent navigation grouping
- brand identity
- collapse and expand control

Rules:

- grouped sections only
- each nav item has one icon
- optional counts only where meaningful
- collapsed mode must preserve icon alignment
- collapse state persists
- no flash when interacting in collapsed state

### 4.3 App bar layout

App bar responsibilities:

- workspace context
- top-level app links
- account identity

Rules:

- do not duplicate page title here
- keep action count low
- use it for context, not for module detail

### 4.4 Page header layout

Every page should have a compact page header:

- kicker
- title
- one-sentence subtitle
- optional action group

Rules:

- headers should orient the user quickly
- subtitles stay short
- action groups stay sparse
- headers should never visually overpower the data layer

### 4.5 Summary strip layout

Summary strips appear directly below headers for dense context:

- compact chips
- current section chip if needed
- key metadata
- optional status badge

Use this pattern for:

- project detail context
- module-level quick metadata

### 4.6 Local navigation layout

Use local tabs only inside a single object workspace, such as a project.

Rules:

- local nav should be compact
- pill or restrained tab treatment is preferred
- sticky local nav is acceptable for long pages
- active state should be obvious but quiet

### 4.7 Content grid layout

Allowed content grid patterns:

- single-column stack
- two-column split with main panel and side panel
- compact multi-card metric strip
- table plus inspector

Preferred usage:

- `Projects`: operations list plus side panel
- `Project detail`: stacked sections and focused module grids
- `Usage`: summary metrics plus reporting tables
- `Audit`: record list plus selected-event inspector
- `Settings` and `Admin`: structured forms and tables

## 5. Component Spec

Components should be shared, not rebuilt differently on each page.

### 5.1 Surface

Purpose:

- base container for grouped content

Visual rules:

- near-white background
- soft border
- light elevation
- compact radius
- compact padding

Use surface variants rather than entirely new container styles.

### 5.2 Page actions

There are three action weights:

#### Primary button

Use for the single most important action in a local context.

Rules:

- dark fill
- white text
- do not stack many primary buttons together

#### Ghost button

Use for secondary actions.

Rules:

- neutral background
- visible border
- subtle hover lift and contrast increase

#### Dense action link

Use inside tables or compact rows where a full button is too heavy.

Rules:

- icon plus label
- lighter emphasis than a button
- should still read as interactive

### 5.3 Navigation item

Structure:

- icon
- label
- optional count

States:

- default
- hover
- active
- collapsed-sidebar compatible

Rules:

- active state uses background and text contrast together
- icon rhythm must remain consistent across all items

### 5.4 Chip

Purpose:

- compact metadata
- section context
- supporting object information

Rules:

- chips are informational, not status-heavy
- keep text short
- use accent chip variant only for current context, not everywhere

### 5.5 Badge

Purpose:

- status
- health
- review state
- warning state

Rules:

- badges should carry semantic meaning
- use a limited state vocabulary
- do not overload rows with many badges

### 5.6 Table

Tables are a first-class product primitive.

Structure:

- compact header row
- consistent row padding
- primary content in first column
- secondary content line allowed inside first column

Rules:

- row heights should stay broadly consistent across modules
- headers should align to the same rhythm
- long values truncate
- truncation must have a recovery path
- selected row styles should be shared where selection exists

Recommended row content hierarchy:

- first line: primary label
- second line: supporting text or metadata

### 5.7 Tooltip

Purpose:

- reveal truncated content without expanding layout

Rules:

- custom tooltip only
- do not use browser native title styling
- show only when text is actually truncated
- use dark translucent background
- support top and bottom placement
- informational only, never interactive

### 5.8 Form controls

Form control families:

- text input
- select
- search shell
- modal form fields

Rules:

- rounded but restrained
- compact height
- soft border
- consistent spacing
- labels are required for real product UI

### 5.9 KPI card

Purpose:

- orient the user quickly with a few key metrics

Rules:

- compact only
- one main value plus one supporting label
- do not let KPI cards dominate operational pages

### 5.10 Empty or setup state

Use:

- one short explanation
- one next action
- optional checklist

Avoid:

- oversized illustration
- splashy onboarding art
- marketing tone

## 6. Interaction Rules

### 6.1 Clickability

- All interactive controls must show pointer cursor.
- Non-interactive rows must not look fully clickable.
- Interaction affordance should be explicit on links, buttons, and action items.

### 6.2 Hover

Allowed hover changes:

- border color
- background color
- text color
- light elevation
- small upward translate

Disallowed hover behavior:

- layout shifts
- dramatic color jumps
- large motion

### 6.3 Focus

Keyboard focus must remain visible for:

- links
- buttons
- inputs
- selects
- local tabs

Focus style should be consistent and understated, not absent.

### 6.4 Selected state

Selected state is different from hover.

Use selected state for:

- currently viewed project in a list
- active audit row
- active tab
- active filter chip

Selected state should use:

- stronger border or inset accent
- subtle background change
- optional context chip

### 6.5 Truncation

Truncation is allowed for dense operational UI, but must follow rules:

- truncate only where width is constrained
- prefer truncating metadata before primary labels
- provide tooltip reveal for truncated content
- revisit column width before overusing truncation

### 6.6 Motion

Keep motion minimal and purposeful.

Use motion for:

- tooltip fade
- sidebar collapse
- button or row hover polish

Avoid:

- looping animation
- heavy bounce or spring
- decorative motion unrelated to task flow

### 6.7 Sidebar behavior

Rules:

- collapse state persists
- toggle is always in the sidebar header
- collapsed icon alignment stays centered
- interactions in collapsed mode must not trigger expand-collapse flicker

### 6.8 Tooltip behavior

Rules:

- position above if space allows, otherwise below
- arrow should reflect placement
- tooltip should reposition on scroll and resize
- tooltip should disappear on pointer leave and focus out

## 7. Page Archetypes

These patterns define how major product areas should be built.

### 7.1 Projects index

Primary job:

- scan project state
- compare setup and activity quickly
- route into detail

Pattern:

- compact summary metrics
- filters
- operations table or list
- explicit actions

### 7.2 Project workspace

Primary job:

- manage one project in depth

Pattern:

- local project header
- summary strip
- local tabs
- focused operational modules

### 7.3 Usage

Primary job:

- understand token usage, request patterns, and breakdowns

Pattern:

- summary metric strip
- reporting tables
- stable numeric hierarchy

### 7.4 Audit

Primary job:

- review changes and inspect one event in context

Pattern:

- filtered record list
- explicit selected state
- inspector panel
- pagination if needed

### 7.5 Settings and Admin

Primary job:

- configure stable platform behavior
- manage users and permissions

Pattern:

- grouped surfaces
- structured forms
- quiet but clear action hierarchy

## 8. Copy and Content Rules

### 8.1 Tone

Copy should be:

- short
- factual
- operational
- plain English

### 8.2 Label consistency

Use stable naming across all pages.

Examples:

- `Project Settings`, not sometimes `Config`
- `Prompt Review`, not sometimes `Prompt Lab`
- `Usage`, not sometimes `Billing Usage` unless that is a true separate concept

### 8.3 Status vocabulary

Prefer a small shared status language:

- Healthy
- Needs review
- Scaling
- Active
- Pending
- Logged
- Review
- Tracked

### 8.4 Localization

The dashboard prototype supports English and Simplified Chinese from the same
shared shell and component system.

Rules:

- treat English as the source copy for product writing and implementation docs
- translate user-facing UI copy through one shared locale layer, not per-page ad
  hoc conditionals
- keep system identifiers such as `project_id`, `agent_id`, `trace_id`, and
  config keys in their canonical English form
- preserve layout density across locales; Chinese copy should not trigger a
  larger visual scale than English
- use the same action hierarchy, badges, and table structure in both locales
- store locale preference persistently so page-to-page review stays consistent
- keep the formal language control in user preferences or settings instead of
  the primary app shell

Implementation guidance:

- shared app-shell text, page headers, buttons, and helper copy should come
  from central translation keys
- mock data labels may remain canonical when they represent IDs, roles, or API
  fields, but explanatory text should still be localized
- tooltip, modal, and pagination copy should switch together with the main
  page locale

## 9. Production Implementation Guidance

When moving from prototype to production:

- extract tokens first
- create shared primitives second
- map page archetypes third
- then implement feature-specific content

Recommended shared primitive list:

- app shell
- sidebar nav item
- page header
- surface
- primary button
- ghost button
- action link
- chip
- badge
- tab
- table
- tooltip
- form field shell

## 10. Review Checklist

Before shipping a new UI flow, check:

- Does it use shared tokens instead of custom page colors?
- Does it fit a known layout pattern?
- Are button styles and action weights consistent?
- Are row heights and table headers aligned with other modules?
- Are hover and focus states subtle but visible?
- Is truncation handled responsibly?
- Does it feel like the same product as Projects, Usage, Audit, Settings, and Admin?

## 11. Source References

Implementation references for this prototype:

- `design-prototypes/dashboard-concept-v2_1/styles.css`
- `design-prototypes/dashboard-concept-v2_1/app.js`
- `design-prototypes/dashboard-concept-v2_1/projects.html`
- `design-prototypes/dashboard-concept-v2_1/project-detail.html`
- `design-prototypes/dashboard-concept-v2_1/usage.html`
- `design-prototypes/dashboard-concept-v2_1/audit.html`
- `design-prototypes/dashboard-concept-v2_1/settings.html`
- `design-prototypes/dashboard-concept-v2_1/admin.html`

This document is the human-readable source of truth that should stay aligned
with those files.
