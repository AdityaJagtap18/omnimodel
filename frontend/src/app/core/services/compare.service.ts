import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { catchError, interval, last, map, Observable, of, switchMap, take, takeWhile } from 'rxjs';
import { environment } from '../../../environments/environment';
import { CompareResult } from '../models/chat.model';

interface JobStatusResponse {
  id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  result: { base: CompareResult; trained: CompareResult } | null;
  error: string | null;
}

@Injectable({ providedIn: 'root' })
export class CompareService {
  private readonly apiUrl = environment.apiUrl;

  constructor(private http: HttpClient) {}

  run(
    prompt: string,
    baseModelId: string,
    trainedModelId: string,
  ): Observable<{ ok: true; result: { base: CompareResult; trained: CompareResult } } | { ok: false; message: string }> {
    return this.http
      .post<{ jobId: string }>(`${this.apiUrl}/compare`, { prompt, baseModelId, trainedModelId })
      .pipe(
        switchMap((res) => this.pollJob(res.jobId)),
        map((job) => {
          if (job.status === 'failed' || !job.result) {
            return { ok: false as const, message: job.error ?? 'Inference failed.' };
          }
          return { ok: true as const, result: job.result };
        }),
        catchError((err) => of({ ok: false as const, message: err?.error?.detail ?? 'Unable to reach the server.' })),
      );
  }

  private pollJob(jobId: string): Observable<JobStatusResponse> {
    return interval(1200).pipe(
      switchMap(() => this.http.get<JobStatusResponse>(`${this.apiUrl}/jobs/${jobId}`)),
      takeWhile((job) => job.status === 'queued' || job.status === 'running', true),
      take(60),
      last(),
    );
  }
}
