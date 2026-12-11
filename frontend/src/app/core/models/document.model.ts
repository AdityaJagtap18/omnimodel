export type DocumentStatus = 'uploaded' | 'pending' | 'processing' | 'processed' | 'needs_ocr' | 'failed' | 'archived';

export interface DocumentInfo {
  id: string;
  name: string;
  fileType: 'pdf' | 'docx' | 'txt';
  sizeBytes: number;
  status: DocumentStatus;
  uploadedAt: string;
}

export interface DocumentChunkPreview {
  chunkIndex: number;
  pageNumber: number | null;
  text: string;
}

export interface DocumentDetail extends DocumentInfo {
  chunkCount: number;
  chunkPreview: DocumentChunkPreview[];
}
