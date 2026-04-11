# OpenHive Platform Concept v2.1

This is a tighter follow-up to v2.

## What changed from v2

This variant specifically pushes the Projects experience closer to the OpenAI Platform feel:

- tighter left navigation with grouped sections and icon rhythm
- a global app bar above the main canvas
- a large white content canvas instead of a loose page composition
- quieter typography and more neutral management-backend colors
- a more compact project table and a lighter inspector panel
- a collapsible left panel with persisted expand/collapse state
- built-in English and Simplified Chinese switching for review

## What changed from v1

The first version behaved too much like a large all-in-one dashboard. Based on feedback, v2 shifts closer to the information architecture pattern used by products like the OpenAI Platform:

- overview page is only a summary layer
- projects have a dedicated index page
- each project has its own focused workspace
- usage gets its own reporting page
- audit gets its own review page
- settings become a structured platform section

## Files

- `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md` - canonical implementation-oriented design spec covering tokens, components, layouts, and interactions
- `design-prototypes/dashboard-concept-v2_1/FRONTEND_IMPLEMENTATION_PLAN.md` - production rollout plan mapping the design spec onto the real `web/` app
- `design-prototypes/dashboard-concept-v2_1/PROTOTYPE_TO_PRODUCTION_MAPPING.md` - page-by-page and component-by-component mapping from the approved prototype into the real frontend codebase
- `design-prototypes/dashboard-concept-v2_1/IMPLEMENTATION_TASK_CHECKLIST.md` - execution-ready phased checklist with concrete `web/` file touch points for formal frontend development
- `design-prototypes/dashboard-concept-v2_1/ISSUE_TRACKER.md` - milestone, epic, and child issue links for the formal dashboard UI/UX refactor rollout
- `design-prototypes/dashboard-concept-v2_1/FOUNDATION_SUBTASK_BREAKDOWN.md` - engineering-claimable subtask breakdown for the first four foundation issues (`#220`-`#223`)
- `web/AGENTS.md` - scoped frontend agent harness now updated to require the dashboard design references for authenticated UI work
- `web/DASHBOARD_UI_HARNESS.md` - compact dashboard UI/UX harness for future frontend implementation and review
- `design-prototypes/dashboard-concept-v2_1/FIGMA_STORYBOOK_WORKFLOW.md` - recommended collaboration workflow for using Figma and Storybook together during implementation
- `design-prototypes/dashboard-concept-v2_1/index.html` - overview page
- `design-prototypes/dashboard-concept-v2_1/projects.html` - projects list
- `design-prototypes/dashboard-concept-v2_1/project-detail.html` - focused project workspace
- `design-prototypes/dashboard-concept-v2_1/usage.html` - usage and budget page
- `design-prototypes/dashboard-concept-v2_1/audit.html` - audit log and inspector
- `design-prototypes/dashboard-concept-v2_1/settings.html` - members, policy, defaults
- `design-prototypes/dashboard-concept-v2_1/styles.css` - shared visual system
- `design-prototypes/dashboard-concept-v2_1/app.js` - shared static data and small interactions

## How to review

Open `design-prototypes/dashboard-concept-v2_1/index.html` directly in a browser, or run a local static server from the repo root:

```bash
python3 -m http.server 9000
```

Then open:

- `http://localhost:9000/design-prototypes/dashboard-concept-v2_1/`
- `http://localhost:9000/design-prototypes/dashboard-concept-v2_1/projects.html`
- `http://localhost:9000/design-prototypes/dashboard-concept-v2_1/project-detail.html`

Language now lives in `Settings` instead of the global app bar. On first visit,
the prototype defaults to the browser language when it matches a supported
locale; after the user picks a language in settings, that preference is stored
in `localStorage` with the key `openhive_v21_language`.

## What to review

- Is this page separation closer to the product experience you want?
- Should OpenHive default to the Overview page or Projects page?
- Is the Project detail page the right home for pairing, prompt review, and operational actions?
- Should Audit and Usage be even more table-driven than this?
- Does the bilingual behavior feel complete enough for prototype review?
- Does `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md` capture the shared design direction clearly enough for formal development?
- Does `design-prototypes/dashboard-concept-v2_1/FRONTEND_IMPLEMENTATION_PLAN.md` break the production migration into the right workstreams and phases?
- Does `design-prototypes/dashboard-concept-v2_1/PROTOTYPE_TO_PRODUCTION_MAPPING.md` map the approved prototype clearly enough onto the current `web/` routes and components?
- Does `design-prototypes/dashboard-concept-v2_1/IMPLEMENTATION_TASK_CHECKLIST.md` look actionable enough for engineering execution?
- Does `design-prototypes/dashboard-concept-v2_1/ISSUE_TRACKER.md` reflect a clean epic + child-issue rollout plan?
- Does `design-prototypes/dashboard-concept-v2_1/FOUNDATION_SUBTASK_BREAKDOWN.md` make `#220`-`#223` granular enough for engineers to claim directly?
- Do `web/AGENTS.md` and `web/DASHBOARD_UI_HARNESS.md` feel strong enough to keep future dashboard work consistent across Claude, Codex, and human developers?
- Does `design-prototypes/dashboard-concept-v2_1/FIGMA_STORYBOOK_WORKFLOW.md` define a practical enough design-to-development workflow for the team?
