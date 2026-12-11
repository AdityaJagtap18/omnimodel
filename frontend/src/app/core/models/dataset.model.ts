export type ValidationStatus = 'valid' | 'warnings' | 'invalid' | 'processing';

export interface DatasetInfo {
  id: string;
  name: string;
  type: string;
  sampleCount: number | null;
  format: string;
  sizeOnDisk: string;
  createdAt: string;
  validationStatus: ValidationStatus;
}
