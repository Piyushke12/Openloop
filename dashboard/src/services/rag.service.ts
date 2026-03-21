import { backendClient } from './backend-client';
import type { SearchRequest, SearchResponse, ChatRequest, ChatResponse } from '@/types';

class RAGService {
  async search(request: SearchRequest): Promise<SearchResponse> {
    const params: Record<string, string | number | undefined> = {
      query: request.query,
    };

    if (request.datasetId) params.datasetId = request.datasetId;
    if (request.topK) params.topK = request.topK;
    if (request.scoreThreshold) params.scoreThreshold = request.scoreThreshold;

    const response = await backendClient.get<SearchResponse>('/rag/search', params);
    return response.data;
  }

  async searchPost(request: SearchRequest): Promise<SearchResponse> {
    const response = await backendClient.post<SearchResponse>('/rag/search', request);
    return response.data;
  }

  async getStats(): Promise<{
    collectionName: string;
    vectorCount: number;
    vectorSize: number;
    distanceMetric: string;
    exists: boolean;
  }> {
    const response = await backendClient.get<{
      collectionName: string;
      vectorCount: number;
      vectorSize: number;
      distanceMetric: string;
      exists: boolean;
    }>('/rag/stats');
    return response.data;
  }

  async chat(request: ChatRequest): Promise<ChatResponse> {
    const response = await backendClient.post<ChatResponse>('/rag/chat', request);
    return response.data;
  }
}

export const ragService = new RAGService();
