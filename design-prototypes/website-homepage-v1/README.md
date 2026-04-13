# OpenHive Website Prototype v1

This is a standalone public-site prototype for OpenHive.

It translates the current positioning and homepage design briefs into a first
implemented marketing page under `design-prototypes/`.

## Files

- `design-prototypes/website-homepage-v1/index.html` - homepage prototype
- `design-prototypes/website-homepage-v1/styles.css` - visual system and responsive layout
- `design-prototypes/website-homepage-v1/app.js` - reveal and section-highlighting interactions

## Design intent

This prototype is built around the current messaging direction:

- OpenHive is an open-source control plane for governed agent systems
- the site should feel like a calm operational surface, not a generic AI landing page
- the visual language should emphasize trust, control, continuity, and extensibility

## How to review

Open `design-prototypes/website-homepage-v1/index.html` directly in a browser,
or run a local static server from the repo root:

```bash
python3 -m http.server 9000
```

Then open:

- `http://localhost:9000/design-prototypes/website-homepage-v1/`

## What to review

- Does this feel like the right brand direction for OpenHive?
- Is the homepage narrative order clear enough for first-time visitors?
- Should the visual language become even more industrial and operational, or stay this warm?
- Which sections should be simplified or made sharper before moving into the actual `web/` implementation?
