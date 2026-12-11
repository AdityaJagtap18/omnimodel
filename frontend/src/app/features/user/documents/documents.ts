import { ChangeDetectionStrategy, Component, ElementRef, OnInit, ViewChild, inject, signal } from '@angular/core';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { ButtonComponent } from '../../../shared/components/button/button';
import { IconComponent } from '../../../shared/components/icon/icon';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { ModalComponent } from '../../../shared/components/modal/modal';
import { StatusBadgeComponent } from '../../../shared/components/status-badge/status-badge';
import { DocumentService } from '../../../core/services/document.service';
import { DocumentDetail, DocumentInfo } from '../../../core/models/document.model';

function humanSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

@Component({
  selector: 'dt-documents',
  standalone: true,
  imports: [
    PageHeaderComponent,
    ButtonComponent,
    IconComponent,
    EmptyStateComponent,
    DataTableComponent,
    LoadingComponent,
    ErrorBannerComponent,
    ModalComponent,
    StatusBadgeComponent,
  ],
  templateUrl: './documents.html',
  styleUrl: './documents.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DocumentsComponent implements OnInit {
  private documentService = inject(DocumentService);

  @ViewChild('fileInput') fileInput?: ElementRef<HTMLInputElement>;

  documents = this.documentService.documents$;
  loading = this.documentService.loading$;
  error = this.documentService.error$;
  uploading = signal(false);
  uploadError = signal('');

  selected = signal<DocumentDetail | null>(null);

  humanSize = humanSize;

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.documentService.load().subscribe();
  }

  triggerUpload(): void {
    this.fileInput?.nativeElement.click();
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    this.uploading.set(true);
    this.uploadError.set('');
    this.documentService.upload(file).subscribe((result) => {
      this.uploading.set(false);
      if (!result.ok) {
        this.uploadError.set(result.message);
      }
    });
    input.value = '';
  }

  openDetails(d: DocumentInfo): void {
    this.documentService.getDetail(d.id).subscribe((detail) => this.selected.set(detail));
  }

  closeDetails(): void {
    this.selected.set(null);
  }

  remove(id: string): void {
    this.documentService.delete(id).subscribe();
  }
}
