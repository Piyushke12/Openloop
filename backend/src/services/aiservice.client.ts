import axios, { AxiosInstance, AxiosError } from 'axios';
import config from '../utils/config';
import logger from '../utils/logger';
import { AIServiceError } from '../middleware/error.middleware';
import type {
  AIServiceHealth,
  AIServiceIngestRequest,
  AIServiceSearchRequest,
  AIServiceChatRequest,
  AIServiceChatResponse,
} from '../interfaces/ai-service.types';
import type {
  IngestResponse,
  BatchIngestResponse,
  SearchResponse,
  CollectionStats,
} from '../interfaces/rag.types';

// Repository types
export interface AddRepositoryRequest {
  url: string;
  name?: string;
  branch?: string;
  description?: string;
}

export interface RepositoryResponse {
  id: string;
  name: string;
  url: string;
  branch: string;
  status: string;
  stats?: {
    files_processed: number;
    entities_created: number;
    vectors_stored: number;
  };
}

export interface CodeSearchRequest {
  query: string;
  repository_id?: string;
  top_k?: number;
  expansion_depth?: number;
  score_threshold?: number;
}

export interface CodeSearchResponse {
  query: string;
  primary_results: Array<{
    id: string;
    score: number;
    payload: Record<string, unknown>;
    source: string;
  }>;
  expanded_results: Array<{
    id: string;
    score: number;
    payload: Record<string, unknown>;
    source: string;
  }>;
  combined_context: string;
  total_tokens_estimate: number;
}

export interface ChatRequest {
  messages: Array<{
    role: string;
    content: string;
  }>;
  repository_id?: string;
  repo_name?: string;
  repo_url?: string;
  repo_description?: string;
  temperature?: number;
}

export interface ChatResponse {
  response: string;
  tool_calls?: Array<{
    tool: string;
    input: Record<string, unknown>;
  }>;
  sources?: Array<{
    file_path: string;
  }>;
}

class AIServiceClient {
  private client: AxiosInstance;

  constructor() {
    this.client = axios.create({
      baseURL: config.aiServiceUrl,
      timeout: config.aiServiceTimeout,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    // Request interceptor for logging
    this.client.interceptors.request.use(
      (request) => {
        logger.debug(`AI Service Request: ${request.method?.toUpperCase()} ${request.url}`);
        return request;
      },
      (error) => Promise.reject(error)
    );

    // Response interceptor for error handling
    this.client.interceptors.response.use(
      (response) => {
        logger.debug(`AI Service Response: ${response.status} ${response.config.url}`);
        return response;
      },
      (error: AxiosError) => {
        const message = error.response?.data
          ? JSON.stringify(error.response.data)
          : error.message;
        logger.error(`AI Service Error: ${message}`);
        return Promise.reject(
          new AIServiceError(`AI Service request failed: ${message}`, error)
        );
      }
    );
  }

  // Health check
  async health(): Promise<AIServiceHealth> {
    const response = await this.client.get<AIServiceHealth>('/health');
    return response.data;
  }

  // Ingest a single document
  async ingest(request: AIServiceIngestRequest): Promise<IngestResponse> {
    const response = await this.client.post<IngestResponse>('/ingest', request);
    return response.data;
  }

  // Batch ingest documents
  async batchIngest(
    documents: AIServiceIngestRequest[],
    datasetId?: string
  ): Promise<BatchIngestResponse> {
    const response = await this.client.post<BatchIngestResponse>('/ingest/batch', {
      documents,
      dataset_id: datasetId,
    });
    return response.data;
  }

  // Semantic search
  async search(request: AIServiceSearchRequest): Promise<SearchResponse> {
    const response = await this.client.post<SearchResponse>('/search', request);
    return response.data;
  }

  // Get collection stats
  async getStats(): Promise<CollectionStats> {
    const response = await this.client.get<CollectionStats>('/ingest/stats');
    return response.data;
  }

  // Delete document
  async deleteDocument(documentId: string): Promise<{ status: string }> {
    const response = await this.client.delete<{ status: string }>(
      `/ingest/document/${documentId}`
    );
    return response.data;
  }

  // Delete dataset
  async deleteDataset(datasetId: string): Promise<{ status: string }> {
    const response = await this.client.delete<{ status: string }>(
      `/ingest/dataset/${datasetId}`
    );
    return response.data;
  }

  // Chat with LLM
  async chat(request: AIServiceChatRequest): Promise<AIServiceChatResponse> {
    const response = await this.client.post<AIServiceChatResponse>('/chat', request, {
      timeout: 120000, // 2 minute timeout for LLM chat
    });
    return response.data;
  }

  // Agentic chat with tools
  async agenticChat(request: ChatRequest): Promise<ChatResponse> {
    const response = await this.client.post<ChatResponse>('/chat', request, {
      timeout: 180000, // 3 minute timeout for agentic chat
    });
    return response.data;
  }

  // Generate a title for a chat based on first user message and response
  async generateChatTitle(userMessage: string, assistantResponse: string): Promise<string> {
    const response = await this.client.post<{ response: string }>('/chat', {
      messages: [
        {
          role: 'system',
          content: 'You are a helpful assistant that generates short, concise chat titles (3-6 words max). Given a user question and assistant response, create an appropriate title. Reply with ONLY the title, no quotes or extra text.',
        },
        {
          role: 'user',
          content: `User: ${userMessage.slice(0, 200)}\n\nAssistant: ${assistantResponse.slice(0, 200)}\n\nGenerate a short title (3-6 words):`,
        },
      ],
      temperature: 0.3,
    }, {
      timeout: 10000, // 10 second timeout for title generation
    });

    // Clean up the title - remove quotes and trim
    const title = response.data.response?.replace(/["']/g, '').trim() || 'New Chat';
    return title.length > 60 ? title.slice(0, 60) + '...' : title;
  }

  // Process and ingest a PDF file
  async processPdf(file: Express.Multer.File, datasetId: string): Promise<IngestResponse> {
    const formData = new FormData();
    const blob = new Blob([new Uint8Array(file.buffer)], { type: 'application/pdf' });
    formData.append('file', blob, file.originalname);
    formData.append('dataset_id', datasetId);

    const response = await this.client.post<IngestResponse>('/ingest/pdf', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 120000, // 2 minute timeout for PDF processing
    });
    return response.data;
  }

  // Repository operations
  async addRepository(request: AddRepositoryRequest): Promise<RepositoryResponse> {
    const response = await this.client.post<RepositoryResponse>('/repositories', request, {
      timeout: 300000, // 5 minute timeout for repository ingestion
    });
    return response.data;
  }

  // Ingest repository (called by worker)
  async ingestRepository(data: {
    repo_id: string;
    repo_name: string;
    repo_url: string;
    branch: string;
  }): Promise<RepositoryResponse> {
    const response = await this.client.post<RepositoryResponse>('/repositories/ingest', data, {
      timeout: 600000, // 10 minute timeout for repository ingestion
    });
    return response.data;
  }

  async deleteRepository(repoId: string): Promise<void> {
    await this.client.delete(`/repositories/${repoId}`);
  }

  async searchCode(request: CodeSearchRequest): Promise<CodeSearchResponse> {
    const response = await this.client.post<CodeSearchResponse>('/repositories/search', request);
    return response.data;
  }

  async getRepoStats(): Promise<CollectionStats> {
    const response = await this.client.get<CollectionStats>('/repositories/stats');
    return response.data;
  }
}

// Export singleton instance
export const aiServiceClient = new AIServiceClient();
