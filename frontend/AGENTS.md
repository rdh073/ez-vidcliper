# Frontend Guidelines

## Scope

This directory owns the React/Vite dashboard, assistant pane, inspector,
settings modal, job creation workflow, and generated API types.

## Conventions

- Source lives in `src/`; do not edit `dist/` or `node_modules/`.
- Keep generated API types in `src/lib/api-schema.ts`; regenerate them instead
  of editing by hand.
- Use existing component, hook, and store patterns before adding new state
  abstractions.
- Preserve compact dashboard UX. Avoid marketing-page layouts, nested cards,
  oversized hero typography, and controls that shift layout on hover.
- Keep provider/model and settings controls editable even when options are
  unavailable; users must be able to recover from bad env/model choices.

## Commands

```bash
npm run dev
npm run build
npm run lint
npm run gen:types
```

Run commands from `frontend/`. For UI behavior changes, verify the running app
in the browser and include screenshots or clear manual notes in the PR.
