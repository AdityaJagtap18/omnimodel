import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, switchMap, throwError } from 'rxjs';
import { AuthService } from './auth.service';

/**
 * Attaches the bearer access token to API requests and, on a single 401, attempts one
 * silent refresh (via the httpOnly refresh cookie) before retrying the original request once.
 * docs/backend/06-security-design.md §6.6 — never loops: a second 401 after refresh propagates.
 */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const isAuthApi = req.url.startsWith(auth.apiUrl);
  if (!isAuthApi) {
    return next(req);
  }

  const accessToken = auth.accessToken();
  const authedReq = accessToken ? req.clone({ setHeaders: { Authorization: `Bearer ${accessToken}` } }) : req;

  return next(authedReq).pipe(
    catchError((error: unknown) => {
      const isUnauthorized = error instanceof HttpErrorResponse && error.status === 401;
      const isRefreshCall = req.url.endsWith('/auth/refresh');
      if (!isUnauthorized || isRefreshCall) {
        return throwError(() => error);
      }
      return auth.silentRefresh().pipe(
        switchMap((refreshedToken) => {
          if (!refreshedToken) {
            return throwError(() => error);
          }
          const retried = req.clone({ setHeaders: { Authorization: `Bearer ${refreshedToken}` } });
          return next(retried);
        }),
      );
    }),
  );
};
