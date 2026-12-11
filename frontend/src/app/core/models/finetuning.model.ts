/**
 * Training objective, adaptation method and quantization are independent axes.
 * e.g. SFT (objective) + LoRA (adaptation) + 4-bit (quantization) = "QLoRA" in common usage.
 */
export type TrainingObjective = 'sft' | 'distillation' | 'dpo' | 'orpo' | 'text-generation' | 'classification';

export type AdaptationMethod = 'full' | 'lora' | 'qlora' | 'dora' | 'rslora';

export type TaskType = 'chat-instruction' | 'text-generation' | 'classification' | 'extraction-json';

export interface FineTuningMethodDescriptor {
  id: AdaptationMethod;
  label: string;
  summary: string;
  implemented: boolean;
  compatibleObjectives: TrainingObjective[];
}

export interface Hyperparameters {
  learningRate: number;
  epochs: number;
  batchSize: number;
  loraRank?: number;
  loraAlpha?: number;
  loraDropout?: number;
  quantizationBits?: 4 | 8 | 16;
  warmupRatio: number;
  maxSeqLength: number;
}

export interface ResourceEstimate {
  estimatedVramGb: number;
  estimatedDurationMinutes: number;
  estimatedDiskGb: number;
  gpuCompatible: boolean;
  notes: string[];
  basis?: 'measured' | 'estimated';
}

export interface ExperimentDraft {
  name: string;
  description: string;
  baseModelId: string;
  objective: TrainingObjective;
  adaptationMethod: AdaptationMethod;
  taskType: TaskType;
  datasetId: string;
  hyperparameters: Hyperparameters;
  seed?: number;
}

export type TrainingJobStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';

export interface TrainingExperiment {
  id: string;
  name: string;
  baseModelName: string;
  method: string;
  objective: TrainingObjective;
  datasetName: string;
  status: TrainingJobStatus;
  cancelRequested: boolean;
  startedAt: string | null;
  completedAt?: string | null;
  durationMinutes: number;
  finalTrainLoss: number | null;
  finalValLoss: number | null;
  evalF1: number | null;
  exactMatch: number | null;
  jsonValidity: number | null;
  latencyMs: number | null;
  peakVramGb: number | null;
  adapterSizeMb: number | null;
  seed: number;
  learningRate: number;
  lossHistory: { step: number; trainLoss: number; valLoss: number | null }[];
  error?: string | null;
  baseModelRevision?: string | null;
  datasetVersionLabel?: string | null;
  mlflowRunId?: string | null;
}
