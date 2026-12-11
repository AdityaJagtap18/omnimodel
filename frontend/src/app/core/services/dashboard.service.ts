import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { catchError, finalize, map, Observable, of } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface RecentExperiment {
  displayId: string;
  name: string;
  adaptationMethod: string;
  status: string;
  finalTrainLoss: number | null;
  createdAt: string;
}

export interface DashboardOverview {
  registeredModels: number;
  datasets: number;
  trainingJobsRunning: number;
  deployedModels: number;
  recentExperiments: RecentExperiment[];
}

const EMPTY_OVERVIEW: DashboardOverview = {
  registeredModels: 0,
  datasets: 0,
  trainingJobsRunning: 0,
  deployedModels: 0,
  recentExperiments: [],
};

export interface RecentInferenceRequest {
  modelId: string;
  latencyMs: number;
  tokenCount: number;
  contentFormat: string;
  createdAt: string;
}

export interface InferenceStats {
  totalRequests: number;
  avgLatencyMs: number | null;
  avgTokenCount: number | null;
  recent: RecentInferenceRequest[];
}

const EMPTY_INFERENCE_STATS: InferenceStats = {
  totalRequests: 0,
  avgLatencyMs: null,
  avgTokenCount: null,
  recent: [],
};

@Injectable({ providedIn: 'root' })
export class DashboardService {
  private readonly apiUrl = environment.apiUrl;

  private readonly overview = signal<DashboardOverview>(EMPTY_OVERVIEW);
  private readonly loading = signal(false);
  private readonly error = signal<string | null>(null);
  private readonly inferenceStats = signal<InferenceStats>(EMPTY_INFERENCE_STATS);

  readonly overview$ = this.overview.asReadonly();
  readonly loading$ = this.loading.asReadonly();
  readonly error$ = this.error.asReadonly();
  readonly inferenceStats$ = this.inferenceStats.asReadonly();

  constructor(private http: HttpClient) {}

  load(): Observable<void> {
    this.loading.set(true);
    this.error.set(null);
    return this.http.get<DashboardOverview>(`${this.apiUrl}/dashboard/overview`).pipe(
      map((data) => {
        this.overview.set(data);
      }),
      catchError(() => {
        this.error.set('Could not reach the server. Check that the backend is running and try again.');
        return of(undefined);
      }),
      finalize(() => this.loading.set(false)),
    );
  }

  loadInferenceStats(): Observable<void> {
    return this.http.get<InferenceStats>(`${this.apiUrl}/dashboard/inference-stats`).pipe(
      map((data) => {
        this.inferenceStats.set(data);
      }),
      catchError(() => of(undefined)),
    );
  }
}
