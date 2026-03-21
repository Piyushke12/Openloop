// Dataset entity
export interface Dataset {
  id: string;
  name: string;
  description?: string;
  createdAt: string;
  updatedAt: string;
}

// Dataset creation input
export interface CreateDatasetInput {
  name: string;
  description?: string;
}

// Dataset list response
export interface DatasetListResponse {
  datasets: Dataset[];
  total: number;
  page: number;
  limit: number;
}

// Document ingestion input
export interface IngestDocumentInput {
  content: string;
  documentId?: string;
  source?: string;
  tags?: string[];
  metadata?: Record<string, unknown>;
  chunkSize?: number;
  chunkOverlap?: number;
}

// Chunk info from response
export interface ChunkInfo {
  chunkId: string;
  chunkIndex: number;
  charCount: number;
}

// Document ingestion response
export interface IngestDocumentResponse {
  success: boolean;
  documentId: string;
  chunksCreated: number;
  chunks: ChunkInfo[];
  message: string;
}

// Document entity
export interface Document {
  id: string;
  datasetId: string;
  source?: string;
  status: 'pending' | 'processed' | 'failed';
  chunksCount: number;
  createdAt: string;
}
