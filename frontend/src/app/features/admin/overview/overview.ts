import { ChangeDetectionStrategy, Component, OnInit, inject } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { MetricCardComponent } from '../../../shared/components/metric-card/metric-card';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { StatusBadgeComponent } from '../../../shared/components/status-badge/status-badge';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { DashboardService } from '../../../core/services/dashboard.service';

@Component({
  selector: 'dt-overview',
  standalone: true,
  imports: [
    PageHeaderComponent,
    MetricCardComponent,
    LoadingComponent,
    ErrorBannerComponent,
    EmptyStateComponent,
    StatusBadgeComponent,
    DataTableComponent,
    DecimalPipe,
  ],
  templateUrl: './overview.html',
  styleUrl: './overview.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class OverviewComponent implements OnInit {
  private dashboard = inject(DashboardService);

  stats = this.dashboard.overview$;
  loading = this.dashboard.loading$;
  error = this.dashboard.error$;

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.dashboard.load().subscribe();
  }
}
