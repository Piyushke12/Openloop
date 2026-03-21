// Message role
export type MessageRole = 'user' | 'assistant';

// Chat message
export interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  timestamp: Date;
  sources?: SearchResult[];
}

// Search result from RAG
export interface SearchResult {
  id: string;
  text: string;
  score: number;
  metadata: Record<string, unknown>;
}

// Search response
export interface SearchResponse {
  query: string;
  results: SearchResult[];
  totalResults: number;
  searchTimeMs?: number;
}

// Search request
export interface SearchRequest {
  query: string;
  datasetId?: string;
  topK?: number;
  scoreThreshold?: number;
}

// Conversation state
export interface Conversation {
  id: string;
  title: string;
  messages: ChatMessage[];
  createdAt: Date;
  updatedAt: Date;
}

// Chat message for API (simplified format)
export interface ChatMessageAPI {
  role: 'user' | 'assistant';
  content: string;
}

// Chat request for RAG
export interface ChatRequest {
  query: string;
  datasetId?: string;
  topK?: number;
  messages?: ChatMessageAPI[];  // Conversation history
}

// Chat response from RAG
export interface ChatResponse {
  message: string;
  sources: SearchResult[];
}
