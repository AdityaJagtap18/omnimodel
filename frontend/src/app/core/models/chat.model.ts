export interface DocumentRef {
  id: string;
  name: string;
  fileType: string;
  sizeLabel: string;
}

export interface Citation {
  documentName: string;
  page: number | null;
  snippet: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  contentFormat: 'text' | 'json';
  document?: DocumentRef;
  citations?: Citation[];
  timestamp: string;
}

export interface Conversation {
  id: string;
  title: string;
  updatedAt: string;
  messageCount: number;
  messages: ChatMessage[];
}

export interface CompareResult {
  modelId: string;
  modelLabel: string;
  response: string;
  latencyMs: number;
  tokenCount: number;
  metrics?: {
    exactMatch: number;
    f1: number;
    jsonValidity: number;
  };
}
