import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { catchError, finalize, map, Observable, of } from 'rxjs';
import { environment } from '../../../environments/environment';
import { PlatformUser } from '../models/platform-user.model';

@Injectable({ providedIn: 'root' })
export class UserAdminService {
  private readonly apiUrl = environment.apiUrl;

  private readonly users = signal<PlatformUser[]>([]);
  private readonly loading = signal(false);
  private readonly error = signal<string | null>(null);

  readonly users$ = this.users.asReadonly();
  readonly loading$ = this.loading.asReadonly();
  readonly error$ = this.error.asReadonly();

  constructor(private http: HttpClient) {}

  load(): Observable<void> {
    this.loading.set(true);
    this.error.set(null);
    return this.http.get<PlatformUser[]>(`${this.apiUrl}/admin/users`).pipe(
      map((rows) => {
        this.users.set(rows);
      }),
      catchError(() => {
        this.error.set('Could not reach the server. Check that the backend is running and try again.');
        return of(undefined);
      }),
      finalize(() => this.loading.set(false)),
    );
  }

  invite(email: string, name: string): Observable<{ ok: true } | { ok: false; message: string }> {
    return this.http.post<PlatformUser>(`${this.apiUrl}/admin/users/invite`, { email, name }).pipe(
      map((row) => {
        this.users.update((list) => [row, ...list]);
        return { ok: true as const };
      }),
      catchError((err) => {
        const message = err?.error?.detail ?? 'Unable to invite this user right now.';
        return of({ ok: false as const, message: String(message) });
      }),
    );
  }

  deactivate(id: string): Observable<boolean> {
    return this.http.delete(`${this.apiUrl}/admin/users/${id}`).pipe(
      map(() => {
        this.users.update((list) => list.map((u) => (u.id === id ? { ...u, status: 'deactivated' as const } : u)));
        return true;
      }),
      catchError(() => of(false)),
    );
  }
}
