export type SystemConnectionState = 'connected' | 'unavailable';

export interface SystemMetricPoint {
  t: number;
  value: number;
}

export interface TrainingLogLine {
  time: string;
  level: 'info' | 'warn' | 'error';
  message: string;
}

export interface ObservabilitySnapshot {
  connection: SystemConnectionState;
  gpuUtilizationPct: number;
  gpuMemUsedGb: number;
  gpuMemTotalGb: number;
  cpuUtilizationPct: number;
  ramUsedGb: number;
  ramTotalGb: number;
  trainingProgressPct: number;
  elapsedMinutes: number;
  inferenceLatencyMs: number;
  throughputTokensPerSec: number;
  errorCount: number;
  trainLossSeries: SystemMetricPoint[];
  valLossSeries: SystemMetricPoint[];
  gpuSeries: SystemMetricPoint[];
  vramSeries: SystemMetricPoint[];
  logs: TrainingLogLine[];
  alerts: { severity: 'info' | 'warning' | 'critical'; message: string; time: string }[];
}
