import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { catchError, forkJoin, interval, last, map, Observable, of, switchMap, take, takeWhile } from 'rxjs';
import { environment } from '../../../environments/environment';
import { BaseModelInfo, ModelOption, TrainedModelInfo } from '../models/model.model';

export interface CreateBaseModelRequest {
  sourceRef: string;
  source: 'huggingface' | 'local';
}

interface JobStatusResponse {
  id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  error?: string | null;
}

interface BackendBaseModel {
  id: string;
  name: string;
  family: string;
  parameterCount: string;
  source: 'huggingface' | 'local';
  sourceRef: string;
  contextWindow: number;
  addedAt: string;
}

interface BackendTrainedModel {
  id: string;
  name: string;
  baseModelId: string;
  baseModelName: string;
  adaptationMethod: 'full' | 'lora' | 'qlora' | 'dora' | 'rslora';
  objective: 'sft' | 'dpo' | 'orpo' | 'distillation' | 'text-generation' | 'classification';
  sizeOnDisk: string | null;
  evalF1: number | null;
  status: 'deployed' | 'ready' | 'retired' | 'failed';
  experimentId: string | null;
  createdAt: string;
  version: string;
}

/** Display label combining the two backend-distinct concepts the mock UI showed as one "method". */
function methodLabel(m: BackendTrainedModel): string {
  if (m.adaptationMethod === 'full') {
    return m.objective.toUpperCase();
  }
  const labels: Record<string, string> = { lora: 'LoRA', qlora: 'QLoRA', dora: 'DoRA', rslora: 'RSLoRA' };
  return labels[m.adaptationMethod] ?? m.adaptationMethod;
}

function toBaseModelInfo(m: BackendBaseModel): BaseModelInfo {
  return {
    id: m.id,
    name: m.name,
    family: m.family,
    parameterCount: m.parameterCount,
    // Quantization tracking is not yet stored by the Phase 2.1 model registry foundation.
    quantization: 'N/A',
    source: m.source,
    sourceRef: m.sourceRef,
    contextWindow: m.contextWindow,
    addedAt: m.addedAt.slice(0, 10),
  };
}

function toTrainedModelInfo(m: BackendTrainedModel): TrainedModelInfo {
  return {
    id: m.id,
    name: m.name,
    baseModelId: m.baseModelId,
    baseModelName: m.baseModelName,
    method: methodLabel(m),
    sizeOnDisk: m.sizeOnDisk ?? '—',
    evalF1: m.evalF1 ?? 0,
    status: m.status,
    experimentId: m.experimentId ?? '',
    createdAt: m.createdAt,
    version: m.version,
    // Version history tracking (model_versions table) is deferred past Phase 2.1; show the
    // one real version that exists rather than fabricating prior entries.
    versionHistory: [{ version: m.version, createdAt: m.createdAt, note: 'Current version', status: m.status }],
  };
}

@Injectable({ providedIn: 'root' })
export class ModelRegistryService {
  private readonly apiUrl = environment.apiUrl;

  private readonly baseModels = signal<BaseModelInfo[]>([]);
  private readonly trainedModels = signal<TrainedModelInfo[]>([]);

  readonly baseModels$ = this.baseModels.asReadonly();
  readonly trainedModels$ = this.trainedModels.asReadonly();

  constructor(private http: HttpClient) {}

  /** Called once by the app initializer so every screen reads already-loaded data. */
  initialize(): Observable<void> {
    return forkJoin({
      base: this.http.get<BackendBaseModel[]>(`${this.apiUrl}/models/base`),
      trained: this.http.get<BackendTrainedModel[]>(`${this.apiUrl}/models/trained`),
    }).pipe(
      map(({ base, trained }) => {
        this.baseModels.set(base.map(toBaseModelInfo));
        this.trainedModels.set(trained.map(toTrainedModelInfo));
      }),
      catchError(() => {
        // Leave registries empty rather than block the app; screens show an empty state.
        return of(undefined);
      }),
    );
  }

  getBaseModels(): BaseModelInfo[] {
    return this.baseModels();
  }

  getTrainedModels(): TrainedModelInfo[] {
    return this.trainedModels();
  }

  getBaseModelById(id: string): BaseModelInfo | undefined {
    return this.baseModels().find((m) => m.id === id);
  }

  getChatModelOptions(): ModelOption[] {
    const base = this.baseModels().slice(0, 4).map((m) => ({ id: m.id, label: m.name, kind: 'base' as const, sublabel: 'Untrained' }));
    const trained = this.trainedModels().map((m) => ({ id: m.id, label: m.name, kind: 'trained' as const, sublabel: `${m.method} · Trained` }));
    return [...trained, ...base];
  }

  getDeployedCount(): number {
    return this.trainedModels().filter((m) => m.status === 'deployed').length;
  }

  /**
   * Submits a base-model registration job and waits for it to finish (the Phase 2.1 worker body
   * is a stub that completes almost immediately — see docs/phase-2/PHASE_2_1_API_CONTRACTS.md).
   * Refreshes the registry on success so the new row appears without a manual page reload.
   */
  registerBaseModel(payload: CreateBaseModelRequest): Observable<{ ok: true } | { ok: false; message: string }> {
    return this.http.post<{ jobId: string }>(`${this.apiUrl}/models/base`, payload).pipe(
      switchMap((res) => this.pollJob(res.jobId)),
      switchMap((job) => {
        if (job.status === 'failed') {
          return of({ ok: false as const, message: job.error ?? 'Model registration failed.' });
        }
        return this.initialize().pipe(map(() => ({ ok: true as const })));
      }),
      catchError(() => of({ ok: false as const, message: 'Unable to register the model right now.' })),
    );
  }

  /** Pointer-swap deploy: the backend demotes whichever model was previously deployed. */
  deploy(trainedModelId: string): Observable<{ ok: true } | { ok: false; message: string }> {
    return this.http.post<BackendTrainedModel>(`${this.apiUrl}/models/trained/${trainedModelId}/deploy`, {}).pipe(
      switchMap(() => this.initialize().pipe(map(() => ({ ok: true as const })))),
      catchError((err) => of({ ok: false as const, message: err?.error?.detail ?? 'Unable to deploy this model right now.' })),
    );
  }

  /** Reverts to whichever model was deployed immediately before the current one. */
  rollbackDeployment(): Observable<{ ok: true } | { ok: false; message: string }> {
    return this.http.post<BackendTrainedModel>(`${this.apiUrl}/models/deployments/rollback`, {}).pipe(
      switchMap(() => this.initialize().pipe(map(() => ({ ok: true as const })))),
      catchError((err) => of({ ok: false as const, message: err?.error?.detail ?? 'Nothing to roll back to.' })),
    );
  }

  private pollJob(jobId: string): Observable<JobStatusResponse> {
    return interval(400).pipe(
      switchMap(() => this.http.get<JobStatusResponse>(`${this.apiUrl}/jobs/${jobId}`)),
      takeWhile((job) => job.status === 'queued' || job.status === 'running', true),
      take(25), // ~10s ceiling so a stuck job can't hang the UI forever
      last(),
    );
  }
}
