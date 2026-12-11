import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { DecimalPipe } from '@angular/common';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { ButtonComponent } from '../../../shared/components/button/button';
import { IconComponent } from '../../../shared/components/icon/icon';
import { StepperComponent, StepperStep } from '../../../shared/components/stepper/stepper';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { ModelRegistryService } from '../../../core/services/model-registry.service';
import { DatasetService } from '../../../core/services/dataset.service';
import { ExperimentService } from '../../../core/services/experiment.service';
import { PlatformSettingsService } from '../../../core/services/platform-settings.service';
import {
  AdaptationMethod,
  FineTuningMethodDescriptor,
  Hyperparameters,
  ResourceEstimate,
  TaskType,
  TrainingObjective,
} from '../../../core/models/finetuning.model';

const STEPS: StepperStep[] = [{ label: 'Setup' }, { label: 'Configure' }, { label: 'Resources' }, { label: 'Review' }];

const TASK_TYPES: { id: TaskType; label: string }[] = [
  { id: 'chat-instruction', label: 'Chat / Instruction' },
  { id: 'text-generation', label: 'Text Generation' },
  { id: 'classification', label: 'Classification' },
  { id: 'extraction-json', label: 'Extraction (JSON)' },
];

@Component({
  selector: 'dt-finetuning',
  standalone: true,
  imports: [FormsModule, DecimalPipe, PageHeaderComponent, ButtonComponent, IconComponent, StepperComponent, LoadingComponent, ErrorBannerComponent],
  templateUrl: './finetuning.html',
  styleUrl: './finetuning.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class FinetuningComponent {
  private registry = inject(ModelRegistryService);
  private datasetService = inject(DatasetService);
  private experiments = inject(ExperimentService);
  private platformSettings = inject(PlatformSettingsService);
  private router = inject(Router);

  steps = STEPS;
  activeStep = signal(0);

  baseModels = this.registry.getBaseModels();
  datasets = this.datasetService.datasets$;
  methods = signal<FineTuningMethodDescriptor[]>([]);
  taskTypes = TASK_TYPES;

  name = signal('');
  description = signal('');
  baseModelId = signal(this.baseModels[0]?.id ?? '');
  adaptationMethod = signal<AdaptationMethod>('qlora');
  objective = signal<TrainingObjective>('sft');
  taskType = signal<TaskType>('extraction-json');
  datasetId = signal('');

  constructor() {
    this.datasetService.load().subscribe(() => {
      this.datasetId.set(this.datasets()[0]?.id ?? '');
    });
    this.experiments.getMethods().subscribe((methods) => this.methods.set(methods));
    this.platformSettings.load().subscribe();
  }

  // Fine-tuning jobs always run on the "gpu" RQ queue (app/services/experiment_service.py);
  // a deployment with gpu_acceleration_enabled off has no worker servicing that queue, so a
  // launched job would sit at status "queued" forever with no indication anything is wrong.
  gpuDisabled = computed(() => this.platformSettings.settings$()?.gpuAccelerationEnabled === false);

  hyperparameters = signal<Hyperparameters>({
    learningRate: 0.0002, epochs: 3, batchSize: 8, loraRank: 16, loraAlpha: 32, loraDropout: 0.05,
    quantizationBits: 4, warmupRatio: 0.03, maxSeqLength: 2048,
    gradientAccumulationSteps: 1, optimizer: null, lrSchedulerType: 'constant', precision: 'fp16',
    maxGradNorm: 1.0, gradientCheckpointing: true, trainOnCompletionsOnly: true, targetModules: null,
  });

  optimizers: { id: Hyperparameters['optimizer']; label: string }[] = [
    { id: null, label: 'Default for method (AdamW 8-bit for Full, AdamW for LoRA/QLoRA)' },
    { id: 'adamw_torch', label: 'AdamW (Torch)' },
    { id: 'adamw_bnb_8bit', label: 'AdamW 8-bit (bitsandbytes)' },
    { id: 'sgd', label: 'SGD' },
  ];

  schedulers: { id: Hyperparameters['lrSchedulerType']; label: string }[] = [
    { id: 'constant', label: 'Constant' },
    { id: 'constant_with_warmup', label: 'Constant with warmup' },
    { id: 'linear', label: 'Linear' },
    { id: 'cosine', label: 'Cosine' },
    { id: 'cosine_with_restarts', label: 'Cosine with restarts' },
    { id: 'polynomial', label: 'Polynomial' },
  ];

  precisions: { id: Hyperparameters['precision']; label: string }[] = [
    { id: 'bf16', label: 'BF16' },
    { id: 'fp16', label: 'FP16' },
    { id: 'fp32', label: 'FP32 (full precision)' },
  ];

  launching = signal(false);
  launched = signal(false);
  launchError = signal('');

  needsQuantization = computed(() => this.adaptationMethod() === 'qlora');
  needsLoraParams = computed(() => ['lora', 'qlora', 'dora', 'rslora'].includes(this.adaptationMethod()));

  resourceEstimate = signal<ResourceEstimate | null>(null);
  estimateLoading = signal(false);
  estimateError = signal('');

  selectMethod(m: AdaptationMethod): void {
    this.adaptationMethod.set(m);
  }

  targetModulesText(): string {
    return this.hyperparameters().targetModules?.join(',') ?? '';
  }

  setTargetModulesText(value: string): void {
    const trimmed = value.trim();
    const targetModules = trimmed
      ? trimmed
          .split(',')
          .map((s) => s.trim())
          .filter((s) => s.length > 0)
      : null;
    this.hyperparameters.update((h) => ({ ...h, targetModules }));
  }

  canAdvance(): boolean {
    if (this.activeStep() === 0) {
      return this.name().trim().length > 0 && !!this.baseModelId() && !!this.datasetId();
    }
    return true;
  }

  private fetchEstimate(): void {
    this.estimateError.set('');
    this.estimateLoading.set(true);
    this.experiments
      .estimateResources(this.baseModelId(), this.adaptationMethod(), this.datasetId() || undefined, this.hyperparameters().epochs)
      .subscribe((result) => {
        this.estimateLoading.set(false);
        if (result.ok) {
          this.resourceEstimate.set(result.estimate);
        } else {
          this.estimateError.set(result.message);
        }
      });
  }

  fetchEstimateRetry(): void {
    this.fetchEstimate();
  }

  next(): void {
    if (this.activeStep() < this.steps.length - 1 && this.canAdvance()) {
      this.activeStep.update((s) => s + 1);
      if (this.activeStep() === 2) {
        this.fetchEstimate();
      }
    }
  }

  back(): void {
    if (this.activeStep() > 0) {
      this.activeStep.update((s) => s - 1);
    }
  }

  cancel(): void {
    this.router.navigate(['/admin/experiments']);
  }

  launch(): void {
    if (this.gpuDisabled()) {
      this.launchError.set('GPU acceleration is disabled on this deployment. Fine-tuning cannot run here.');
      return;
    }
    this.launching.set(true);
    this.launchError.set('');
    this.experiments
      .launch({
        name: this.name(),
        description: this.description(),
        baseModelId: this.baseModelId(),
        objective: this.objective(),
        adaptationMethod: this.adaptationMethod(),
        taskType: this.taskType(),
        datasetId: this.datasetId(),
        hyperparameters: this.hyperparameters(),
      })
      .subscribe((result) => {
        this.launching.set(false);
        if (result.ok) {
          this.launched.set(true);
          setTimeout(() => this.router.navigate(['/admin/experiments']), 1200);
        } else {
          this.launchError.set(result.message);
        }
      });
  }

  selectedBaseModelName(): string {
    return this.registry.getBaseModelById(this.baseModelId())?.name ?? '';
  }

  selectedDatasetName(): string {
    return this.datasetService.getById(this.datasetId())?.name ?? '';
  }
}
