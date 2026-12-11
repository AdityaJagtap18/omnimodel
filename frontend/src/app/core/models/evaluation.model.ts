export type EvaluationTaskType =
  | 'text_generation'
  | 'question_answering'
  | 'summarization'
  | 'information_extraction'
  | 'classification'
  | 'structured_json_generation'
  | 'rag_question_answering';

export type EvaluationMode = 'model_only' | 'rag' | 'generation';

export type EvaluationRunStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';

export interface EvaluationDatasetInfo {
  id: string;
  name: string;
  format: string;
  taskTypes: string[];
  rowCount: number;
  sizeBytes: number;
  validationStatus: string;
  validationIssueCount: number;
  createdAt: string;
}

export interface MetricDefinitionInfo {
  name: string;
  description: string;
  category: string;
  taskTypes: string[];
  requiredInputs: string[];
  direction: 'higher_is_better' | 'lower_is_better';
  unit: string;
}

export interface EvaluationRunInfo {
  id: string;
  name: string;
  datasetId: string;
  taskType: string;
  evaluationMode: string;
  baselineModelId: string;
  baselineModelLabel: string | null;
  candidateModelId: string;
  candidateModelLabel: string | null;
  enabledMetrics: string[];
  generationConfig: Record<string, unknown>;
  status: EvaluationRunStatus;
  error: string | null;
  sampleCount: number | null;
  createdAt: string;
  startedAt: string | null;
  finishedAt: string | null;
}

export interface ComparisonInfo {
  metricName: string;
  baselineScore: number | null;
  candidateScore: number | null;
  absoluteDiff: number | null;
  relativePct: number | null;
  nImproved: number | null;
  nRegressed: number | null;
  nTied: number | null;
  testMethod: string | null;
  pValue: number | null;
  pValueCorrected: number | null;
  effectSize: number | null;
  ciLow: number | null;
  ciHigh: number | null;
  sampleCount: number | null;
  assumptionsNote: string | null;
}

export interface MetricResultInfo {
  metricName: string;
  modelRole: string | null;
  exampleKey: string | null;
  value: number | null;
  status: string;
  errorDetail: string | null;
  unit: string | null;
  direction: string | null;
}

export interface EvaluationRunDetail {
  run: EvaluationRunInfo;
  comparisons: ComparisonInfo[];
  aggregateMetrics: MetricResultInfo[];
}

export interface ExampleResultInfo {
  exampleKey: string;
  modelRole: string;
  outputText: string | null;
  latencyMs: number | null;
  tokenCount: number | null;
  error: string | null;
}
