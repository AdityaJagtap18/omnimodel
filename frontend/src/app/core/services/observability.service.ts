import { Injectable, signal } from '@angular/core';
import { ObservabilitySnapshot } from '../models/observability.model';

function series(points: number, fn: (i: number) => number): { t: number; value: number }[] {
  return Array.from({ length: points }, (_, i) => ({ t: i, value: fn(i) }));
}

const SNAPSHOT: ObservabilitySnapshot = {
  connection: 'connected',
  gpuUtilizationPct: 78,
  gpuMemUsedGb: 12.4,
  gpuMemTotalGb: 16.0,
  cpuUtilizationPct: 42,
  ramUsedGb: 21.6,
  ramTotalGb: 64,
  trainingProgressPct: 67,
  elapsedMinutes: 86,
  inferenceLatencyMs: 2600,
  throughputTokensPerSec: 184,
  errorCount: 0,
  trainLossSeries: series(9, (i) => Math.max(0.3, 2.4 - i * 0.26 + Math.sin(i) * 0.05)),
  valLossSeries: series(9, (i) => Math.max(0.4, 2.6 - i * 0.24 + Math.cos(i) * 0.06)),
  gpuSeries: series(12, (i) => 55 + Math.sin(i * 0.8) * 15 + i),
  vramSeries: series(12, (i) => 60 + Math.cos(i * 0.6) * 10 + i * 0.5),
  logs: [
    { time: '14:21:03', level: 'info', message: 'Training job EXP-024 started on queue gpu-0.' },
    { time: '14:22:11', level: 'info', message: 'Loaded base model Qwen2.5-7B in 4-bit (NF4).' },
    { time: '14:22:45', level: 'info', message: 'Dataset invoice_dataset_v2 tokenized: 12,480 samples.' },
    { time: '15:04:12', level: 'warn', message: 'Gradient norm spike detected at step 4200, clipped to 1.0.' },
    { time: '15:47:30', level: 'info', message: 'Checkpoint saved at step 6000.' },
  ],
  alerts: [
    { severity: 'info', message: 'Checkpoint autosave completed.', time: '15:47' },
    { severity: 'warning', message: 'GPU memory usage above 75% for 10 minutes.', time: '15:12' },
  ],
};

@Injectable({ providedIn: 'root' })
export class ObservabilityService {
  private readonly snapshot = signal<ObservabilitySnapshot>(SNAPSHOT);
  readonly snapshot$ = this.snapshot.asReadonly();

  getSnapshot(): ObservabilitySnapshot {
    return this.snapshot();
  }
}
