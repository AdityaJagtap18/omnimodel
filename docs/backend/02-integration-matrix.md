# 2. Frontend/Backend Integration Matrix

> **Revision note (post-review):** §0 below is softened from the original "zero changes, ever" stance.
> The reviewed position is: **prefer** reusing the existing interface, but when the backend's natural
> shape and the frontend's existing shape genuinely diverge, add a thin **adapter function** at the
> service boundary rather than distorting the API response to force-fit the old interface, and rather
> than leaving the mismatch to the component. The adapter lives in the frontend service file (e.g.
> `DatasetService.upload()` maps the API's `DatasetResponse` to the existing `DatasetInfo` the templates
> already render), so the component layer — the thing the brief says must not be redesigned — never
> sees the backend's native shape at all. §0.1 lists where this is actually used.

## 0. Interface compatibility verdict

Every existing TypeScript interface in `core/models/*.ts` can be populated from a real backend response
**without changing a single field** for ten of the twelve resources in this matrix. Where the backend's
natural representation differs (e.g. Postgres `UUID` primary keys vs. the frontend's human-readable
string ids like `EXP-024`, `docutune-invoice-v1`), the default is for the backend's Pydantic response
schema to *produce* the string the frontend already expects (an API-level `display_id` or a formatted
field), rather than asking the frontend to change how it indexes or displays things. This keeps the
"no interface changes without approval" rule satisfied for the common case: nothing here is a change,
only additions (new optional fields where genuinely new capability needs them, called out explicitly
below).

The only field-level additions proposed (both optional, both additive):
- `TrainingExperiment.jobId?: string` — the RQ job id, for the frontend to poll if a future UI wants a
  manual refresh button. Not required for the current UI (which just re-reads `getAll()`).
- `DatasetInfo.uploadJobId?: string` — same reasoning, optional, for a future "check validation status" button.

Neither is required to make the current screens work; both are called out so they aren't a surprise if a
later phase wants cancellable background status polling.

### 0.1 Where an adapter is used instead of forcing the shape

| Resource | Why an adapter, not a forced shape |
|---|---|
| `DocumentsComponent`'s `UploadedDocument` | The backend's `DocumentRef` (shared with Chat) has no `status` field distinct from a processing job; `DocumentService` adapts `{documentRef, job}` → the existing local `UploadedDocument` shape so the component's template is untouched, instead of bolting job-polling fields onto the shared `DocumentRef` interface that Chat also uses and doesn't need them for. |
| `ExperimentsComponent` / `ComparisonComponent` filter dropdowns | The backend returns base models and datasets by UUID + `display_id`; the adapter in `ExperimentService` resolves `display_id` → the human-readable label the filter `<select>` already renders, so the dropdown's option list and the `@for` binding in the template don't change. |
| RAG citations on chat replies (see [10-document-intelligence-and-rag.md](10-document-intelligence-and-rag.md)) | The backend's retrieval result is a list of `{chunkId, documentId, score, text}` objects; `ChatService` adapts this into a short citation list attached to the existing `ChatMessage` via one new optional field (`citations?: {documentName: string, snippet: string}[]`) rather than exposing chunk ids/scores to the component. |

Everywhere else in this matrix, the backend schema is shaped to match the existing interface directly —
these three are the exceptions, and they stay exceptions: a new field on an existing interface is always
preferred to a parallel "v2" interface or a second data path.

## 1. `ModelRegistryService`

| | |
|---|---|
| **Existing methods** | `getBaseModels()`, `getTrainedModels()`, `getBaseModelById(id)`, `getChatModelOptions()`, `getDeployedCount()` |
| **Existing interfaces used** | `BaseModelInfo`, `TrainedModelInfo`, `ModelVersionEntry`, `ModelOption` |
| **Consuming components** | `ModelsComponent` (`/admin/models`), `FinetuningComponent` (`/admin/finetuning`), `ChatComponent`, `CompareComponent`, `ComparisonComponent` |

