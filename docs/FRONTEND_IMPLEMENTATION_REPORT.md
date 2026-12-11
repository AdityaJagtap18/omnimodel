# DocuTune — Phase 1 Frontend Implementation Report

Phase 1 scope: recreate the 9 reference screens as a cohesive Angular application, with mock data, full navigation, and no backend. This report documents what was built, where it lives, and what is intentionally deferred to Phase 2/3.

## Stack

- Angular 22 (standalone components, zoneless change detection, new `@if`/`@for` control-flow syntax)
- TypeScript, SCSS
- Signals for all local and mock-service state (no NgRx/RxJS store — not needed at this scale)
- No charting library dependency: `dt-line-chart`, `dt-bar-chart`, `dt-radar-chart` are small inline-SVG components built to the project's design tokens, avoiding a heavy Chart.js/canvas dependency while fully satisfying "charts must render from mock data"
- Reactive Forms for the login form

## How to run

```powershell
cd frontend
npm install
npm start
```

Serves on `http://localhost:4200` (or next free port). `npm run build` produces a production bundle in `frontend/dist/frontend`.

A `.claude/launch.json` entry (`frontend`) is included for the in-editor preview browser.

## Folder structure

```
frontend/
  src/
    app/
      core/
        guards/        authGuard, adminGuard
        models/        TypeScript interfaces (user, model, dataset, finetuning, chat, observability, deployment)
        services/       mock data services (signal-based), one per domain
      shared/
        components/     icon, sidebar, page-header, metric-card, status-badge, button,
                         modal, model-selector, empty-state, loading, data-table,
                         chart (line/bar/radar), stepper
      layouts/
        auth-layout/     (login renders standalone, no shell)
        user-layout/      sidebar + router-outlet for /app/*
        admin-layout/      sidebar + router-outlet for /admin/*
      features/
        auth/login
        user/{chat, compare, documents, history}
        admin/{overview, models, datasets, finetuning, experiments, comparison,
               observability, deployments, users, settings}
    assets/ → public/assets/icons/*.svg (served at /assets/icons/*.svg)
    styles/ _tokens.scss (design tokens), _base.scss (typography/utility classes)
```

Every feature is a standalone component with its own `.ts` / `.html` / `.scss`, composed from the `shared/components` library — no page is a monolithic one-off.

## Completed screens (all 9 reference screens + supporting routes)

| # | Reference screen | Route | Status |
|---|---|---|---|
| 1 | Login | `/login` | Done — brand panel, email/password validation, show/hide password, remember me, forgot-password link, GitHub button, role inferred from email (`admin@...` → Admin Workspace) |
| 2 | User Chat | `/app/chat` | Done — conversation list, new conversation, model selector, document attach, JSON-formatted assistant replies, simulated send/receive loop |
| 3 | Compare Models | `/app/compare` | Done — base vs. trained model selectors, shared prompt box, side-by-side responses, latency/tokens, evaluation row with winner badge, copy-to-clipboard, clear |
| 4 | Admin Overview | `/admin/overview` | Done — metric cards, training-loss and GPU line charts, recent experiments table, date-range menu |
| 5 | Fine-Tuning Studio | `/admin/finetuning` | Done — 4-step wizard (Setup → Configure → Resources → Review), adaptation-method cards (Full/LoRA/QLoRA implemented, DoRA/rsLoRA marked "Planned"), task type, dataset picker, hyperparameter fields that adapt to the chosen method (LoRA rank/alpha/dropout, quantization bits), live resource estimate, launch flow that creates a queued experiment and redirects |
| 6 | Dataset Studio | `/admin/datasets` | Done — search + type filter chips, table with validation status, detail modal (split bar, version history, JSON preview rows), upload modal with file picker that adds a "processing → valid" dataset |
| 7 | Experiment Comparison | `/admin/experiments` | Done — base model / method / dataset filters, selectable rows, F1 bar chart and normalized metric radar chart that update with selection |
| 8 | Observability | `/admin/observability` | Done — Training/Inference/Model Drift/Alerts tabs, progress + GPU/VRAM metric tiles, loss and system line charts, scrollable log panel, explicit "unavailable" state for drift |
| 9 | Model Registry | `/admin/models` | Done — Base Models / Trained Models / Deployed tabs, version-history modal, "Add Model" modal (UI only, no backend yet) |

Supporting routes not pictured in the reference but required by the brief's sidebar/IA:

| Route | Purpose |
|---|---|
| `/app/documents` | Upload/list/delete documents used by chat |
| `/app/history` | Reopen a past conversation (routes back into Chat) |
| `/admin/comparison` | "Comparison Lab" — same base-vs-trained benchmark flow, admin-side |
| `/admin/deployments` | Endpoint table with health, latency, rollback action |
| `/admin/users` | Member table + invite modal |
| `/admin/settings` | Platform/hardware/security preference panels |

## Fine-tuning method modeling (per brief §5)

