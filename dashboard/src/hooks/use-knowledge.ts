import { useState, useCallback } from 'react';
import { knowledgeService } from '@/services';
import type { Dataset, IngestDocumentInput, IngestDocumentResponse } from '@/types';

interface UseKnowledgeState {
  dataset: Dataset | null;
  isLoading: boolean;
  error: string | null;
  success: string | null;
}

interface UseKnowledgeReturn extends UseKnowledgeState {
  initialize: () => Promise<void>;
  ingestDocument: (input: IngestDocumentInput) => Promise<IngestDocumentResponse | null>;
  ingestPdf: (file: File, onProgress?: (progress: number) => void) => Promise<IngestDocumentResponse | null>;
  clearMessages: () => void;
}

export function useKnowledge(): UseKnowledgeReturn {
  const [state, setState] = useState<UseKnowledgeState>({
    dataset: null,
    isLoading: false,
    error: null,
    success: null,
  });

  const initialize = useCallback(async () => {
    setState((prev) => ({ ...prev, isLoading: true, error: null }));
    try {
      const dataset = await knowledgeService.ensureDataset('default');
      setState((prev) => ({ ...prev, dataset, isLoading: false }));
    } catch (error) {
      setState((prev) => ({
        ...prev,
        isLoading: false,
        error: error instanceof Error ? error.message : 'Failed to initialize dataset',
      }));
    }
  }, []);

  const ingestDocument = useCallback(
    async (input: IngestDocumentInput): Promise<IngestDocumentResponse | null> => {
      if (!state.dataset) {
        setState((prev) => ({ ...prev, error: 'Dataset not initialized' }));
        return null;
      }

      setState((prev) => ({ ...prev, isLoading: true, error: null, success: null }));

      try {
        const response = await knowledgeService.ingestDocument(state.dataset.id, input);
        setState((prev) => ({
          ...prev,
          isLoading: false,
          success: `Document ingested successfully! Created ${response.chunksCreated} chunks.`,
        }));
        return response;
      } catch (error) {
        setState((prev) => ({
          ...prev,
          isLoading: false,
          error: error instanceof Error ? error.message : 'Failed to ingest document',
        }));
        return null;
      }
    },
    [state.dataset]
  );

  const ingestPdf = useCallback(
    async (file: File, onProgress?: (progress: number) => void): Promise<IngestDocumentResponse | null> => {
      if (!state.dataset) {
        setState((prev) => ({ ...prev, error: 'Dataset not initialized' }));
        return null;
      }

      setState((prev) => ({ ...prev, isLoading: true, error: null, success: null }));

      try {
        const response = await knowledgeService.ingestPdf(state.dataset.id, file, onProgress);
        setState((prev) => ({
          ...prev,
          isLoading: false,
          success: `PDF processed successfully! Created ${response.chunksCreated} chunks from ${response.documentId}.`,
        }));
        return response;
      } catch (error) {
        setState((prev) => ({
          ...prev,
          isLoading: false,
          error: error instanceof Error ? error.message : 'Failed to process PDF',
        }));
        return null;
      }
    },
    [state.dataset]
  );

  const clearMessages = useCallback(() => {
    setState((prev) => ({ ...prev, error: null, success: null }));
  }, []);

  return {
    ...state,
    initialize,
    ingestDocument,
    ingestPdf,
    clearMessages,
  };
}