| Method | Endpoint | HTTP | Request | Response | Auth | Authz | Sync/Async |
|---|---|---|---|---|---|---|---|
| `getBaseModels()` | `GET /api/v1/models/base` | GET | — (query: none) | `BaseModelInfo[]` | Required (any role) | Any authenticated user | Sync |
| `getTrainedModels()` | `GET /api/v1/models/trained` | GET | — | `TrainedModelInfo[]` | Required | Any authenticated user | Sync |
| `getBaseModelById(id)` | `GET /api/v1/models/base/{id}` | GET | path `id` | `BaseModelInfo` or 404 | Required | Any authenticated user | Sync |
| `getChatModelOptions()` | `GET /api/v1/models/options` | GET | — | `ModelOption[]` (server merges base+trained, same shape as today's client-side merge in the service) | Required | Any authenticated user | Sync |
| `getDeployedCount()` | *(folded into `GET /api/v1/dashboard/overview`, see DeploymentService)* | — | — | — | — | — | — |
| *(new, admin-only)* | `POST /api/v1/models/base` ("Add Model" modal, currently UI-only) | POST | `{ "source_ref": str, "source": "huggingface"\|"local" }` | `BaseModelInfo` (201) | Required | **Admin only** | **Async** — validating a HF model id / probing a local path happens in a worker; endpoint returns `202 Accepted` + `job_id`, frontend polls `GET /api/v1/jobs/{job_id}` |

## 2. `DatasetService`

| | |
|---|---|
| **Existing methods** | `getAll()`, `getById(id)`, `upload(name, type, samples)` |
| **Existing interfaces used** | `DatasetInfo`, `DatasetSplit`, `DatasetVersionEntry` |
| **Consuming components** | `DatasetsComponent` (`/admin/datasets`), `FinetuningComponent` |

| Method | Endpoint | HTTP | Request | Response | Auth | Authz | Sync/Async |
|---|---|---|---|---|---|---|---|
| `getAll()` | `GET /api/v1/datasets` | GET | query: `?type=Invoice` (optional, mirrors the UI's filter chips), pagination `?page=&page_size=` | `Page<DatasetInfo>` (see §API spec for the shared pagination envelope; `DatasetsComponent` unwraps `.items` into the same `DatasetInfo[]` the template already expects) | Required | Admin only (Datasets nav is admin-only) | Sync |
| `getById(id)` | `GET /api/v1/datasets/{id}` | GET | path `id` | `DatasetInfo` (incl. `previewRows`, capped server-side at ~20 rows to match what the modal shows) or 404 | Required | Admin only | Sync |
| `upload(name, type, samples)` | `POST /api/v1/datasets` | POST | `multipart/form-data`: `file`, `name`, `type` (the `samples` count is **computed server-side** from the uploaded file, not trusted from the client — this is a real behavior change from the mock, documented here because the mock currently fabricates `samples` from a random number) | `202 Accepted` → `DatasetInfo` with `validationStatus: "processing"`, same shape the mock already returns synchronously | Required | Admin only | **Async** — validation (JSONL schema check, split computation, quality score) runs in an RQ worker; `DatasetService` polls `GET /api/v1/datasets/{id}` (or subscribes via the shared polling helper in §5) until `validationStatus` leaves `processing`, exactly mirroring the existing `setTimeout` transition |
| *(new)* | `DELETE /api/v1/datasets/{id}` | DELETE | path `id` | `204` | Required | Admin only, and only if no `queued`/`running` experiment references it | Sync |

## 3. `ExperimentService`

| | |
|---|---|
| **Existing methods** | `getAll()`, `getById(id)`, `getMethods()`, `getRunning()`, `launch(name, baseModelName, method, datasetName)` |
| **Existing interfaces used** | `TrainingExperiment`, `FineTuningMethodDescriptor`, `TrainingJobStatus` |
| **Consuming components** | `OverviewComponent`, `FinetuningComponent`, `ExperimentsComponent`, `ObservabilityComponent` |

| Method | Endpoint | HTTP | Request | Response | Auth | Authz | Sync/Async |
|---|---|---|---|---|---|---|---|
| `getAll()` | `GET /api/v1/experiments` | GET | query: `?status=&base_model=&method=&dataset=` (mirrors `ExperimentsComponent`'s three filter dropdowns, so filtering can move server-side without a template change), pagination | `Page<TrainingExperiment>` | Required | Admin only | Sync |
| `getById(id)` | `GET /api/v1/experiments/{id}` | GET | path `id` | `TrainingExperiment` or 404 | Required | Admin only | Sync |
| `getMethods()` | `GET /api/v1/finetuning/methods` | GET | — | `FineTuningMethodDescriptor[]` — **server-authoritative** `implemented` flag; this is the single source of truth the brief insists on ("do not claim a technique is implemented merely because it appears in a dropdown") | Required | Admin only | Sync |
| `getRunning()` | `GET /api/v1/experiments?status=running` | GET | — (same endpoint as `getAll`, just a filter) | `Page<TrainingExperiment>` | Required | Admin only | Sync |
| `launch(name, baseModelName, method, datasetName)` | `POST /api/v1/experiments` | POST | `ExperimentLaunchRequest` — see below | `202 Accepted` → `TrainingExperiment` with `status: "queued"` | Required | Admin only | **Async** — enqueues an RQ job; training itself runs in the GPU worker, never in the FastAPI process |
| *(new)* | `POST /api/v1/experiments/{id}/cancel` | POST | path `id` | `TrainingExperiment` with `status: "cancelled"` | Required | Admin only | Async (signals the worker to stop at the next checkpoint boundary) |
| *(new)* | `GET /api/v1/experiments/{id}/logs` (used by Observability "Training Logs" panel) | GET | path `id`, query `?since=` | `TrainingLogLine[]` | Required | Admin only | Sync (polled every few seconds by the frontend while a job is `running`; see §5 of the job-execution doc for why this is polling, not WebSocket, in the first cut) |

`launch()`'s request body is reshaped from four loose strings into the richer `ExperimentDraft` interface
that **already exists** in `finetuning.model.ts` but is currently unused by any component (the
`FinetuningComponent` wizard collects all of `ExperimentDraft`'s fields across its four steps but calls
`ExperimentService.launch()` with only four of them today). Phase 2 widens the call site inside
`FinetuningComponent.launch()` to pass the full `ExperimentDraft` (name, description, baseModelId,
objective, adaptationMethod, taskType, datasetId, hyperparameters) — this is not a new interface, it's
finally using one that was already defined:

```ts
// ExperimentLaunchRequest == ExperimentDraft, already defined in finetuning.model.ts
interface ExperimentDraft {
  name: string; description: string; baseModelId: string; objective: TrainingObjective;
  adaptationMethod: AdaptationMethod; taskType: TaskType; datasetId: string;
  hyperparameters: Hyperparameters;
}
```

## 4. `ChatService`

| | |
|---|---|
| **Existing methods** | `getActiveConversation()`, `selectConversation(id)`, `newConversation()`, `sendMessage(content, document?)`, `runComparison(prompt, baseModel, trainedModel)` |
| **Existing interfaces used** | `Conversation`, `ChatMessage`, `DocumentRef`, `CompareResult` |
| **Consuming components** | `ChatComponent`, `HistoryComponent`, `CompareComponent`, `ComparisonComponent` |

| Method | Endpoint | HTTP | Request | Response | Auth | Authz | Sync/Async |
|---|---|---|---|---|---|---|---|
| *(load on nav)* | `GET /api/v1/conversations` | GET | — | `Conversation[]` (summary form — no `messages`, matching what the sidebar list actually renders) | Required | Owner only (user sees only their own conversations) | Sync |
| `selectConversation(id)` | `GET /api/v1/conversations/{id}` | GET | path `id` | `Conversation` (full, with `messages`) | Required | Owner only | Sync |
| `newConversation()` | `POST /api/v1/conversations` | POST | `{}` (empty body; title defaults to "New conversation" server-side exactly as the mock does) | `Conversation` (201) | Required | Owner | Sync |
| `sendMessage(content, document?)` | `POST /api/v1/conversations/{id}/messages` | POST | `{ "content": str, "document_id"?: str }` — `document_id` references a previously uploaded `DocumentRef.id`, not a re-uploaded file | `202 Accepted` → the user's own `ChatMessage` immediately, then the assistant's `ChatMessage` arrives via polling `GET /api/v1/conversations/{id}` (see below) or SSE in a later phase | Required | Owner | **Async** for the assistant reply (real inference takes longer than a 650ms `setTimeout`; the user's own message write is synchronous) |
| `runComparison(prompt, baseModel, trainedModel)` | `POST /api/v1/comparisons` | POST | `{ "prompt": str, "document_id"?: str, "base_model_id": str, "trained_model_id": str }` | `{ "base": CompareResult, "trained": CompareResult }` — identical shape to today's return value | Required | Any authenticated user (Compare Models is in the user workspace) | **Async**, same polling pattern — base-model and fine-tuned-model inference run as two worker tasks so neither blocks the request thread |
| *(new, backs Documents screen)* | `POST /api/v1/documents` | POST | `multipart/form-data: file` | `202 Accepted` → `DocumentRef & { status: "processing" }` | Required | Owner | Async — PDF/DOCX parsing, chunking, embedding happen in a worker |
| *(new)* | `GET /api/v1/documents` | GET | — | `DocumentRef[]` (+ `status`, `uploadedAt` — additive fields the current `DocumentsComponent`'s local `UploadedDocument` interface already has; this becomes the formal shape once promoted to a real model) | Required | Owner | Sync |
| *(new)* | `DELETE /api/v1/documents/{id}` | DELETE | path `id` | `204` | Required | Owner | Sync |

## 5. `ObservabilityService`

| | |
|---|---|
| **Existing methods** | `getSnapshot()` |
| **Existing interfaces used** | `ObservabilitySnapshot`, `SystemMetricPoint`, `TrainingLogLine` |
| **Consuming components** | `OverviewComponent`, `ObservabilityComponent` |

| Method | Endpoint | HTTP | Request | Response | Auth | Authz | Sync/Async |
|---|---|---|---|---|---|---|---|
| `getSnapshot()` | `GET /api/v1/observability/snapshot` | GET | query `?experiment_id=` (defaults to the most recent running job, matching the Observability page's experiment selector) | `ObservabilitySnapshot` | Required | Admin only | Sync, **but polled every 3–5s by the frontend while a job is running** (see job-execution doc §4) rather than held open as a stream, to keep the first backend cut simple |

When no GPU telemetry source is reachable (`nvidia-smi`/NVML unavailable, or no job running), the endpoint
returns `connection: "unavailable"` with zeroed/empty series — this is the existing
`SystemConnectionState` union already in the model, so the "Model Drift unavailable" and general
"don't fabricate telemetry" rule is enforced by construction, not by convention.

## 6. `DeploymentService`

| | |
|---|---|
| **Existing methods** | `getAll()`, `getOverviewStats()` |
| **Existing interfaces used** | `Deployment`, `OverviewStats` |
| **Consuming components** | `OverviewComponent`, `DeploymentsComponent` |

| Method | Endpoint | HTTP | Request | Response | Auth | Authz | Sync/Async |
|---|---|---|---|---|---|---|---|
| `getAll()` | `GET /api/v1/deployments` | GET | — | `Deployment[]` | Required | Admin only | Sync |
| `getOverviewStats()` | `GET /api/v1/dashboard/overview` | GET | — | `OverviewStats` — server aggregates model/dataset/experiment/deployment counts in one query rather than the frontend computing them from four separate lists | Required | Admin only | Sync |
| *(new)* | `POST /api/v1/deployments/{id}/rollback` (Deployment screen's "Rollback" button) | POST | path `id` | `Deployment` with `health: "healthy"` once rollback completes | Required | Admin only | Async — switches the serving process back to the previous model version |
| *(new)* | `POST /api/v1/deployments` (promote a trained model to a deployment, not yet wired to any button but implied by "Deployed" tab in Model Registry) | POST | `{ "trained_model_id": str, "environment": "staging"\|"production" }` | `Deployment` (201) | Required | Admin only | Async |

## 7. New service boundaries to introduce (additive only)

These three do not exist in `core/services` today (§1.6 of the audit). They are proposed with the exact
same shape as the seven that already exist, so `DocumentsComponent`, `UsersComponent`, and
`SettingsComponent` gain a constructor-injected service instead of a local signal, with no template changes.

| New service | Backs | Endpoints |
|---|---|---|
| `DocumentService` | `DocumentsComponent` | `GET/POST /api/v1/documents`, `DELETE /api/v1/documents/{id}` (same as §4 above — `ChatService` and `DocumentsComponent` share one backend resource, matching how a document uploaded in Chat already shows up conceptually as "a document") |
| `UserAdminService` | `UsersComponent` | `GET /api/v1/users`, `POST /api/v1/users/invite`, `DELETE /api/v1/users/{id}` — all **admin-only**, all backed by the real `users` table the auth system already needs |
| `SettingsService` | `SettingsComponent` | `GET /api/v1/settings`, `PUT /api/v1/settings` — a single-row table (or key/value table) scoped to the whole deployment, admin-only |

## 8. Auth endpoints (no existing service — `AuthService` currently fakes login client-side)

| | Endpoint | HTTP | Request | Response | Auth | Sync/Async |
|---|---|---|---|---|---|---|
| Login | `POST /api/v1/auth/login` | POST | `{ "email": str, "password": str }` | `{ "access_token": str, "token_type": "bearer", "user": AppUser }` | None (public) | Sync |
| Refresh | `POST /api/v1/auth/refresh` | POST | refresh token (httpOnly cookie) | `{ "access_token": str }` | Refresh cookie | Sync |
| Logout | `POST /api/v1/auth/logout` | POST | — | `204`, clears refresh cookie | Access token | Sync |
| Current user | `GET /api/v1/auth/me` | GET | — | `AppUser` | Access token | Sync |

`AppUser` is reused as-is; `AuthService.login()`'s *call site* changes from "inspect the email string
client-side" to "call the endpoint, store the returned token," but its **public method signature,
`isAuthenticated`, and `role` computed signals stay identical**, so the guards and every component that
reads `auth.role()` or `auth.currentUser$()` need zero changes.

## 9. Signal update pattern after an HTTP request

Every service keeps its current public contract — a method call that returns/updates a **signal** the
template reads — per §1.2 of the audit. Internally, each method follows one of three shapes, chosen by
whether the operation is a plain read, a synchronous write, or an async (job-backed) write. These three
shapes are the concrete answer to "how are signals updated after HTTP requests," and every method in
§§1–8 above maps to exactly one of them.

**Shape A — read, populate once.** Used by `getAll()`/`getById()`-style methods.

```ts
private readonly datasets = signal<DatasetInfo[]>([]);
private readonly loading = signal(false);
private readonly error = signal<string | null>(null);
readonly datasets$ = this.datasets.asReadonly();
readonly loading$ = this.loading.asReadonly();
readonly error$ = this.error.asReadonly();

async load(): Promise<void> {
  this.loading.set(true);
  this.error.set(null);
  try {
    const page = await firstValueFrom(this.http.get<Page<DatasetInfo>>('/api/v1/datasets'));
    this.datasets.set(page.items);
  } catch (e) {
    this.error.set(toUserMessage(e));
  } finally {
    this.loading.set(false);
  }
}
```

Components call `.load()` once in `ngOnInit`/a constructor `effect()`, exactly where they previously
read the mock array directly — the only new line in the component is the `load()` call and reading
`loading$()`/`error$()` in the template for the new loading/error states (§10).

**Shape B — synchronous write, optimistic-then-confirmed.** Used by small, fast mutations
(`newConversation()`, `removeUser()`, settings `save()`):

```ts
async newConversation(): Promise<Conversation> {
  const temp = optimisticConversation();              // same shape the mock already fabricated
  this.conversations.update((list) => [temp, ...list]); // optimistic: UI updates immediately
  try {
    const real = await firstValueFrom(this.http.post<Conversation>('/api/v1/conversations', {}));
    this.conversations.update((list) => list.map((c) => (c.id === temp.id ? real : c)));
    return real;
  } catch (e) {
    this.conversations.update((list) => list.filter((c) => c.id !== temp.id)); // roll back
    throw e;
  }
}
```

This reproduces the mock's current "update the signal immediately" feel (no spinner for a near-instant
operation) while staying correct if the request fails.

**Shape C — async, job-backed write.** Used by `DatasetService.upload()`, `ExperimentService.launch()`,
`ChatService.sendMessage()`/`runComparison()`, document upload, deployment rollback — anything with a
worker behind it (§5 of [05-job-execution-and-state-machine.md](05-job-execution-and-state-machine.md)):

```ts
async upload(file: File, name: string, type: DatasetTaskType): Promise<DatasetInfo> {
  const { dataset, jobId } = await firstValueFrom(this.http.post<UploadAccepted>('/api/v1/datasets', formData));
  this.datasets.update((list) => [dataset, ...list]);      // status: "processing", same as today's mock
  this.pollJob(jobId, (updated) =>
    this.datasets.update((list) => list.map((d) => (d.id === dataset.id ? updated : d))),
  );
  return dataset;
}
```

`pollJob` is one shared helper (§10) — the `setTimeout`-based status flip in today's mock
`DatasetService.upload()` is replaced by this helper's polling loop, not reinvented per service.

## 10. Loading, error, retry, and polling behaviour

One shared set of primitives, added to `core/` as `core/http/` (new files, not a change to any existing
service file), used by every Shape-A/B/C method above:

- **`loading` / `error` signals per service**, as shown in Shape A. Every component that calls a
  service method reads these two alongside the data signal. Where a screen has no error-rendering slot
  today (true of all of them, per §1.7 of the audit — no component currently handles a failed request),
  a small `dt-error-banner` shared component is added next to the existing `dt-empty-state`/`dt-loading`,
  rendered with `@if (error(); as message) { <dt-error-banner [message]="message" (retry)="load()" /> }`.
  This is one new shared component, not a redesign of any screen — it occupies the same slot
  `dt-empty-state` already occupies when there's no data, never both at once.
- **Retry**: manual (a "Retry" button on `dt-error-banner` calling the same `load()`/mutation method
  again) for anything triggered by explicit user action (button clicks, form submits). **Automatic**
  retry (max 2 attempts, exponential backoff starting at 500ms) is applied only inside the `HttpClient`
  interceptor, and only for `GET` requests that fail with a transient status (`502`/`503`/`504`, or a
  network error) — never automatically retried: `POST`/`PUT`/`DELETE`, to avoid double-submitting a
  mutation (launching two experiments, sending a chat message twice). A `POST` that needs retry safety is
  made idempotent server-side instead (§5 of the job-execution doc, revised) and retried explicitly by
  the user via the UI, not silently by the client.
- **Polling helper** (`core/http/job-poller.ts`): one function. `pollJob<T>(jobId, intervalMs, onUpdate, { stopWhen })`
  wraps `GET /api/v1/jobs/{jobId}` (or the owning entity's own `GET`, per §5.1's guidance to poll the
  entity endpoint where one exists) in a `setInterval`-equivalent built on `toObservable`/`interval` +
  `takeWhile`, cleaned up automatically via `DestroyRef` when the injecting component is destroyed — so
  navigating away from Observability mid-poll cannot leak a timer, something the mock's raw `setTimeout`
  calls today technically can (a pre-existing minor leak the backend swap also fixes in passing).
  Interval choice follows §5.1 of the job-execution doc (3–5s for training/observability, 2s for dataset
  validation, 1–1.5s for chat/comparison).
- **Session-restoration polling**: `AuthService` does **not** poll; see
  [06-security-design.md §6.6](06-security-design.md#66-session-restoration-after-browser-refresh) for
  the one-shot (not polled) silent-refresh-on-boot flow.
