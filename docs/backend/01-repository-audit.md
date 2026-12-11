# 1. Repository Audit

Verified directly against the source in `frontend/src/app` (not against the Phase 1 implementation report).
Build state at audit time: `ng build` succeeds, zero console errors in the preview browser.

## 1.1 Folder structure (as it exists today)

```
frontend/src/app/
  core/
    guards/
      auth.guard.ts          → authGuard, adminGuard (CanActivateFn)
    models/                  → 7 files, see §3
    services/                → 7 injectable services, see §2
  shared/
    components/              → icon, sidebar, page-header, metric-card, status-badge,
                                button, modal, model-selector, empty-state, loading,
                                data-table, chart/{line,bar,radar}, stepper
  layouts/
    user-layout/              sidebar (Chat/Compare/Documents/History) + <router-outlet>
    admin-layout/              sidebar (10 admin nav items) + <router-outlet>
  features/
    auth/login/
    user/{chat,compare,documents,history}/
    admin/{overview,models,datasets,finetuning,experiments,comparison,
           observability,deployments,users,settings}/
  app.routes.ts, app.config.ts, app.ts
```

No route, layout, or shared component duplicates another. `app.config.ts` registers
`provideHttpClient()` already (added in Phase 1 for the icon-inlining `IconComponent`,
which `fetch`-and-caches each SVG) — **`HttpClient` is already available app-wide**, which
is useful: Phase 2's `HttpClient`-based services can be added without touching `app.config.ts`.

## 1.2 Every injectable service (`core/services`)

| Service | Backing data | Public methods | Mutating? |
|---|---|---|---|
| `ModelRegistryService` | 8 base models, 3 trained models (in-memory arrays, seeded) | `getBaseModels()`, `getTrainedModels()`, `getBaseModelById(id)`, `getChatModelOptions()`, `getDeployedCount()` | No — read-only |
| `DatasetService` | 4 datasets (signal) | `getAll()`, `getById(id)`, `upload(name, type, samples)` | Yes — `upload` prepends a dataset in `processing` status, flips to `valid` after 1.8s via `setTimeout` |
| `ExperimentService` | 5 experiments + method registry (signal) | `getAll()`, `getById(id)`, `getMethods()`, `getRunning()`, `launch(name, baseModelName, method, datasetName)` | Yes — `launch` prepends a `queued` experiment |
| `ChatService` | 3 conversations, one with messages (signal) | `getActiveConversation()`, `selectConversation(id)`, `newConversation()`, `sendMessage(content, document?)`, `runComparison(prompt, baseModel, trainedModel)` | Yes — all four |
| `ObservabilityService` | One static snapshot | `getSnapshot()` | No |
| `DeploymentService` | 3 deployments, one overview-stats object | `getAll()`, `getOverviewStats()` | No |
| `AuthService` | `sessionStorage`-backed signal | `login(email, password)`, `logout()`, computed `isAuthenticated`, `role` | Yes — `login`/`logout` |

All seven are `providedIn: 'root'` singletons built on Angular **signals**, not RxJS `Observable`s or
`Subject`s. This matters for Phase 2: an HTTP-backed replacement that fetches once and `.set()`s a signal
is a drop-in replacement; one that returns a live `Observable` stream is not, without also changing how
every consuming template reads the value (`service.data$()` call syntax vs. `| async`). The integration
principle "replace mock implementations behind the existing boundary" is interpreted throughout this audit
as: **keep returning signals from these services**, and do the HTTP work inside the method body (populate
the signal in a `.then()`/`effect()`, return a promise or expose a `refresh()` method for callers that need
to await completion — e.g. `DatasetService.upload`, `ExperimentService.launch`).

## 1.3 Every model/interface (`core/models`)

| File | Exports |
|---|---|
| `user.model.ts` | `UserRole`, `AppUser` |
| `model.model.ts` | `ModelSource`, `DeploymentStatus`, `ModelKind`, `BaseModelInfo`, `TrainedModelInfo`, `ModelVersionEntry`, `ModelOption` |
| `dataset.model.ts` | `DatasetTaskType`, `ValidationStatus`, `DatasetSplit`, `DatasetVersionEntry`, `DatasetInfo` |
| `finetuning.model.ts` | `TrainingObjective`, `AdaptationMethod`, `TaskType`, `FineTuningMethodDescriptor`, `Hyperparameters`, `ResourceEstimate`, `ExperimentDraft`, `TrainingJobStatus`, `TrainingExperiment` |
| `chat.model.ts` | `DocumentRef`, `ChatMessage`, `Conversation`, `CompareResult` |
| `observability.model.ts` | `SystemConnectionState`, `SystemMetricPoint`, `TrainingLogLine`, `ObservabilitySnapshot` |
| `deployment.model.ts` | `DeploymentHealth`, `Deployment`, `OverviewStats` |

Full field lists are reproduced in [02-integration-matrix.md](02-integration-matrix.md) next to the
endpoint each one maps to, so they aren't duplicated twice in this document.

**Important existing design decision to preserve:** `finetuning.model.ts` already separates
`AdaptationMethod` (`full|lora|qlora|dora|rslora`) from `TrainingObjective`
(`sft|distillation|dpo|orpo|text-generation|classification`) and from `TaskType`. The backend must not
collapse these into one enum — the brief's "keep adaptation methods and training objectives separate"
requirement is already satisfied in the type system and should stay that way.

## 1.4 Every component that consumes a service

