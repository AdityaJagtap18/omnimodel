import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { catchError, finalize, map, Observable, of } from 'rxjs';
import { environment } from '../../../environments/environment';
import { DocumentDetail, DocumentInfo } from '../models/document.model';

@Injectable({ providedIn: 'root' })
export class DocumentService {
  private readonly apiUrl = environment.apiUrl;

  private readonly documents = signal<DocumentInfo[]>([]);
  private readonly loading = signal(false);
  private readonly error = signal<string | null>(null);

  readonly documents$ = this.documents.asReadonly();
  readonly loading$ = this.loading.asReadonly();
  readonly error$ = this.error.asReadonly();

  constructor(private http: HttpClient) {}

  load(): Observable<void> {
    this.loading.set(true);
    this.error.set(null);
    return this.http.get<DocumentInfo[]>(`${this.apiUrl}/documents`).pipe(
      map((rows) => {
        this.documents.set(rows);
      }),
      catchError(() => {
        this.error.set('Could not reach the server. Check that the backend is running and try again.');
        return of(undefined);
      }),
      finalize(() => this.loading.set(false)),
    );
  }

  getDetail(id: string): Observable<DocumentDetail | null> {
    return this.http.get<DocumentDetail>(`${this.apiUrl}/documents/${id}`).pipe(catchError(() => of(null)));
  }

  upload(file: File): Observable<{ ok: true } | { ok: false; message: string }> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<DocumentInfo>(`${this.apiUrl}/documents`, form).pipe(
      map((row) => {
        this.documents.update((list) => [row, ...list]);
        return { ok: true as const };
      }),
      catchError((err) => {
        const message = err?.error?.detail?.detail ?? err?.error?.detail ?? 'Upload failed.';
        return of({ ok: false as const, message: String(message) });
      }),
    );
  }

  delete(id: string): Observable<boolean> {
    return this.http.delete(`${this.apiUrl}/documents/${id}`).pipe(
      map(() => {
        this.documents.update((list) => list.filter((d) => d.id !== id));
        return true;
      }),
      catchError(() => of(false)),
    );
  }
}
