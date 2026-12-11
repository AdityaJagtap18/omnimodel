import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { catchError, interval, last, map, Observable, of, switchMap, take, takeWhile, tap } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ChatMessage, Conversation } from '../models/chat.model';

interface JobStatusResponse {
  id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  progressPct: number;
  result: Record<string, unknown> | null;
  error: string | null;
  createdAt: string;
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

@Injectable({ providedIn: 'root' })
export class ChatService {
  private readonly apiUrl = environment.apiUrl;

  private readonly conversations = signal<Conversation[]>([]);
  private readonly activeConversationId = signal<string>('');

  readonly conversations$ = this.conversations.asReadonly();
  readonly activeConversationId$ = this.activeConversationId.asReadonly();

  constructor(private http: HttpClient) {}

  load(): Observable<void> {
    return this.http.get<any[]>(`${this.apiUrl}/conversations`).pipe(
      map((rows) => {
        const list = rows.map((r) => ({
          id: r.id,
          title: r.title,
          updatedAt: formatTime(r.updatedAt),
          messageCount: r.messageCount,
          messages: [] as ChatMessage[],
        }));
        this.conversations.set(list);
        if (!this.activeConversationId() && list.length > 0) {
          this.selectConversation(list[0].id);
        }
      }),
      catchError(() => of(undefined)),
    );
  }

  getActiveConversation(): Conversation | undefined {
    return this.conversations().find((c) => c.id === this.activeConversationId());
  }

  selectConversation(id: string): void {
    this.activeConversationId.set(id);
    this.refreshConversation(id).subscribe();
  }

  newConversation(): void {
    this.createConversation().subscribe();
  }

  private createConversation(): Observable<string> {
    return this.http.post<any>(`${this.apiUrl}/conversations`, {}).pipe(
      map((row) => {
        const conv: Conversation = {
          id: row.id,
          title: row.title,
          updatedAt: formatTime(row.updatedAt),
          messageCount: row.messageCount,
          messages: [],
        };
        this.conversations.update((list) => [conv, ...list]);
        this.activeConversationId.set(conv.id);
        return conv.id;
      }),
    );
  }

  private ensureActiveConversation(): Observable<string> {
    const current = this.activeConversationId();
    return current ? of(current) : this.createConversation();
  }

  private refreshConversation(id: string): Observable<void> {
    return this.http.get<any>(`${this.apiUrl}/conversations/${id}`).pipe(
      map((row) => this.applyConversation(row)),
      catchError(() => of(undefined)),
    );
  }

  private applyConversation(row: any): void {
    const conv: Conversation = {
      id: row.id,
      title: row.title,
      updatedAt: formatTime(row.updatedAt),
      messageCount: row.messageCount,
      messages: row.messages.map((m: any) => this.toChatMessage(m)),
    };
    this.conversations.update((list) => {
      const exists = list.some((c) => c.id === conv.id);
      return exists ? list.map((c) => (c.id === conv.id ? conv : c)) : [conv, ...list];
    });
  }

  private toChatMessage(m: any): ChatMessage {
    return {
      id: m.id,
      role: m.role,
      content: m.content,
      contentFormat: m.contentFormat,
      document: m.document ?? undefined,
      citations: m.citations ?? undefined,
      timestamp: formatTime(m.createdAt),
    };
  }

  /** Sends the message, then polls until the real assistant reply lands (1-1.5s cadence per
   * docs/backend/05-job-execution-and-state-machine.md §5.1 -- short-lived, user is waiting). */
  sendMessage(content: string, documentId: string | undefined, modelId: string): Observable<{ ok: true } | { ok: false; message: string }> {
    return this.ensureActiveConversation().pipe(
      switchMap((convId) =>
        this.http.post<any>(`${this.apiUrl}/conversations/${convId}/messages`, { content, documentId, modelId }).pipe(
          tap((res) => this.applyConversation(res.conversation)),
          switchMap((res) => this.pollJob(res.jobId)),
          switchMap((job) => {
            if (job.status === 'failed') {
              return of({ ok: false as const, message: job.error ?? 'The model could not generate a reply.' });
            }
            return this.refreshConversation(convId).pipe(map(() => ({ ok: true as const })));
          }),
        ),
      ),
      catchError((err) => of({ ok: false as const, message: err?.error?.detail ?? 'Unable to reach the server.' })),
    );
  }

  private pollJob(jobId: string): Observable<JobStatusResponse> {
    return interval(1200).pipe(
      switchMap(() => this.http.get<JobStatusResponse>(`${this.apiUrl}/jobs/${jobId}`)),
      takeWhile((job) => job.status === 'queued' || job.status === 'running', true),
      take(60), // ~70s ceiling -- a training job holding the GPU can make a queued inference wait a while
      last(),
    );
  }
}
