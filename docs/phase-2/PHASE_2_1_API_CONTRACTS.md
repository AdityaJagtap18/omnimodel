# Phase 2.1 — API Contracts

Base path `/api/v1`. All JSON is camelCase (Pydantic `CamelModel`, `alias_generator=to_camel`). Every
error response is `{"detail": string, "code": string}`. This document covers only what is actually
implemented in Phase 2.1 (19 endpoints) — see `docs/backend/04-api-specification.md` for the full,
longer-term contract and `docs/phase-2/PHASE_2_1_IMPLEMENTATION_PLAN.md §2` for what's deferred.

## Auth

| Method | Path | Auth | Role | Request | Response | Errors |
|---|---|---|---|---|---|---|
| POST | `/auth/register` | none | — | `{email, password, name}` | `201` `{accessToken, tokenType, user}` + sets `refresh_token`/`csrf_token` cookies | `409 duplicate_email`, `422` validation |
| POST | `/auth/login` | none | — | `{email, password}` | `200` `{accessToken, tokenType, user}` + cookies | `401 invalid_email_or_password` |
| POST | `/auth/refresh` | refresh cookie + CSRF header | — | — | `200` `{accessToken}` + rotated cookies | `401 no_refresh_token_presented`, `401 refresh_token_invalid_or_reused`, `403 missing_or_invalid_csrf_token` |
| POST | `/auth/logout` | refresh cookie (if present) + CSRF header | — | — | `204` | `403 missing_or_invalid_csrf_token` (only if a cookie is present but CSRF fails) |
| GET | `/auth/me` | Bearer access token | any | — | `200` `AppUser` | `401 not_authenticated`, `401 token_expired`, `401 token_invalid`, `401 account_inactive` |

**Ownership/authz rule**: `require_admin` and `get_current_user` re-read the user's `role`/`status` from
the DB on **every** request — a demoted/deactivated user's still-valid access token stops working
immediately, not after its 15-minute expiry (`docs/backend/06-security-design.md §6.7`).

## Models

| Method | Path | Auth | Role | Request | Response | Errors |
|---|---|---|---|---|---|---|
| GET | `/models/base` | yes | any | — | `200` `BaseModelInfo[]` | — |
| GET | `/models/base/{id}` | yes | any | — | `200` `BaseModelInfo` | `404 base_model_not_found` |
| POST | `/models/base` | yes | **admin** | `{sourceRef, source, name?, family?, parameterCount?, contextWindow?}` | `202` `{jobId, status: "queued"}` | `403`, `422` |
| GET | `/models/trained` | yes | any | — | `200` `TrainedModelInfo[]` | — |
| GET | `/models/trained/{id}` | yes | any | — | `200` `TrainedModelInfo` | `404 trained_model_not_found` |
| PUT | `/models/trained/{id}` | yes | **admin** | `{name?, status?}` | `200` `TrainedModelInfo` | `404`, `403` |
| DELETE | `/models/trained/{id}` | yes | **admin** | — | `204` | `404`, `403` |
| GET | `/models/options` | yes | any | — | `200` `ModelOption[]` | — |

`POST /models/base`'s job body is a Phase 2.1 **stub**: it writes the `base_models` row synchronously
inside the worker function and marks itself `completed`, with no real Hugging Face Hub probing. The
`202`/poll contract is real and will not change when the real HF-metadata-fetch worker replaces the stub
body in Phase 2.2.

## Datasets (admin only)

| Method | Path | Auth | Request | Response | Errors |
|---|---|---|---|---|---|
| GET | `/datasets` | yes (admin) | — | `200` `DatasetInfo[]` | `403` |
| GET | `/datasets/{id}` | yes (admin) | — | `200` `DatasetInfo` | `404 dataset_not_found` |
| POST | `/datasets` | yes (admin) | `multipart/form-data {file, name, type}` | `202` `DatasetInfo` (`validationStatus: "processing"`) | `422 empty_file`/`file_too_large`/`unsupported_file_type`/`unsafe_filename`, `409` duplicate upload |
| DELETE | `/datasets/{id}` | yes (admin) | — | `204` | `404` |

Allowed dataset extensions: `jsonl`, `csv`, `json`. Max size: `MAX_DATASET_UPLOAD_BYTES` (default 500MB).
Delete marks the row deleted and inserts a `file_tombstones` row in the same transaction — the physical
file is removed later, asynchronously, by the cleanup sweep (`docs/backend/05-job-execution-and-state-machine.md §5.12`).

## Documents (owner-scoped)

| Method | Path | Auth | Request | Response | Errors |
|---|---|---|---|---|---|
| GET | `/documents` | yes | — | `200` `DocumentRef[]` (owner's own only) | — |
| POST | `/documents` | yes | `multipart/form-data {file}` | `202` `DocumentRef` (`status: "uploaded"`) | `422`, `409` |
| DELETE | `/documents/{id}` | yes | — | `204` | `404` (returned for someone else's document too — never `403`, to avoid confirming the id exists) |

Allowed document extensions: `pdf`, `docx`, `txt`. Max size: `MAX_DOCUMENT_UPLOAD_BYTES` (default 25MB).

## Jobs (shared poll target)

| Method | Path | Auth | Response | Errors |
|---|---|---|---|---|
| GET | `/jobs/{id}` | yes | `200` `{id, kind, status, progressPct, result?, error?, createdAt}` | `404 job_not_found` |

## Health

| Method | Path | Auth | Response |
|---|---|---|---|
| GET | `/health` | none | `200` `{status: "ok"}` |
