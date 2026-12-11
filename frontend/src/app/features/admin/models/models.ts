import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { ButtonComponent } from '../../../shared/components/button/button';
import { IconComponent } from '../../../shared/components/icon/icon';
import { StatusBadgeComponent } from '../../../shared/components/status-badge/status-badge';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { ModalComponent } from '../../../shared/components/modal/modal';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { ModelRegistryService } from '../../../core/services/model-registry.service';
import { TrainedModelInfo } from '../../../core/models/model.model';

type Tab = 'base' | 'trained' | 'deployed';

@Component({
  selector: 'dt-models',
  standalone: true,
  imports: [PageHeaderComponent, ButtonComponent, IconComponent, StatusBadgeComponent, DataTableComponent, ModalComponent, DecimalPipe, EmptyStateComponent],
  templateUrl: './models.html',
  styleUrl: './models.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ModelsComponent {
  private registry = inject(ModelRegistryService);

  baseModels = this.registry.baseModels$;
  trainedModels = this.registry.trainedModels$;

  tab = signal<Tab>('base');
  selected = signal<TrainedModelInfo | null>(null);
  addModelOpen = signal(false);
  registering = signal(false);
  registerError = signal('');
  deployingId = signal<string | null>(null);
  deployError = signal('');

  deployedModels = () => this.trainedModels().filter((m) => m.status === 'deployed');

  setTab(tab: Tab): void {
    this.tab.set(tab);
  }

  deploy(model: TrainedModelInfo): void {
    this.deployError.set('');
    this.deployingId.set(model.id);
    this.registry.deploy(model.id).subscribe((result) => {
      this.deployingId.set(null);
      if (!result.ok) {
        this.deployError.set(result.message);
      }
    });
  }

  openVersions(model: TrainedModelInfo): void {
    this.selected.set(model);
  }

  closeVersions(): void {
    this.selected.set(null);
  }

  registerModel(sourceRefInput: HTMLInputElement, sourceSelect: HTMLSelectElement): void {
    const sourceRef = sourceRefInput.value.trim();
    if (!sourceRef) {
      this.registerError.set('Enter a model identifier.');
      return;
    }
    this.registerError.set('');
    this.registering.set(true);
    const source = sourceSelect.value === 'Local path' ? 'local' : 'huggingface';
    this.registry.registerBaseModel({ sourceRef, source }).subscribe((result) => {
      this.registering.set(false);
      if (result.ok) {
        sourceRefInput.value = '';
        this.addModelOpen.set(false);
      } else {
        this.registerError.set(result.message);
      }
    });
  }
}
