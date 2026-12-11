# 4. API Specification

Base path: `/api/v1`. All responses use `camelCase` JSON (via a shared `CamelModel` Pydantic base) so
every schema below is drop-in compatible with the existing TS interface named in parentheses.

## 4.1 Shared envelopes

```python
class ErrorResponse(CamelModel):
    detail: str
    code: str              # machine-readable, e.g. "dataset_not_found", "vram_insufficient"

class Page(CamelModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int

class JobRef(CamelModel):
    jobId: str
    status: Literal["queued", "running", "completed", "failed", "cancelled"]
```

Every endpoint that fails returns `ErrorResponse` with the matching HTTP status (`401`, `403`, `404`,
`409`, `422`, `500`). This is the one piece of genuinely new frontend surface area (§1.7): a small shared
`ErrorBannerComponent` (or reuse of the existing `dt-empty-state` in an "error" visual variant) is added
to each HTTP-backed service's consuming screens so a failed request has somewhere to render, instead of
silently doing nothing the way a mock method — which cannot fail — never had to handle.

## 4.2 Auth

| Method | Path | Auth | Request | Response |
|---|---|---|---|---|
| POST | `/auth/login` | none | `{email, password}` | `{accessToken, tokenType, user: AppUser}` + sets refresh cookie |
| POST | `/auth/refresh` | refresh cookie | — | `{accessToken}` |
| POST | `/auth/logout` | access token | — | `204` |
| GET | `/auth/me` | access token | — | `AppUser` |

## 4.3 Models

| Method | Path | Auth | Authz | Request | Response |
|---|---|---|---|---|---|
| GET | `/models/base` | yes | any | — | `BaseModelInfo[]` |
| GET | `/models/base/{id}` | yes | any | — | `BaseModelInfo` |
| POST | `/models/base` | yes | admin | `{sourceRef, source}` | `202` + `JobRef` |
| GET | `/models/trained` | yes | any | — | `TrainedModelInfo[]` |
| GET | `/models/trained/{id}` | yes | any | — | `TrainedModelInfo` |
| GET | `/models/options` | yes | any | — | `ModelOption[]` |

## 4.4 Datasets (admin only)

| Method | Path | Auth | Request | Response |
|---|---|---|---|---|
| GET | `/datasets` | yes | query `?type=&page=&pageSize=` | `Page<DatasetInfo>` |
| GET | `/datasets/{id}` | yes | — | `DatasetInfo` |
| POST | `/datasets` | yes | `multipart/form-data {file, name, type}` | `202` + `DatasetInfo` (`validationStatus: "processing"`) |
| DELETE | `/datasets/{id}` | yes | — | `204` or `409` if referenced by a non-terminal experiment |

## 4.5 Fine-tuning / Experiments (admin only)

| Method | Path | Auth | Request | Response |
|---|---|---|---|---|
| GET | `/finetuning/methods` | yes | — | `FineTuningMethodDescriptor[]` |
| GET | `/experiments` | yes | query `?status=&baseModel=&method=&dataset=&page=&pageSize=` | `Page<TrainingExperiment>` |
| GET | `/experiments/{id}` | yes | — | `TrainingExperiment` |
| GET | `/experiments/{id}/logs` | yes | query `?since=` | `TrainingLogLine[]` |
| POST | `/experiments` | yes | `ExperimentDraft` (see §2.3) | `202` + `TrainingExperiment` (`status: "queued"`) |
| POST | `/experiments/{id}/cancel` | yes | — | `TrainingExperiment` (`status: "cancelled"`) |
| POST | `/experiments/estimate` | yes | `ExperimentDraft` (minus name/description) | `ResourceEstimate` — used by the wizard's live "Resources" step, computed synchronously from static per-method/per-model VRAM tables (§07), never by actually allocating GPU memory |

## 4.6 Conversations, comparisons, documents

| Method | Path | Auth | Authz | Request | Response |
|---|---|---|---|---|---|
| GET | `/conversations` | yes | owner | — | `Conversation[]` (no `messages`) |
| GET | `/conversations/{id}` | yes | owner | — | `Conversation` (with `messages`) |
| POST | `/conversations` | yes | owner | `{}` | `201` `Conversation` |
| POST | `/conversations/{id}/messages` | yes | owner | `{content, documentId?}` | `202` + the user `ChatMessage` immediately; assistant reply arrives on next `GET` |
| POST | `/comparisons` | yes | any | `{prompt, documentId?, baseModelId, trainedModelId}` | `202` + `JobRef`; frontend polls `GET /comparisons/{jobId}` → `{base: CompareResult, trained: CompareResult}` once `completed` |
| GET | `/documents` | yes | owner | — | `DocumentRef[]` |
| POST | `/documents` | yes | owner | `multipart/form-data {file}` | `202` + `DocumentRef` (`status: "processing"`) |
| DELETE | `/documents/{id}` | yes | owner | — | `204` |

## 4.7 Observability, deployments, dashboard (admin only)

| Method | Path | Auth | Request | Response |
|---|---|---|---|---|
| GET | `/observability/snapshot` | yes | query `?experimentId=` | `ObservabilitySnapshot` |
| GET | `/deployments` | yes | — | `Deployment[]` |
| POST | `/deployments` | yes | `{trainedModelId, environment}` | `201` `Deployment` |
| POST | `/deployments/{id}/rollback` | yes | — | `202` + `JobRef` → `Deployment` once done |
| GET | `/dashboard/overview` | yes | — | `OverviewStats` |

## 4.8 Users, settings (admin only), jobs (shared)

| Method | Path | Auth | Request | Response |
|---|---|---|---|---|
| GET | `/users` | yes | — | `PlatformUser[]` (promoted from `UsersComponent`'s local interface) |
| POST | `/users/invite` | yes | `{email}` | `201` `PlatformUser` |
| DELETE | `/users/{id}` | yes | — | `204` |
| GET | `/settings` | yes | — | `PlatformSettings` |
| PUT | `/settings` | yes | `PlatformSettings` | `PlatformSettings` |
| GET | `/jobs/{id}` | yes | — | `{id, kind, status, progressPct, result?, error?}` — generic poll target every async `202` response points at |

## 4.9 Request/response schema notes

- **`ExperimentDraft` (request body for `POST /experiments`)** is reused verbatim from
  `finetuning.model.ts` (see §2.3) — `hyperparameters` is a nested object whose optional
  `loraRank/loraAlpha/loraDropout/quantizationBits` fields are validated server-side as **required when
  `adaptationMethod` is `lora`/`qlora`/`dora`/`rslora`, forbidden when `full`** (a `422` with a field-level
  message if violated), mirroring what the wizard's step-2 form already enforces client-side.
- **`FineTuningMethodDescriptor.implemented`** is computed server-side from a Python registry (§07), not
  stored as a boolean column that could drift — the instant a method's runner is actually registered,
  this flips to `true` with no migration needed.
- **`previewRows` on `DatasetInfo`** is capped at 20 rows server-side regardless of dataset size, matching
  what the detail modal renders; the full dataset file is never sent to the browser.
- **`ChatMessage.content` for extraction-style replies** stays a JSON *string* (not a parsed object) in
  the response, exactly as the mock already does (`contentFormat: 'json'` tells the frontend to
  pretty-print it) — the frontend's syntax-highlighted JSON block renders a string either way, so the
  backend doesn't need to change `contentFormat`'s meaning.
