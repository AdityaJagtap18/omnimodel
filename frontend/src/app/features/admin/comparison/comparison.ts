import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { interval, switchMap, takeWhile } from 'rxjs';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { ButtonComponent } from '../../../shared/components/button/button';
import { IconComponent } from '../../../shared/components/icon/icon';
import { ModelSelectorComponent } from '../../../shared/components/model-selector/model-selector';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { StatusBadgeComponent } from '../../../shared/components/status-badge/status-badge';
import { MetricCardComponent } from '../../../shared/components/metric-card/metric-card';
import { ModelRegistryService } from '../../../core/services/model-registry.service';
import { CompareService } from '../../../core/services/compare.service';
import { EvaluationService } from '../../../core/services/evaluation.service';
import { PlatformSettingsService } from '../../../core/services/platform-settings.service';
import { CompareResult } from '../../../core/models/chat.model';
import { ModelOption } from '../../../core/models/model.model';
import {
  EvaluationDatasetInfo,
  EvaluationRunDetail,
  EvaluationRunInfo,
  ExampleResultInfo,
  MetricDefinitionInfo,
} from '../../../core/models/evaluation.model';

const TASK_TYPES: { id: string; label: string }[] = [
  { id: 'text_generation', label: 'Text generation' },
  { id: 'question_answering', label: 'Question answering' },
  { id: 'summarization', label: 'Summarization' },
  { id: 'information_extraction', label: 'Information extraction' },
  { id: 'classification', label: 'Classification' },
  { id: 'structured_json_generation', label: 'Structured JSON generation' },
  { id: 'rag_question_answering', label: 'RAG question answering' },
];

const EVAL_MODES: { id: string; label: string }[] = [
  { id: 'model_only', label: 'Model-only (no context)' },
  { id: 'rag', label: "RAG (dataset's own reference context)" },
  { id: 'generation', label: 'Generation (free-form, no reference)' },
];

