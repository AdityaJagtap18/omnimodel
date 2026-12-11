import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { catchError, finalize, map, Observable, of } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface PlatformSettings {
  platformName: string;
  mlflowTrackingUrl: string;
  gpuAccelerationEnabled: boolean;
}

@Injectable({ providedIn: 'root' })
export class PlatformSettingsService {
  private readonly apiUrl = environment.apiUrl;

  private readonly settings = signal<PlatformSettings | null>(null);
  private readonly loading = signal(false);
  private readonly error = signal<string | null>(null);

  readonly settings$ = this.settings.asReadonly();
  readonly loading$ = this.loading.asReadonly();
  readonly error$ = this.error.asReadonly();

  constructor(private http: HttpClient) {}

  load(): Observable<void> {
    this.loading.set(true);
    this.error.set(null);
    return this.http.get<PlatformSettings>(`${this.apiUrl}/admin/settings`).pipe(
      map((row) => {
        this.settings.set(row);
      }),
      catchError(() => {
        this.error.set('Could not reach the server. Check that the backend is running and try again.');
        return of(undefined);
      }),
      finalize(() => this.loading.set(false)),
    );
  }

  save(payload: PlatformSettings): Observable<{ ok: true } | { ok: false; message: string }> {
    return this.http.put<PlatformSettings>(`${this.apiUrl}/admin/settings`, payload).pipe(
      map((row) => {
        this.settings.set(row);
        return { ok: true as const };
      }),
      catchError((err) => of({ ok: false as const, message: err?.error?.detail ?? 'Unable to save settings right now.' })),
    );
  }
}
