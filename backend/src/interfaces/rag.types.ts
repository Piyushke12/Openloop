// Search request from frontend
export interface SearchRequest {
  query: string;
  datasetId?: string;
  topK?: number;
  scoreThreshold?: number;
}

// Search filter for AI service
export interface SearchFilter {
  dataset_id?: string;
  source?: string;
  tags?: string[];
  metadata_filter?: Record<string, unknown>;
}

// Single search result from AI service
export interface SearchResult {
  id: string;
  text: string;
  score: number;
  metadata: Record<string, unknown>;
}

// Search response to frontend
export interface SearchResponse {
  query: string;
  results: SearchResult[];
  totalResults: number;
  searchTimeMs?: number;
}

// Document ingestion request from frontend
export interface IngestDocumentRequest {
  content: string;
  documentId?: string;
  source?: string;
  tags?: string[];
  metadata?: Record<string, unknown>;
  chunkSize?: number;
  chunkOverlap?: number;
}

// Chunk info from AI service
export interface ChunkInfo {
  chunkId: string;
  chunkIndex: number;
  charCount: number;
}

// Ingest response from AI service
export interface IngestResponse {
  success: boolean;
  documentId: string;
  chunksCreated: number;
  chunks: ChunkInfo[];
  message: string;
}

// Batch ingest request
export interface BatchIngestRequest {
  documents: IngestDocumentRequest[];
  datasetId?: string;
}

// Batch ingest response
export interface BatchIngestResponse {
  success: boolean;
  totalDocuments: number;
  successful: number;
  failed: number;
  results: IngestResponse[];
  errors: Array<{
    index: number;
    error: string;
  }>;
}

// Collection stats
export interface CollectionStats {
  collectionName: string;
  vectorCount: number;
  vectorSize: number;
  distanceMetric: string;
  exists: boolean;
}

// Chat message for conversation history
export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

// Chat request from frontend
export interface ChatRequest {
  query: string;
  datasetId?: string;
  repositoryId?: string;
  topK?: number;
  messages?: ChatMessage[];
}
