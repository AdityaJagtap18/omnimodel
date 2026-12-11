import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  EvaluationDatasetInfo,
  EvaluationRunDetail,
  EvaluationRunInfo,
  ExampleResultInfo,
  MetricDefinitionInfo,
} from '../models/evaluation.model';

@Injectable({ providedIn: 'root' })
export class EvaluationService {
  private readonly apiUrl = environment.apiUrl;

  constructor(private http: HttpClient) {}

  listMetrics(taskType?: string): Observable<MetricDefinitionInfo[]> {
    const params: Record<string, string> = taskType ? { task_type: taskType } : {};
    return this.http.get<MetricDefinitionInfo[]>(`${this.apiUrl}/evaluation/metrics`, { params });
  }

  listDatasets(): Observable<EvaluationDatasetInfo[]> {
    return this.http.get<EvaluationDatasetInfo[]>(`${this.apiUrl}/evaluation/datasets`);
  }

  uploadDataset(
    file: File,
    defaultTaskType?: string,
  ): Observable<{ dataset: EvaluationDatasetInfo; issues: { row: number; field: string; message: string }[] }> {
    const form = new FormData();
    form.append('file', file, file.name);
    if (defaultTaskType) {
      form.append('default_task_type', defaultTaskType);
    }
    return this.http.post<{ dataset: EvaluationDatasetInfo; issues: { row: number; field: string; message: string }[] }>(
      `${this.apiUrl}/evaluation/datasets`,
      form,
    );
  }

  listRuns(): Observable<EvaluationRunInfo[]> {
    return this.http.get<EvaluationRunInfo[]>(`${this.apiUrl}/evaluation/runs`);
  }

  createRun(body: {
    name: string;
    datasetId: string;
    taskType: string;
    evaluationMode: string;
    baselineModelId: string;
    candidateModelId: string;
    enabledMetrics: string[];
    maxNewTokens?: number;
    sampleLimit?: number;
  }): Observable<EvaluationRunInfo> {
    return this.http.post<EvaluationRunInfo>(`${this.apiUrl}/evaluation/runs`, body);
  }

  getRun(runId: string): Observable<EvaluationRunDetail> {
    return this.http.get<EvaluationRunDetail>(`${this.apiUrl}/evaluation/runs/${runId}`);
  }

  getRunExamples(runId: string, offset = 0, limit = 50): Observable<ExampleResultInfo[]> {
    return this.http.get<ExampleResultInfo[]>(`${this.apiUrl}/evaluation/runs/${runId}/examples`, {
      params: { offset: String(offset), limit: String(limit) },
    });
  }

  cancelRun(runId: string): Observable<EvaluationRunInfo> {
    return this.http.post<EvaluationRunInfo>(`${this.apiUrl}/evaluation/runs/${runId}/cancel`, {});
  }
}
