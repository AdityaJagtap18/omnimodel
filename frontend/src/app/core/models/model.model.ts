export type ModelSource = 'huggingface' | 'local';
export type DeploymentStatus = 'deployed' | 'ready' | 'retired' | 'failed';
export type ModelKind = 'base' | 'trained';

export interface BaseModelInfo {
  id: string;
  name: string;
  family: string;
  parameterCount: string;
  quantization: string;
  source: ModelSource;
  sourceRef: string;
  contextWindow: number;
  addedAt: string;
}

export interface TrainedModelInfo {
  id: string;
  name: string;
  baseModelId: string;
  baseModelName: string;
  method: string;
  sizeOnDisk: string;
  evalF1: number;
  status: DeploymentStatus;
  experimentId: string;
  createdAt: string;
  version: string;
  versionHistory: ModelVersionEntry[];
}

export interface ModelVersionEntry {
  version: string;
  createdAt: string;
  note: string;
  status: DeploymentStatus;
}

export interface ModelOption {
  id: string;
  label: string;
  kind: ModelKind;
  sublabel?: string;
}
