import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, computed, signal } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, map, Observable, of, switchMap, tap } from 'rxjs';
import { environment } from '../../../environments/environment';
import { AppUser, UserRole } from '../models/user.model';
import { ModelRegistryService } from './model-registry.service';

interface BackendUser {
  id: string;
  email: string;
  name: string;
  role: UserRole;
}

interface AccessTokenResponse {
  accessToken: string;
}

interface LoginResponse extends AccessTokenResponse {
  tokenType: string;
  user: BackendUser;
}

export type LoginResult = { ok: true } | { ok: false; message: string };

function readCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

function csrfHeaders(): Record<string, string> {
  const csrfToken = readCookie('csrf_token');
  return csrfToken ? { 'X-CSRF-Token': csrfToken } : {};
}

function toAppUser(user: BackendUser): AppUser {
  return {
    id: user.id,
    name: user.name,
    email: user.email,
    role: user.role,
    workspace: user.role === 'admin' ? 'Admin Workspace' : 'User Workspace',
    avatarInitials: (user.name || user.email).slice(0, 2).toUpperCase(),
  };
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  readonly apiUrl = environment.apiUrl;

  private readonly currentUser = signal<AppUser | null>(null);
  private readonly token = signal<string | null>(null);
  private readonly sessionReady = signal(false);

  readonly currentUser$ = this.currentUser.asReadonly();
  readonly isAuthenticated = computed(() => this.currentUser() !== null);
  readonly role = computed<UserRole | null>(() => this.currentUser()?.role ?? null);
  /** True once the one-shot startup silent-refresh attempt has resolved (success or failure). */
  readonly ready = this.sessionReady.asReadonly();

  constructor(
    private http: HttpClient,
    private router: Router,
    private modelRegistry: ModelRegistryService,
  ) {}

  accessToken(): string | null {
    return this.token();
  }

  /** Called once by the app initializer before the router activates any guarded route. */
  initializeSession(): Observable<void> {
    return this.silentRefresh().pipe(
      map(() => undefined),
      tap(() => this.sessionReady.set(true)),
    );
  }

  login(email: string, password: string): Observable<LoginResult> {
    return this.http.post<LoginResponse>(`${this.apiUrl}/auth/login`, { email, password }, { withCredentials: true }).pipe(
      tap((res) => {
        this.token.set(res.accessToken);
        this.currentUser.set(toAppUser(res.user));
      }),
      // Wait for the model registry to load before the caller navigates, so the first
      // screen the user lands on doesn't render against an empty, not-yet-fetched registry.
      switchMap((res) => this.modelRegistry.initialize().pipe(map(() => res))),
      map((): LoginResult => ({ ok: true })),
      catchError((error: unknown) => {
        const message =
          error instanceof HttpErrorResponse && error.status === 401
            ? 'Incorrect email or password.'
            : 'Unable to sign in right now. Please try again.';
        return of<LoginResult>({ ok: false, message });
      }),
    );
  }

  /** Attempts one token refresh via the httpOnly refresh cookie, then repopulates /me. Never throws. */
  silentRefresh(): Observable<string | null> {
    return this.http
      .post<AccessTokenResponse>(`${this.apiUrl}/auth/refresh`, {}, { withCredentials: true, headers: csrfHeaders() })
      .pipe(
        switchMap((res) => this.fetchMe(res.accessToken)),
        catchError(() => {
          this.token.set(null);
          this.currentUser.set(null);
          return of(null);
        }),
      );
  }

  logout(): void {
    this.http.post(`${this.apiUrl}/auth/logout`, {}, { withCredentials: true, headers: csrfHeaders() }).subscribe({
      complete: () => this.finishLogout(),
      error: () => this.finishLogout(),
    });
  }

  private fetchMe(accessToken: string): Observable<string> {
    return this.http
      .get<BackendUser>(`${this.apiUrl}/auth/me`, { headers: { Authorization: `Bearer ${accessToken}` } })
      .pipe(
        tap((user) => {
          this.token.set(accessToken);
          this.currentUser.set(toAppUser(user));
        }),
        // Load the model registry before the app initializer resolves, for the same reason as login().
        switchMap(() => this.modelRegistry.initialize()),
        map(() => accessToken),
      );
  }

  private finishLogout(): void {
    this.token.set(null);
    this.currentUser.set(null);
    this.router.navigate(['/login']);
  }
}