@Component({
  selector: 'dt-admin-comparison',
  standalone: true,
  imports: [
    FormsModule,
    DatePipe,
    PageHeaderComponent,
    ButtonComponent,
    IconComponent,
    ModelSelectorComponent,
    LoadingComponent,
    ErrorBannerComponent,
    DataTableComponent,
    StatusBadgeComponent,
    MetricCardComponent,
  ],
  templateUrl: './comparison.html',
  styleUrl: './comparison.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ComparisonComponent {
  private models = inject(ModelRegistryService);
  private compareService = inject(CompareService);
  private evalService = inject(EvaluationService);
  private platformSettings = inject(PlatformSettingsService);

  // Benchmark evaluation runs always dispatch to the "gpu" queue (app/services/
  // evaluation_run_service.py); a deployment with gpu_acceleration_enabled off has no worker
  // servicing that queue, so a launched run would sit at "queued" forever. Quick Comparison is
  // unaffected -- it routes through pick_device_and_queue, which already falls back to CPU.
  gpuDisabled = computed(() => this.platformSettings.settings$()?.gpuAccelerationEnabled === false);

  // ---- Quick Comparison (existing, unchanged) ----
  baseModelOptions = this.models.getBaseModels().map((m) => ({ id: m.id, label: `${m.name} (Untrained)`, kind: 'base' as const }));
  trainedModelOptions = this.models.getTrainedModels().map((m) => ({ id: m.id, label: `${m.name} (${m.method})`, kind: 'trained' as const }));

  baseModelId = signal(this.baseModelOptions[0]?.id ?? '');
  trainedModelId = signal(this.trainedModelOptions[0]?.id ?? '');
  prompt = signal('Extract the key information from this invoice in JSON.');

  running = signal(false);
  result = signal<{ base: CompareResult; trained: CompareResult } | null>(null);
  error = signal('');

  run(): void {
    this.running.set(true);
    this.result.set(null);
    this.error.set('');
    this.compareService.run(this.prompt(), this.baseModelId(), this.trainedModelId()).subscribe((res) => {
      this.running.set(false);
      if (res.ok) {
        this.result.set(res.result);
      } else {
        this.error.set(res.message);
      }
    });
  }

  // ---- Benchmark Evaluation (new) ----
  tab = signal<'quick' | 'benchmark'>('quick');

  taskTypes = TASK_TYPES;
  evalModes = EVAL_MODES;
  allModelOptions: ModelOption[] = [...this.baseModelOptions, ...this.trainedModelOptions];

  datasets = signal<EvaluationDatasetInfo[]>([]);
  runs = signal<EvaluationRunInfo[]>([]);
  availableMetrics = signal<MetricDefinitionInfo[]>([]);

  uploadingDataset = signal(false);
  uploadError = signal('');
  uploadIssues = signal<{ row: number; field: string; message: string }[]>([]);

  runName = signal('');
  selectedDatasetId = signal('');
  selectedTaskType = signal(TASK_TYPES[1].id);
  selectedMode = signal(EVAL_MODES[0].id);
  benchBaselineId = signal(this.allModelOptions[0]?.id ?? '');
  benchCandidateId = signal(this.allModelOptions[1]?.id ?? this.allModelOptions[0]?.id ?? '');
  selectedMetrics = signal<Set<string>>(new Set());
  sampleLimit = signal(50);

  creatingRun = signal(false);
  createError = signal('');

  selectedRunId = signal<string | null>(null);
  runDetail = signal<EvaluationRunDetail | null>(null);
  runExamples = signal<ExampleResultInfo[]>([]);
  loadingDetail = signal(false);
  exampleFilter = signal<'all' | 'baseline' | 'candidate'>('all');

  constructor() {
    this.loadDatasets();
    this.loadRuns();
    this.onTaskTypeChange(this.selectedTaskType());
    this.platformSettings.load().subscribe();
  }

  selectTab(tab: 'quick' | 'benchmark'): void {
    this.tab.set(tab);
  }

  private loadDatasets(): void {
    this.evalService.listDatasets().subscribe((d) => this.datasets.set(d));
  }

  private loadRuns(): void {
    this.evalService.listRuns().subscribe((r) => this.runs.set(r));
  }

  onTaskTypeChange(taskType: string): void {
    this.selectedTaskType.set(taskType);
    this.evalService.listMetrics(taskType).subscribe((metrics) => {
      this.availableMetrics.set(metrics);
      this.selectedMetrics.set(new Set(metrics.map((m) => m.name)));
    });
  }

  toggleMetric(name: string): void {
    const next = new Set(this.selectedMetrics());
    if (next.has(name)) {
      next.delete(name);
    } else {
      next.add(name);
    }
    this.selectedMetrics.set(next);
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) {
      return;
    }
    this.uploadingDataset.set(true);
    this.uploadError.set('');
    this.uploadIssues.set([]);
    this.evalService.uploadDataset(file, this.selectedTaskType()).subscribe({
      next: (res) => {
        this.uploadingDataset.set(false);
        this.uploadIssues.set(res.issues);
        this.loadDatasets();
        this.selectedDatasetId.set(res.dataset.id);
      },
      error: (err) => {
        this.uploadingDataset.set(false);
        this.uploadError.set(err?.error?.detail?.message ?? err?.error?.detail ?? 'Upload failed.');
      },
    });
    input.value = '';
  }

  launchRun(): void {
    this.createError.set('');
    if (this.gpuDisabled()) {
      this.createError.set('GPU acceleration is disabled on this deployment. Benchmark evaluation cannot run here.');
      return;
    }
    if (!this.selectedDatasetId() || !this.runName().trim()) {
      this.createError.set('Give the run a name and choose a dataset first.');
      return;
    }
    if (this.benchBaselineId() === this.benchCandidateId()) {
      this.createError.set('Baseline and candidate must be two different registered models.');
      return;
    }
    if (this.selectedMetrics().size === 0) {
      this.createError.set('Enable at least one metric.');
      return;
    }
    this.creatingRun.set(true);
    this.evalService
      .createRun({
        name: this.runName(),
        datasetId: this.selectedDatasetId(),
        taskType: this.selectedTaskType(),
        evaluationMode: this.selectedMode(),
        baselineModelId: this.benchBaselineId(),
        candidateModelId: this.benchCandidateId(),
        enabledMetrics: Array.from(this.selectedMetrics()),
        sampleLimit: this.sampleLimit(),
      })
      .subscribe({
        next: (run) => {
          this.creatingRun.set(false);
          this.loadRuns();
          this.selectRun(run.id);
        },
        error: (err) => {
          this.creatingRun.set(false);
          this.createError.set(err?.error?.detail?.detail ?? err?.error?.detail ?? 'Could not launch the run.');
        },
      });
  }

  selectRun(runId: string): void {
    this.selectedRunId.set(runId);
    this.loadingDetail.set(true);
    this.runDetail.set(null);
    this.runExamples.set([]);
    interval(2000)
      .pipe(
        switchMap(() => this.evalService.getRun(runId)),
        takeWhile((detail) => detail.run.status === 'queued' || detail.run.status === 'running', true),
      )
      .subscribe((detail) => {
        this.runDetail.set(detail);
        this.loadingDetail.set(false);
        if (detail.run.status === 'completed' || detail.run.status === 'failed' || detail.run.status === 'cancelled') {
          this.loadRuns();
          if (detail.run.status === 'completed') {
            this.evalService.getRunExamples(runId, 0, 200).subscribe((ex) => this.runExamples.set(ex));
          }
        }
      });
    this.evalService.getRun(runId).subscribe((detail) => {
      this.runDetail.set(detail);
      this.loadingDetail.set(false);
    });
  }

  cancelSelectedRun(): void {
    const id = this.selectedRunId();
    if (!id) {
      return;
    }
    this.evalService.cancelRun(id).subscribe(() => this.selectRun(id));
  }

  filteredExamples(): ExampleResultInfo[] {
    const filter = this.exampleFilter();
    if (filter === 'all') {
      return this.runExamples();
    }
    return this.runExamples().filter((e) => e.modelRole === filter);
  }

  formatMetricValue(value: number | null, unit: string | null): string {
    if (value === null) {
      return '—';
    }
    if (unit === 'fraction') {
      return `${(value * 100).toFixed(1)}%`;
    }
    return value.toFixed(3);
  }
}
