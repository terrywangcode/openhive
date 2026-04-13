# Issue Draft: Dashboard Language Preference Does Not Change UI Copy

## Summary

The dashboard `Settings -> Language` control saves a language preference, but the preference does not actually change dashboard copy across authenticated pages.

## Current Behavior

- The selected value is stored in `localStorage` via `DASHBOARD_LANGUAGE_STORAGE_KEY`.
- `AppShell` listens for the preference change and calls `applyDashboardLanguageToDocument()`.
- `applyDashboardLanguageToDocument()` only updates `document.documentElement.lang` and related `data-` attributes.
- No shared translation dictionary, message provider, or route/component copy layer consumes that resolved language.
- Result: operators can save `English` or `Simplified Chinese`, but almost all visible UI copy stays unchanged.

## Expected Behavior

- Changing the dashboard language in `Settings` should update visible UI copy across authenticated dashboard routes.
- The selected preference should persist for future visits in the current browser.
- `system` mode should follow the browser language only when there is no explicit saved preference.

## Scope

Frontend-only follow-up.

This does not currently require backend API changes. The missing piece is a production translation layer in `web/` that reads the resolved dashboard language and serves translated copy to shared shell and page components.

## Suggested Implementation Direction

1. Introduce a shared dashboard i18n dictionary/provider in `web/src/lib/` or `web/src/components/`.
2. Move shell and page copy behind translation keys instead of inline English strings.
3. Expose a small translation hook for authenticated dashboard pages and shared UI primitives.
4. Keep `Settings` as the owner of persisted language preference.
5. Add regression coverage for:
   - saved language preference
   - `system` fallback
   - visible copy changes on at least one shared shell component and one page component

## Key Files

- `web/src/lib/dashboard-language.ts`
- `web/src/components/ui/app-shell.tsx`
- `web/src/app/settings/page.tsx`

## Repro

1. Open `Settings`.
2. Change language from `Use browser default` to `Simplified Chinese`.
3. Save the preference.
4. Navigate to `Projects`, `Usage`, or `Audit`.
5. Observe that visible copy stays in English.
