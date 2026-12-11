import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, ViewChild, computed, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { interval, startWith, switchMap, takeWhile } from 'rxjs';
import { IconComponent } from '../../../shared/components/icon/icon';
import { ButtonComponent } from '../../../shared/components/button/button';
import { ModelSelectorComponent } from '../../../shared/components/model-selector/model-selector';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { ChatService } from '../../../core/services/chat.service';
import { DocumentService } from '../../../core/services/document.service';
import { ModelRegistryService } from '../../../core/services/model-registry.service';
import { DocumentRef } from '../../../core/models/chat.model';

@Component({
  selector: 'dt-chat',
  standalone: true,
  imports: [FormsModule, IconComponent, ButtonComponent, ModelSelectorComponent, EmptyStateComponent, LoadingComponent, ErrorBannerComponent],
  templateUrl: './chat.html',
  styleUrl: './chat.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatComponent {
  chat = inject(ChatService);
  private documents = inject(DocumentService);
  private models = inject(ModelRegistryService);
  private destroyRef = inject(DestroyRef);

  @ViewChild('scrollAnchor') scrollAnchor?: ElementRef<HTMLDivElement>;
  @ViewChild('fileInput') fileInput?: ElementRef<HTMLInputElement>;

  draft = signal('');
  pendingDocument = signal<DocumentRef | undefined>(undefined);
  uploadingDocument = signal(false);
  sending = signal(false);
  sendError = signal('');

  conversations = this.chat.conversations$;
  modelOptions = this.models.getChatModelOptions();
  modelId = signal(this.modelOptions[0]?.id ?? '');

  activeConversation = computed(() => this.chat.conversations$().find((c) => c.id === this.chat.activeConversationId$()));

  constructor() {
    this.chat.load().subscribe();
    effect(() => {
      this.activeConversation();
      queueMicrotask(() => this.scrollAnchor?.nativeElement?.scrollIntoView({ behavior: 'smooth' }));
    });
  }

  selectConversation(id: string): void {
    this.chat.selectConversation(id);
  }

  newConversation(): void {
    this.chat.newConversation();
  }

  triggerUpload(): void {
    this.fileInput?.nativeElement.click();
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;

    this.uploadingDocument.set(true);
    this.sendError.set('');
    this.documents.upload(file).subscribe((res) => {
      if (!res.ok) {
        this.uploadingDocument.set(false);
        this.sendError.set(res.message);
        return;
      }
      const uploaded = this.documents.documents$()[0];
      this.pollUntilProcessed(uploaded.id, uploaded.name, uploaded.fileType, uploaded.sizeBytes);
    });
  }

  private pollUntilProcessed(id: string, name: string, fileType: string, sizeBytes: number): void {
    interval(1500)
      .pipe(
        startWith(0),
        switchMap(() => this.documents.getDetail(id)),
        takeWhile((d) => !d || d.status === 'pending' || d.status === 'processing', true),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((detail) => {
        this.uploadingDocument.set(false);
        if (!detail) {
          this.sendError.set('Document upload could not be confirmed.');
          return;
        }
        if (detail.status !== 'processed') {
          this.sendError.set(`Document could not be processed (status: ${detail.status}). Try a different file.`);
          return;
        }
        this.pendingDocument.set({
          id,
          name,
          fileType: fileType.toUpperCase(),
          sizeLabel: sizeBytes < 1024 * 1024 ? `${Math.round(sizeBytes / 1024)} KB` : `${(sizeBytes / 1024 / 1024).toFixed(1)} MB`,
        });
      });
  }

  clearDocument(): void {
    this.pendingDocument.set(undefined);
  }

  send(): void {
    const content = this.draft().trim();
    if (!content) return;
    this.sending.set(true);
    this.sendError.set('');
    const documentId = this.pendingDocument()?.id;
    this.draft.set('');
    this.pendingDocument.set(undefined);
    this.chat.sendMessage(content, documentId, this.modelId()).subscribe((res) => {
      this.sending.set(false);
      if (!res.ok) {
        this.sendError.set(res.message);
      }
    });
  }

  onEnter(event: Event): void {
    const keyboardEvent = event as KeyboardEvent;
    if (!keyboardEvent.shiftKey) {
      keyboardEvent.preventDefault();
      this.send();
    }
  }
}
