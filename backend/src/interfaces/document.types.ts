// Document entity (stored in backend DB for reference)
export interface Document {
  id: string;
  datasetId: string;
  externalId?: string; // AI service document ID
  source?: string;
  status: 'pending' | 'processed' | 'failed';
  chunksCount: number;
  createdAt: Date;
  updatedAt: Date;
}

// Document creation payload
export interface CreateDocumentInput {
  datasetId: string;
  content: string;
  source?: string;
  tags?: string[];
  metadata?: Record<string, unknown>;
}

// Document response
export interface DocumentResponse {
  id: string;
  datasetId: string;
  source?: string;
  status: string;
  chunksCount: number;
  createdAt: Date;
}
