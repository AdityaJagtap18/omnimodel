import { ChangeDetectionStrategy, Component, ElementRef, OnInit, ViewChild, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { ButtonComponent } from '../../../shared/components/button/button';
import { IconComponent } from '../../../shared/components/icon/icon';
import { StatusBadgeComponent } from '../../../shared/components/status-badge/status-badge';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { ModalComponent } from '../../../shared/components/modal/modal';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { DatasetService } from '../../../core/services/dataset.service';
import { DatasetInfo } from '../../../core/models/dataset.model';

@Component({
  selector: 'dt-datasets',
  standalone: true,
  imports: [
    PageHeaderComponent,
    ButtonComponent,
    IconComponent,
    StatusBadgeComponent,
    DataTableComponent,
    ModalComponent,
    LoadingComponent,
    ErrorBannerComponent,
    EmptyStateComponent,
    DecimalPipe,
  ],
  templateUrl: './datasets.html',
  styleUrl: './datasets.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DatasetsComponent implements OnInit {
  private datasetService = inject(DatasetService);

  @ViewChild('fileInput') fileInput?: ElementRef<HTMLInputElement>;

  search = signal('');
  selected = signal<DatasetInfo | null>(null);
  uploadOpen = signal(false);
  pendingFile = signal<File | null>(null);
  uploadType = signal('Other');
  uploading = signal(false);
  uploadError = signal('');

  datasets = this.datasetService.datasets$;
  loading = this.datasetService.loading$;
  error = this.datasetService.error$;

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.datasetService.load().subscribe();
  }

  filtered(): DatasetInfo[] {
    const term = this.search().toLowerCase();
    return this.datasets().filter((d) => !term || d.name.toLowerCase().includes(term));
  }

  openDetails(d: DatasetInfo): void {
    this.selected.set(d);
  }

  closeDetails(): void {
    this.selected.set(null);
  }

  triggerUpload(): void {
    this.fileInput?.nativeElement.click();
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    this.pendingFile.set(file);
    this.uploadError.set('');
    input.value = '';
  }

  submitUpload(): void {
    const file = this.pendingFile();
    if (!file) return;
    this.uploading.set(true);
    this.uploadError.set('');
    const name = file.name.replace(/\.[^.]+$/, '');
    this.datasetService.upload(file, name, this.uploadType()).subscribe((result) => {
      this.uploading.set(false);
      if (result.ok) {
        this.uploadOpen.set(false);
        this.pendingFile.set(null);
      } else {
        this.uploadError.set(result.message);
      }
    });
  }
}