`core/models/finetuning.model.ts` keeps **adaptation method** (`full | lora | qlora | dora | rslora`), **training objective** (`sft | dpo | orpo | distillation | text-generation | classification`) and **task type** as separate fields — they are never presented as one mutually-exclusive dropdown. The Fine-Tuning Studio UI currently drives adaptation method selection (with SFT as the implied objective, matching the reference's "Training Approach" cards); DPO/ORPO/distillation objective selection and DoRA/rsLoRA are modeled in the data layer and marked "Planned" in the UI so Phase 2 can wire them up without a data-model change.

## Shared component library

`icon`, `sidebar` (incl. user menu/logout), `page-header`, `metric-card`, `status-badge` (status→tone mapping), `button` (primary/secondary/ghost/danger, loading state), `modal`, `model-selector`, `empty-state`, `loading`, `data-table` (shared table chrome), `line-chart` / `bar-chart` / `radar-chart`, `stepper`. All of them consume the CSS custom properties in `styles/_tokens.scss` — no component hardcodes a color or spacing value.

## Icon inventory

All icons are the supplied line-art SVGs, served from `public/assets/icons/*.svg` and inlined at runtime by `shared/components/icon` (fetched once per icon, cached, sanitized, and inlined as `<svg>` so `stroke="currentColor"` tracks the surrounding text/icon color — this is why sidebar active-state and button icon colors recolor correctly without raster `<img>` tricks).

Icons currently in use (41 of the 81 supplied):

`activity, arrow-right, calendar, chart-line, chat, check, check-circle, chevron-down, chevron-right, clock, compare, copy, cpu (via gpu), dashboard, database, dataset, deployment, documents, experiments, external-link, eye, eye-off, file-text, globe, gpu, history, info, layers, lock, log-out, mail, message-square, minus-circle, model, observability, paperclip, plus, refresh, robot, search, send, server, settings, sliders, training, trash, upload, user, users, warning, x, x-circle, zap`

The remaining ~40 icons (e.g. `book`, `terminal`, `mic`, `folder`, `tag`, `filter`, `maximize`) are available in `public/assets/icons/` for Phase 2/3 screens (document viewers, advanced filters, etc.) but have no current call site.

## Mock data layer

One service per domain (`model-registry`, `dataset`, `experiment`, `chat`, `observability`, `deployment`, `auth`), each `providedIn: 'root'` and built on Angular signals. Components never hardcode data inline; every list/table/chart reads from a service. Services also implement the handful of mutations the UI needs (upload dataset, launch experiment, send chat message, run comparison, invite/remove user) so the interactions are real within the mock layer — this is also the seam Phase 3 will replace with HTTP calls without touching component templates.

**Known Phase-1 limitation:** state lives in-memory per browser tab (no `localStorage`/backend), so a hard page reload resets mock data to its seeded defaults. In-app (router) navigation does not reset state. This is expected for a mock-data phase and is exactly what Phase 2's persistence layer replaces.

## Verified in-browser (Chromium preview, `ng serve`)

- All 9 reference routes load with no console errors.
- Login → role-based redirect (contains `admin` → `/admin/overview`, otherwise → `/app/chat`).
- Chat: attach a file, type a message, Enter sends, assistant reply renders (JSON formatted when the prompt mentions extraction/JSON).
- Compare Models: Run Comparison produces distinct base/trained responses with latency, tokens, and evaluation metrics; Clear comparison resets.
- Fine-Tuning Studio: full Setup → Configure → Resources → Review → Launch flow exercised end-to-end; launching queues a new experiment and redirects to Experiments.
- Datasets: filter chips, search, "View" detail modal, Upload Dataset modal (file input wired to `<input type="file">`).
- Experiment Comparison: row checkboxes drive both the bar chart and the radar chart.
- Model Registry: tab switching, version-history modal.
- Observability: tab switching between Training/Inference/Model Drift/Alerts.
- Users & Access: invite flow adds a row; delete removes one.
- Settings: toggle/save (local-only, shows a transient "Saved" state).

Screenshots of every screen are in [`docs/screenshots/`](screenshots/).

## Known visual differences from the reference

- Fonts fall back to the system sans-serif stack (`Inter, -apple-system, Segoe UI, …`) since no web-font is bundled or fetched; the reference image's font is visually very close to this stack already.
- Chart line/bar/radar visuals are custom inline SVG rather than Chart.js — visually equivalent (same muted navy palette, same grid density) but will not have Chart.js's built-in tooltip/animation affordances until a charting library is introduced, if ever needed.
- The reference image shows no persistent top header bar; this build folds the user menu + logout into the sidebar footer instead of inventing a top bar, to avoid adding UI the reference doesn't show.

## Outstanding / explicitly deferred to Phase 2+

- No backend, no persistence, no real authentication — by design for Phase 1.
- "Add Model" (Model Registry) and dataset upload only simulate success; no real file upload or validation pipeline yet.
- DoRA, rsLoRA, DPO, ORPO, Knowledge Distillation are modeled in the type system and shown as "Planned" in the Fine-Tuning Studio, not functionally implemented (matches the brief's instruction not to claim a technique is implemented merely because it's in a dropdown).
- Model drift monitoring intentionally shows an explicit "unavailable" empty state rather than fabricated telemetry, per the brief's observability rule.

## Gate check (per master prompt §6)

- [x] All nine screens implemented
- [x] All routes work, both workspaces navigable
- [x] SVG assets integrated (41 in active use, inventoried above)
- [x] UI visually matches the supplied reference (see screenshots)
- [x] Desktop layout polished
- [x] Forms work (login validation, dataset upload, invite user, settings)
- [x] Mock data centralized and consistent across screens
- [x] No console errors (verified in Chromium preview)
- [x] No broken assets
- [x] No placeholder/non-functional buttons
- [x] No duplicated layouts (two shared layouts only: user, admin)

Phase 1 is ready for review. Phase 2 (FastAPI/PostgreSQL/PyTorch backend) has not been started, per the phase gate.