| Component | Route | Services injected |
|---|---|---|
| `LoginComponent` | `/login` | `AuthService` |
| `ChatComponent` | `/app/chat` | `ChatService`, `ModelRegistryService` |
| `CompareComponent` | `/app/compare` | `ChatService`, `ModelRegistryService` |
| `DocumentsComponent` | `/app/documents` | *(none — local `signal<UploadedDocument[]>`, see §6)* |
| `HistoryComponent` | `/app/history` | `ChatService` |
| `OverviewComponent` | `/admin/overview` | `DeploymentService`, `ExperimentService`, `ObservabilityService` |
| `ModelsComponent` | `/admin/models` | `ModelRegistryService` |
| `DatasetsComponent` | `/admin/datasets` | `DatasetService` |
| `FinetuningComponent` | `/admin/finetuning` | `ModelRegistryService`, `DatasetService`, `ExperimentService`, `Router` |
| `ExperimentsComponent` | `/admin/experiments` | `ExperimentService` |
| `ComparisonComponent` | `/admin/comparison` | `ModelRegistryService`, `ChatService` |
| `ObservabilityComponent` | `/admin/observability` | `ObservabilityService`, `ExperimentService` |
| `DeploymentsComponent` | `/admin/deployments` | `DeploymentService` |
| `UsersComponent` | `/admin/users` | *(none — local `signal<PlatformUser[]>`, see §6)* |
| `SettingsComponent` | `/admin/settings` | *(none — four local signals, see §6)* |

Every service-injecting component uses Angular's `inject()` function at the field-initializer level (not
constructor-parameter DI) — this was a deliberate Phase 1 fix for field-initialization ordering under
`useDefineForClassFields`. Phase 2 services should follow the same `inject()`-at-top-of-class pattern for
consistency, though either works.

## 1.5 Guards

- `authGuard` — redirects to `/login` if `AuthService.isAuthenticated()` is false. Applied to both
  `/app` and `/admin` parent routes.
- `adminGuard` — redirects to `/app/chat` if `AuthService.role() !== 'admin'`. Applied only to `/admin`.

Both guards read `AuthService`'s *computed signals*, which today are derived from a `sessionStorage` blob
written by `login()`. **This is the one place the backend changes frontend *behavior*, not just data
source**: Phase 2 replaces the stored blob with a real JWT (access token in memory, refresh token in an
httpOnly cookie or `sessionStorage`, per the security design in
[06-security-design.md](06-security-design.md)), and `isAuthenticated`/`role` become derived from the
decoded/verified token instead of a trusted client-side flag. The guards' *signatures and call sites*
do not change — `authGuard`/`adminGuard` are still `CanActivateFn`s that read `AuthService`.

## 1.6 The three screens with no service boundary

`DocumentsComponent`, `UsersComponent`, and `SettingsComponent` hold their mock data in a `signal(...)`
field declared directly on the component — there is no `DocumentService`, `UserAdminService`, or
`SettingsService` in `core/services` today. This is a real gap relative to the other eleven screens, and
it means Phase 2 cannot "replace the service behind the boundary" for these three, because no boundary
exists yet. The integration matrix proposes three new services with the same shape as the existing seven
(signal-based, `providedIn: 'root'`) — this is additive (new files), not a change to an existing interface,
so it doesn't trip the "don't change interfaces without approval" rule. See
[02-integration-matrix.md §7](02-integration-matrix.md#7-new-service-boundaries-to-introduce-additive-only).

## 1.7 Loading / error / empty states that already exist

| State | Where | How it's built today |
|---|---|---|
| Loading | Compare Models (user + admin) during "Run Comparison" | `dt-loading` component, driven by a local `running` signal set around a `setTimeout` |
| Loading | Fine-Tuning Studio, "Launch Experiment" button | `dt-button [loading]` input, same `setTimeout` pattern |
| Loading | Dataset upload → "processing" row | `DatasetService.upload()` flips `validationStatus` after a `setTimeout` — i.e. the *service* already models an async transition, which maps directly onto a real "processing → valid" backend job |
| Empty | Chat, no messages in the active conversation | `dt-empty-state` |
| Empty | Documents, no documents | `dt-empty-state` |
| Empty | Chat History, no conversations | `dt-empty-state` |
| Empty | Experiment Comparison, no rows after filtering | `@for ... @empty` block, plain text row |
| Empty/"unavailable" | Observability → Model Drift tab | Custom markup (not `dt-empty-state`) explicitly stating drift monitoring is unavailable — this is the UI the brief's "do not fabricate live telemetry" rule points at; it must stay an explicit unavailable state, not get real data invented for it in Phase 2 unless a real drift-detection feature is built |
| Error | **None yet** | No component currently renders a request-failure state, because no component makes a request that can fail. This is new surface area Phase 2 must add (see §4 of [04-api-specification.md](04-api-specification.md) for the shared error envelope every endpoint returns, and the roadmap's note on a shared `ErrorBannerComponent`). |

## 1.8 What the Phase 1 report said vs. what's actually true

Cross-checking the Phase 1 `FRONTEND_IMPLEMENTATION_REPORT.md` against the source above: the report is
accurate on screen count, routes, and icon usage. It does **not** mention the three service-boundary gaps
in §1.6, and it undersells how much mutation logic already exists in the mock services (upload's async
status flip, launch's experiment-queueing, chat's simulated reply) — all of which turn out to be useful
scaffolding for Phase 2, because they already model the *shape* of an async backend operation even though
the delay is currently a `setTimeout` rather than a network round-trip.
