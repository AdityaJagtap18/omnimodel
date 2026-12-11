import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { interval, startWith, switchMap } from 'rxjs';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { LineChartComponent, LineChartSeries } from '../../../shared/components/chart/line-chart';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { ExperimentService } from '../../../core/services/experiment.service';
import { DashboardService } from '../../../core/services/dashboard.service';
import { TrainingExperiment } from '../../../core/models/finetuning.model';

type Tab = 'training' | 'inference' | 'drift' | 'alerts';

const ACTIVE_POLL_MS = 3000;

@Component({
  selector: 'dt-observability',
  standalone: true,
  imports: [PageHeaderComponent, EmptyStateComponent, LineChartComponent, DataTableComponent, DecimalPipe, DatePipe],
  templateUrl: './observability.html',
  styleUrl: './observability.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ObservabilityComponent {
  private experimentService = inject(ExperimentService);
  private dashboard = inject(DashboardService);
  private destroyRef = inject(DestroyRef);

  tab = signal<Tab>('training');
  setTab(tab: Tab): void {
    this.tab.set(tab);
    if (tab === 'inference') {
      this.dashboard.loadInferenceStats().subscribe();
    }
  }

  inferenceStats = this.dashboard.inferenceStats$;

  loaded = signal(false);
  experiments = computed(() => this.experimentService.experiments$());

  // Most relevant run to show: a currently running one, else the most recently queued one, else
  // the most recently completed/failed/cancelled one. Mirrors how ExperimentsComponent's own
  // sort (newest first from the API) already orders this list.
  selected = computed<TrainingExperiment | null>(() => {
    const all = this.experiments();
    return (
      all.find((e) => e.status === 'running') ??
      all.find((e) => e.status === 'queued') ??
      all[0] ??
      null
    );
  });

  hasAnyExperiment = computed(() => this.experiments().length > 0);

  lossSeries = computed<LineChartSeries[]>(() => {
    const exp = this.selected();
    if (!exp) return [];
    const trainPoints = exp.lossHistory.map((p) => ({ x: p.step, y: p.trainLoss }));
    const valPoints = exp.lossHistory.filter((p) => p.valLoss != null).map((p) => ({ x: p.step, y: p.valLoss as number }));
    const series: LineChartSeries[] = [{ name: 'Train Loss', color: '#2451c2', points: trainPoints }];
    if (valPoints.length > 0) {
      series.push({ name: 'Val Loss', color: '#9aa8c2', points: valPoints });
    }
    return series;
  });

  constructor() {
    interval(ACTIVE_POLL_MS)
      .pipe(startWith(0), switchMap(() => this.experimentService.load()), takeUntilDestroyed(this.destroyRef))
      .subscribe(() => this.loaded.set(true));
  }

  cancelSelected(): void {
    const exp = this.selected();
    if (!exp) return;
    this.experimentService.cancel(exp.id).subscribe();
  }
}
