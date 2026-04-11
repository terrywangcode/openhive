# OpenHive Figma And Storybook Workflow

This document defines the recommended workflow for using Figma and Storybook
together during the formal implementation of the OpenHive dashboard.

The goal is to avoid two common failure modes:

- design exists only in Figma and drifts away from production
- production UI exists only in code and lacks a shared review language

The best practice is to use both:

- Figma as the design and handoff source
- Storybook as the implementation and component truth source

## 1. Roles Of Each Tool

### Figma is for

- information architecture
- page-level layout exploration
- component visual design
- design review
- handoff annotations
- acceptance review before development

### Storybook is for

- production React components
- real component states
- interaction documentation
- visual QA
- regression review
- shared implementation truth

### Production code is for

- real business logic
- API integration
- routing
- data loading
- auth, permissions, and runtime behavior

## 2. Source-Of-Truth Model

Use a layered truth model:

1. `DESIGN_SYSTEM.md`
   - policy layer
   - defines tokens, layouts, components, and interaction rules
2. `Figma`
   - design expression layer
   - defines how shared patterns look on pages
3. `Storybook`
   - implementation truth layer
   - defines the real coded components and states
4. `web/`
   - application assembly layer
   - composes shared components into product pages

Important rule:

- if Figma and Storybook diverge, Storybook should reflect the actual coded
  component, and Figma should be updated quickly
- if code and Storybook diverge, Storybook must be fixed immediately

## 3. Recommended Team Workflow

### Stage 1 - Define system first

Before page migration starts:

- align on `DESIGN_SYSTEM.md`
- define token vocabulary
- define component names
- define layout patterns
- define page archetypes

Output:

- approved design spec
- approved implementation plan

### Stage 2 - Build in Figma at the right level

Do not overdesign too early.

Create in Figma:

- app shell
- sidebar
- app bar
- page header
- surfaces
- buttons
- chips
- badges
- table patterns
- tabs
- forms
- tooltips

Then create page compositions for:

- Projects
- Project detail
- Usage
- Audit
- Settings
- Admin

Output:

- one shared Figma library
- one page file or page section for major module flows

### Stage 3 - Implement shared UI in Storybook first

Do not jump directly from Figma to product pages.

Build shared coded primitives in Storybook first:

- AppShell
- SidebarNav
- PlatformAppbar
- PageHeader
- Surface
- Button
- ActionLink
- Chip
- StatusBadge
- Tabs
- DataTable
- Tooltip
- MetricCard
- EmptyState

Output:

- coded components with documented variants
- stories for all important states

### Stage 4 - Assemble product pages

Only after shared primitives exist:

- migrate `Projects`
- migrate `Project detail`
- migrate `Usage`
- migrate `Audit`
- migrate `Settings`
- migrate `Admin`

Output:

- product pages that mostly compose shared primitives

### Stage 5 - Close the loop

After a page is built:

- compare implementation against Figma
- compare component behavior against Storybook
- update Figma if implementation improved the pattern
- update Storybook if the implementation introduced a new shared state

## 4. Recommended Figma Structure

### File structure

Keep Figma structure simple:

- `00 Foundations`
- `01 Components`
- `02 Page Patterns`
- `03 Product Pages`
- `04 Handoff / Ready For Dev`

### Inside `00 Foundations`

Include:

- color tokens
- typography scale
- spacing scale
- radius scale
- shadow scale
- motion guidance

### Inside `01 Components`

Include:

- buttons
- chips
- badges
- inputs
- selects
- tabs
- table row patterns
- tooltip
- shell elements

### Inside `02 Page Patterns`

Include:

- app shell
- page header
- table toolbar
- table + inspector
- metrics + tables
- settings form groups

### Inside `03 Product Pages`

Include:

- Projects
- Project detail
- Usage
- Audit
- Settings
- Admin

### Figma rules

- keep one component library, not one per page
- use variables and styles for tokens
- use component variants for states
- do not keep detached duplicates of the same component pattern
- mark only approved frames as ready for development

## 5. Recommended Storybook Structure

### Story organization

Organize stories by design-system intent, not random file order:

- `Foundations`
- `Shell`
- `Navigation`
- `Actions`
- `Data Display`
- `Forms`
- `Feedback`
- `Pages`

### Suggested Storybook groups

