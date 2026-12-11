import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DecimalPipe } from '@angular/common';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { BarChartComponent, BarChartItem } from '../../../shared/components/chart/bar-chart';
import { RadarChartComponent, RadarSeries } from '../../../shared/components/chart/radar-chart';
import { ExperimentService } from '../../../core/services/experiment.service';
import { TrainingExperiment } from '../../../core/models/finetuning.model';

const RADAR_COLORS = ['#2451c2', '#6b8fd6', '#9aa8c2', '#c9ccd6'];

@Component({
  selector: 'dt-experiments',
  standalone: true,
  imports: [FormsModule, DecimalPipe, PageHeaderComponent, DataTableComponent, EmptyStateComponent, BarChartComponent, RadarChartComponent],
  templateUrl: './experiments.html',
  styleUrl: './experiments.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ExperimentsComponent {
  private experimentService = inject(ExperimentService);

  loaded = signal(false);
  all = computed<TrainingExperiment[]>(() =>
    this.experimentService.experiments$().filter((e) => e.status === 'completed'),
  );

  baseModelFilters = computed(() => ['All', ...new Set(this.all().map((e) => e.baseModelName))]);
  methodFilters = computed(() => ['All', ...new Set(this.all().map((e) => e.method))]);
  datasetFilters = computed(() => ['All', ...new Set(this.all().map((e) => e.datasetName))]);

  baseModelFilter = signal('All');
  methodFilter = signal('All');
  datasetFilter = signal('All');

  selectedIds = signal<Set<string>>(new Set());

  constructor() {
    this.experimentService.load().subscribe(() => {
      this.loaded.set(true);
      this.selectedIds.set(new Set(this.all().slice(0, 2).map((e) => e.id)));
    });
  }

  filtered = computed<TrainingExperiment[]>(() =>
    this.all().filter(
      (e) =>
        (this.baseModelFilter() === 'All' || e.baseModelName === this.baseModelFilter()) &&
        (this.methodFilter() === 'All' || e.method === this.methodFilter()) &&
        (this.datasetFilter() === 'All' || e.datasetName === this.datasetFilter()),
    ),
  );

  selectedExperiments = computed(() => this.filtered().filter((e) => this.selectedIds().has(e.id)));

  // No real evaluation harness exists yet (Phase 2.8/2.9) -- a real completed run has no evalF1
  // etc. yet. These charts fall back to 0 rather than fabricating a score; the table below shows
  // an honest "—" for the same missing fields instead.
  f1Bars = computed<BarChartItem[]>(() =>
    this.selectedExperiments().map((e, i) => ({
      label: e.id,
      value: e.evalF1 ?? 0,
      color: RADAR_COLORS[i % RADAR_COLORS.length],
    })),
  );

  radarLabels = ['Exact Match', 'F1 Score', 'Efficiency', 'JSON Validity', 'Latency (↓)'];

  radarSeries = computed<RadarSeries[]>(() =>
    this.selectedExperiments().map((e, i) => ({
      name: `${e.id} (${e.method})`,
      color: RADAR_COLORS[i % RADAR_COLORS.length],
      values: [
        e.exactMatch ?? 0,
        e.evalF1 ?? 0,
        Math.max(0, 1 - (e.peakVramGb ?? 0) / 20),
        e.jsonValidity ?? 0,
        Math.max(0, 1 - (e.latencyMs ?? 0) / 6000),
      ],
    })),
  );

  toggle(id: string): void {
    const next = new Set(this.selectedIds());
    if (next.has(id)) {
      next.delete(id);
    } else {
      next.add(id);
    }
    this.selectedIds.set(next);
  }

  isSelected(id: string): boolean {
    return this.selectedIds().has(id);
  }
}
