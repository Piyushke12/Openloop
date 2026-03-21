// AI Service health response
export interface AIServiceHealth {
  status: string;
  version: string;
  components: Record<string, string>;
}

// AI Service ingest request
export interface AIServiceIngestRequest {
  content: string;
  dataset_id?: string;
  document_id?: string;
  source?: string;
  tags?: string[];
  metadata?: Record<string, unknown>;
  chunk_size?: number;
  chunk_overlap?: number;
}

// AI Service search request
export interface AIServiceSearchRequest {
  query: string;
  top_k?: number;
  score_threshold?: number;
  filter?: {
    dataset_id?: string;
    source?: string;
    tags?: string[];
    metadata_filter?: Record<string, unknown>;
  };
}

// AI Service chat request
export interface AIServiceChatRequest {
  messages: { role: string; content: string }[];
  system_prompt?: string;
  temperature?: number;
  max_tokens?: number;
}

// AI Service chat response
export interface AIServiceChatResponse {
  message: { role: string; content: string };
  usage: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
}
