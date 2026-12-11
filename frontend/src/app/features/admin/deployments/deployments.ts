import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { ButtonComponent } from '../../../shared/components/button/button';
import { StatusBadgeComponent } from '../../../shared/components/status-badge/status-badge';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { ModelRegistryService } from '../../../core/services/model-registry.service';

@Component({
  selector: 'dt-deployments',
  standalone: true,
  imports: [PageHeaderComponent, EmptyStateComponent, ButtonComponent, StatusBadgeComponent, DataTableComponent],
  templateUrl: './deployments.html',
  styleUrl: './deployments.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeploymentsComponent {
  private registry = inject(ModelRegistryService);

  deployedModels = () => this.registry.trainedModels$().filter((m) => m.status === 'deployed');

  rollingBack = signal(false);
  rollbackError = signal('');

  rollback(): void {
    this.rollbackError.set('');
    this.rollingBack.set(true);
    this.registry.rollbackDeployment().subscribe((result) => {
      this.rollingBack.set(false);
      if (!result.ok) {
        this.rollbackError.set(result.message);
      }
    });
  }
}