- `Foundations/Colors`
- `Foundations/Typography`
- `Shell/AppShell`
- `Shell/PageHeader`
- `Navigation/SidebarNav`
- `Navigation/Tabs`
- `Actions/Button`
- `Actions/ActionLink`
- `Data Display/Chip`
- `Data Display/StatusBadge`
- `Data Display/MetricCard`
- `Data Display/DataTable`
- `Data Display/Tooltip`
- `Forms/Input`
- `Forms/Select`
- `Feedback/EmptyState`
- `Pages/Projects`
- `Pages/ProjectDetail`
- `Pages/Usage`
- `Pages/Audit`

### Story rules

Every important shared component should include stories for:

- default
- hover-relevant visual reference if needed
- active or selected
- disabled if applicable
- long text or overflow case
- loading state if relevant
- empty state if relevant
- error state if relevant

## 6. Recommended Handoff Flow

### Step 1 - Product and design review

Review in Figma:

- structure
- density
- hierarchy
- content grouping
- action priority

Decision:

- approve pattern
- or revise pattern

### Step 2 - Development handoff

When a pattern is approved in Figma:

- attach notes for spacing and behavior only where needed
- link the matching section in `DESIGN_SYSTEM.md`
- create or update implementation tasks

### Step 3 - Storybook implementation

Frontend builds the component or page pattern in Storybook:

- first as shared primitive
- then as page composition if needed

### Step 4 - Implementation review

Review in Storybook before merging:

- visual consistency
- state coverage
- responsive behavior
- truncation behavior
- tooltip behavior

### Step 5 - Product integration

Once approved in Storybook:

- integrate into the real page under `web/src/app/`
- connect real data and interactions

## 7. Best Practices For OpenHive

### 7.1 Build the shell first

For OpenHive, the shell is critical. Build and approve this before deep page work:

- sidebar
- app bar
- page canvas
- page header

### 7.2 Build the table system early

OpenHive is a management product. Most value lives in:

- Projects list
- Audit records
- Usage breakdowns
- project sessions and runs

So the shared table grammar should be implemented early, not last.

### 7.3 Do not rely on page mocks alone

A beautiful page mock is not enough if:

- rows wrap inconsistently
- truncation is unresolved
- table headers do not align
- long IDs break the layout

Storybook should cover these real edge cases.

### 7.4 Keep actions explicit

The product should not hide critical actions behind novelty UI.

In both Figma and Storybook:

- make primary actions obvious
- keep dense actions compact but legible
- ensure hover and focus states clearly indicate interactivity

### 7.5 Use Figma for decisions, Storybook for truth

A useful working rule:

- Figma decides what should exist
- Storybook proves how it actually behaves

## 8. Workflow By Artifact

### When to change Figma

Update Figma when:

- a new shared component appears
- layout strategy changes
- density changes
- visual hierarchy changes
- product review asks for design-level changes

### When to change Storybook

Update Storybook when:

- a shared component is implemented or refactored
- component states change
- table behavior changes
- responsive behavior changes
- tooltip, tab, or button behavior changes

### When to change both

Update both when:

- a shared pattern changes visually and behaviorally
- a page archetype changes
- a component variant becomes part of the official system

## 9. Suggested Review Ritual

For each major page or shared pattern:

1. Review in Figma
   - approve structure and visual direction
2. Review in Storybook
   - approve coded states and behavior
3. Review in product page
   - approve real integration with live data

This three-step review prevents most drift.

## 10. Common Failure Modes To Avoid

### Failure mode 1

Figma is polished but Storybook is missing.

Result:

- developers improvise the component system

### Failure mode 2

Storybook exists but Figma is outdated.

Result:

- design review uses stale references

### Failure mode 3

Pages are built directly in app routes before shared primitives exist.

Result:

- duplicated UI patterns
- inconsistent spacing and states

### Failure mode 4

Every page gets its own special-case table.

Result:

- the product stops feeling unified

## 11. Recommended First Slice For OpenHive

If starting now, this is the best first slice:

1. Create the Figma foundations and component library
2. Build Storybook for:
   - AppShell
   - SidebarNav
   - PageHeader
   - Surface
   - Button
   - Chip
   - StatusBadge
   - Tabs
   - DataTable
   - Tooltip
3. Migrate `Projects`
4. Migrate `Project detail`

This creates the highest leverage base for the rest of the dashboard.

## 12. Success Criteria

This workflow is working when:

- design reviews happen in Figma
- component truth lives in Storybook
- page implementation mostly composes shared primitives
- the real product stays visually aligned with approved designs
- new pages can be developed without reinventing layout or interaction rules
