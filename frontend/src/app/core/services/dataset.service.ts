import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { catchError, finalize, map, Observable, of } from 'rxjs';
import { environment } from '../../../environments/environment';
import { DatasetInfo } from '../models/dataset.model';

interface BackendDatasetInfo {
  id: string;
  name: string;
  type: string;
  format: string;
  sampleCount: number | null;
  sizeOnDisk: string;
  validationStatus: DatasetInfo['validationStatus'];
  createdAt: string;
}

function toDatasetInfo(d: BackendDatasetInfo): DatasetInfo {
  return {
    id: d.id,
    name: d.name,
    type: d.type,
    sampleCount: d.sampleCount,
    format: d.format,
    sizeOnDisk: d.sizeOnDisk,
    createdAt: d.createdAt.slice(0, 10),
    validationStatus: d.validationStatus,
  };
}

function toUserMessage(): string {
  return 'Could not reach the server. Check that the backend is running and try again.';
}

@Injectable({ providedIn: 'root' })
export class DatasetService {
  private readonly apiUrl = environment.apiUrl;

  private readonly datasets = signal<DatasetInfo[]>([]);
  private readonly loading = signal(false);
  private readonly error = signal<string | null>(null);

  readonly datasets$ = this.datasets.asReadonly();
  readonly loading$ = this.loading.asReadonly();
  readonly error$ = this.error.asReadonly();

  constructor(private http: HttpClient) {}

  load(): Observable<void> {
    this.loading.set(true);
    this.error.set(null);
    return this.http.get<BackendDatasetInfo[]>(`${this.apiUrl}/datasets`).pipe(
      map((rows) => {
        this.datasets.set(rows.map(toDatasetInfo));
      }),
      catchError(() => {
        this.error.set(toUserMessage());
        return of(undefined);
      }),
      finalize(() => this.loading.set(false)),
    );
  }

  getById(id: string): DatasetInfo | undefined {
    return this.datasets().find((d) => d.id === id);
  }

  upload(file: File, name: string, type: string): Observable<{ ok: true } | { ok: false; message: string }> {
    const form = new FormData();
    form.append('file', file);
    form.append('name', name);
    form.append('type', type);
    return this.http.post<BackendDatasetInfo>(`${this.apiUrl}/datasets`, form).pipe(
      map((row) => {
        this.datasets.update((list) => [toDatasetInfo(row), ...list]);
        return { ok: true as const };
      }),
      catchError((err) => {
        const message = err?.error?.detail?.detail ?? err?.error?.detail ?? 'Upload failed.';
        return of({ ok: false as const, message: String(message) });
      }),
    );
  }

  delete(id: string): Observable<boolean> {
    return this.http.delete(`${this.apiUrl}/datasets/${id}`).pipe(
      map(() => {
        this.datasets.update((list) => list.filter((d) => d.id !== id));
        return true;
      }),
      catchError(() => of(false)),
    );
  }
}
