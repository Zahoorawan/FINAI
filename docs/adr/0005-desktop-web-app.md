# 5. Desktop web app in Vite and React instead of Expo

Date: 2026-12-06. Status: accepted (replaces the Expo client from milestone 1).

## Context

Milestone 1 shipped an Expo (React Native) client run in the browser, so an Android app could follow. On a desktop screen it looked like a phone app: bottom tabs, single column, touch-sized controls. The project owner wants a desktop web app: sidebar navigation, wide dashboards, tables, hover and keyboard use.

## Decision

The client is `web/`: Vite, React 19, TypeScript, Tailwind v4, Base UI for accessible dialogs, selects and popovers, TanStack Query for server state, Recharts for charts. The Expo `app/` folder is removed.

All business logic stays in the FastAPI backend (parsing, categorising, summaries), and the web app only calls `/api`. An Android client can still be added later as a separate Expo app over the same API, without touching the backend.

## Consequences

- Desktop layouts and keyboard shortcuts are first-class; mobile web is usable but not the target.
- No shared UI code with a future Android app; only the API contract is shared.
