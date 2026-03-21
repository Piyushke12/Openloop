import { backendClient } from './backend-client';
import axios from 'axios';
import type {
  Dataset,
  CreateDatasetInput,
  DatasetListResponse,
  IngestDocumentInput,
  IngestDocumentResponse,
} from '@/types';

// Direct backend URL (bypass Vite proxy for file uploads)
const BACKEND_URL = 'http://localhost:6896';

class KnowledgeService {
  // Dataset operations
  async createDataset(input: CreateDatasetInput): Promise<Dataset> {
    const response = await backendClient.post<Dataset>('/datasets', input);
    return response.data;
  }

  async listDatasets(page: number = 1, limit: number = 10): Promise<DatasetListResponse> {
    const response = await backendClient.get<DatasetListResponse>('/datasets', { page, limit });
    return response.data;
  }

  async getDataset(id: string): Promise<Dataset> {
    const response = await backendClient.get<Dataset>(`/datasets/${id}`);
    return response.data;
  }

  async deleteDataset(id: string): Promise<void> {
    await backendClient.delete(`/datasets/${id}`);
  }

  // Document operations
  async ingestDocument(datasetId: string, input: IngestDocumentInput): Promise<IngestDocumentResponse> {
    const response = await backendClient.post<IngestDocumentResponse>(
      `/datasets/${datasetId}/documents`,
      input
    );
    return response.data;
  }

  // PDF upload operation
  async ingestPdf(
    datasetId: string,
    file: File,
    onProgress?: (progress: number) => void
  ): Promise<IngestDocumentResponse> {
    const formData = new FormData();
    formData.append('file', file);

    console.log('Uploading PDF:', file.name, file.type, file.size);

    // Use direct backend URL with CORS to bypass Vite proxy issues
    const response = await axios.post<IngestDocumentResponse>(
      `${BACKEND_URL}/datasets/${datasetId}/documents/upload`,
      formData,
      {
        // Let axios set the Content-Type with boundary automatically
        onUploadProgress: (progressEvent) => {
          if (onProgress && progressEvent.total) {
            const progress = Math.round((progressEvent.loaded * 100) / progressEvent.total);
            onProgress(progress);
          }
        },
      }
    );
    return response.data;
  }

  // Get or create default dataset
  async ensureDataset(name: string = 'default'): Promise<Dataset> {
    const list = await this.listDatasets(1, 100);
    const existing = list.datasets.find((d) => d.name === name);

    if (existing) {
      return existing;
    }

    return this.createDataset({ name, description: 'Default knowledge base' });
  }
}

export const knowledgeService = new KnowledgeService();
