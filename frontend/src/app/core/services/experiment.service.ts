import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { catchError, map, Observable, of, tap } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  AdaptationMethod,
  ExperimentDraft,
  FineTuningMethodDescriptor,
  ResourceEstimate,
  TrainingExperiment,
} from '../models/finetuning.model';

@Injectable({ providedIn: 'root' })
export class ExperimentService {
  private readonly apiUrl = environment.apiUrl;
  private readonly experiments = signal<TrainingExperiment[]>([]);
  readonly experiments$ = this.experiments.asReadonly();

  constructor(private http: HttpClient) {}

  estimateResources(
    baseModelId: string,
    adaptationMethod: AdaptationMethod,
    datasetId: string | undefined,
    epochs: number,
  ): Observable<{ ok: true; estimate: ResourceEstimate } | { ok: false; message: string }> {
    return this.http
      .post<ResourceEstimate>(`${this.apiUrl}/experiments/estimate`, {
        baseModelId,
        adaptationMethod,
        datasetId,
        epochs,
      })
      .pipe(
        map((estimate) => ({ ok: true as const, estimate })),
        catchError((err) =>
          of({ ok: false as const, message: err?.error?.detail ?? 'Unable to estimate resources right now.' }),
        ),
      );
  }

  load(): Observable<TrainingExperiment[]> {
    return this.http
      .get<TrainingExperiment[]>(`${this.apiUrl}/experiments`)
      .pipe(tap((list) => this.experiments.set(list)));
  }

  getAll(): TrainingExperiment[] {
    return this.experiments();
  }

  getById(id: string): Observable<TrainingExperiment> {
    return this.http.get<TrainingExperiment>(`${this.apiUrl}/experiments/${id}`);
  }

  getMethods(): Observable<FineTuningMethodDescriptor[]> {
    return this.http.get<FineTuningMethodDescriptor[]>(`${this.apiUrl}/finetuning/methods`);
  }

  getRunning(): TrainingExperiment[] {
    return this.experiments().filter((e) => e.status === 'running');
  }

  launch(draft: ExperimentDraft): Observable<{ ok: true; experiment: TrainingExperiment } | { ok: false; message: string }> {
    return this.http.post<TrainingExperiment>(`${this.apiUrl}/experiments`, draft).pipe(
      tap((exp) => this.experiments.update((list) => [exp, ...list])),
      map((exp) => ({ ok: true as const, experiment: exp })),
      catchError((err) => {
        const detail = err?.error?.detail;
        const message = typeof detail === 'string' ? detail : detail?.message ?? 'Unable to launch this experiment right now.';
        return of({ ok: false as const, message });
      }),
    );
  }

  cancel(id: string): Observable<TrainingExperiment> {
    return this.http
      .post<TrainingExperiment>(`${this.apiUrl}/experiments/${id}/cancel`, {})
      .pipe(tap((exp) => this.experiments.update((list) => list.map((e) => (e.id === exp.id ? exp : e)))));
  }
}
