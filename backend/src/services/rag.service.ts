import { documentStore } from '../models/document.model';
import { aiServiceClient } from './aiservice.client';
import { repositoryService } from './repository.service';
import logger from '../utils/logger';
import type {
  SearchRequest,
  SearchResponse,
  IngestDocumentRequest,
  IngestResponse,
  BatchIngestRequest,
  BatchIngestResponse,
  CollectionStats,
  ChatMessage,
} from '../interfaces/rag.types';
import type { AIServiceIngestRequest, AIServiceSearchRequest } from '../interfaces/ai-service.types';

class RAGService {
  // Ingest a document into a dataset
  async ingestDocument(
    datasetId: string,
    request: IngestDocumentRequest
  ): Promise<IngestResponse> {
    logger.info(`Ingesting document into dataset: ${datasetId}`);

    // Build AI service request
    const aiRequest: AIServiceIngestRequest = {
      content: request.content,
      dataset_id: datasetId,
    };

    // Add optional fields only if provided
    if (request.documentId) aiRequest.document_id = request.documentId;
    if (request.source) aiRequest.source = request.source;
    if (request.tags) aiRequest.tags = request.tags;
    if (request.metadata) aiRequest.metadata = request.metadata;
    if (request.chunkSize) aiRequest.chunk_size = request.chunkSize;
    if (request.chunkOverlap) aiRequest.chunk_overlap = request.chunkOverlap;

    // Call AI service
    logger.debug(`Sending ingest request to AI service: ${JSON.stringify(aiRequest)}`);
    const response = await aiServiceClient.ingest(aiRequest);
    logger.info(`AI service ingest response: success=${response.success}, chunks=${response.chunksCreated}`);

    // Store document reference locally
    if (response.success) {
      documentStore.create({
        datasetId,
        content: request.content,
        source: request.source,
        tags: request.tags,
        metadata: request.metadata,
        chunksCount: response.chunksCreated,
        externalId: response.documentId,
      });
      logger.info(`Document stored locally with ${response.chunksCreated} chunks`);
    }

    return response;
  }

  // Process and ingest a PDF file
  async processPdf(datasetId: string, file: Express.Multer.File): Promise<IngestResponse> {
    logger.info(`Processing PDF for dataset ${datasetId}: ${file.originalname}`);

    // Send PDF to AI service for processing
    const response = await aiServiceClient.processPdf(file, datasetId);

    logger.info(`PDF processed: ${response.documentId}, chunks: ${response.chunksCreated}`);

    // Store document reference locally
    if (response.success) {
      documentStore.create({
        datasetId,
        content: '',
        source: file.originalname,
        chunksCount: response.chunksCreated,
        externalId: response.documentId,
      });
    }

    return response;
  }

  // Batch ingest documents
  async batchIngest(request: BatchIngestRequest): Promise<BatchIngestResponse> {
    const datasetId = request.datasetId;
    logger.info(`Batch ingesting ${request.documents.length} documents`);

    // Transform documents for AI service
    const documents: AIServiceIngestRequest[] = request.documents.map((doc) => {
      const aiDoc: AIServiceIngestRequest = {
        content: doc.content,
        dataset_id: datasetId,
      };

      if (doc.documentId) aiDoc.document_id = doc.documentId;
      if (doc.source) aiDoc.source = doc.source;
      if (doc.tags) aiDoc.tags = doc.tags;
      if (doc.metadata) aiDoc.metadata = doc.metadata;
      if (doc.chunkSize) aiDoc.chunk_size = doc.chunkSize;
      if (doc.chunkOverlap) aiDoc.chunk_overlap = doc.chunkOverlap;

      return aiDoc;
    });

    // Call AI service
    const response = await aiServiceClient.batchIngest(documents, datasetId);

    // Store successful documents locally
    for (const result of response.results) {
      if (result.success && datasetId) {
        documentStore.create({
          datasetId: datasetId,
          content: '',
          chunksCount: result.chunksCreated,
          externalId: result.documentId,
        });
      }
    }

    logger.info(
      `Batch ingest complete: ${response.successful}/${response.totalDocuments} successful`
    );

    return response;
  }

  // Semantic search
  async search(request: SearchRequest): Promise<SearchResponse> {
    logger.info(`Searching: "${request.query}" in dataset: ${request.datasetId || 'all'}`);

    const aiRequest: AIServiceSearchRequest = {
      query: request.query,
      top_k: request.topK || 5,
    };

    if (request.scoreThreshold) aiRequest.score_threshold = request.scoreThreshold;
    if (request.datasetId) {
      aiRequest.filter = { dataset_id: request.datasetId };
    }

    logger.debug(`AI Service search request: ${JSON.stringify(aiRequest)}`);

    const response = await aiServiceClient.search(aiRequest);

    logger.info(`Search returned ${response.totalResults} results`);
    return response;
  }

  // Get collection statistics
  async getStats(): Promise<CollectionStats> {
    logger.info('Fetching collection statistics');
    return aiServiceClient.getStats();
  }

  // RAG Chat - Unified chat for documents and repositories
  async chat(
    query: string,
    datasetId?: string,
    topK: number = 5,
    conversationHistory?: ChatMessage[],
    repositoryId?: string
  ): Promise<{ message: string; sources: any[] }> {
    logger.info(`RAG chat: processing query, repositoryId: ${repositoryId || 'none'}`);

    // Build messages array with conversation history
    const messages: { role: string; content: string }[] = [];

    if (conversationHistory && conversationHistory.length > 0) {
      for (const msg of conversationHistory) {
        messages.push({ role: msg.role, content: msg.content });
      }
    }
    messages.push({ role: 'user', content: query });

    // Repository-based chat - always search the repo
    if (repositoryId) {
      return await this.chatWithRepository(repositoryId, messages, topK);
    }

    // Document-based chat with routing
    return await this.chatWithDocuments(query, datasetId, topK, messages);
  }

  // Chat with repository code (uses agentic AI service)
  private async chatWithRepository(
    repositoryId: string,
    messages: { role: string; content: string }[],
    _topK: number
  ): Promise<{ message: string; sources: any[] }> {
    logger.info(`Chatting with repository (agentic): ${repositoryId}`);

    // Get repository info for system prompt
    const repository = await repositoryService.findById(repositoryId);
    if (!repository) {
      throw new Error('Repository not found');
    }

    // Use the unified chat endpoint from AI service
    const response = await aiServiceClient.agenticChat({
      messages: messages,
      repository_id: repositoryId,
      repo_name: repository.name,
      repo_url: repository.url,
      repo_description: repository.description || undefined,
      temperature: 0.7,
    });

    logger.info(`Repository chat completed. Tool calls: ${response.tool_calls?.length || 0}`);

    return {
      message: response.response,
      sources: response.sources || [],
    };
  }

  // Chat with documents (knowledge base)
  private async chatWithDocuments(
    query: string,
    datasetId?: string,
    topK: number = 5,
    messages: { role: string; content: string }[] = []
  ): Promise<{ message: string; sources: any[] }> {
    // Step 1: Ask LLM if it needs knowledge base
    const routingPrompt = `You are a routing assistant. Decide if the user's query needs information from a knowledge base to be answered properly.

Knowledge base contains: Technical documents, books, and reference materials.

Rules:
- Return "YES" if the query asks for specific information, facts, explanations about topics that might be in documents
- Return "NO" if the query is:
  - A greeting (hi, hello, hey)
  - A casual conversation (how are you, what's up)
  - A general question the LLM can answer without documents (what is 2+2, write a poem)
  - A meta question about the assistant itself (who are you, what can you do)
  - Simple acknowledgments (ok, thanks, sure)

Return ONLY "YES" or "NO". Nothing else.`;

    const routingResponse = await aiServiceClient.chat({
      messages,
      system_prompt: routingPrompt,
      temperature: 0,
      max_tokens: 10,
    });

    const needsKnowledgeBase = routingResponse.message.content.trim().toUpperCase() === 'YES';
    logger.info(`LLM routing decision: needsKnowledgeBase=${needsKnowledgeBase}`);

    // Step 2: If no knowledge base needed, respond directly
    if (!needsKnowledgeBase) {
      logger.info('Responding without knowledge base lookup');

      const directPrompt = `You are a helpful AI assistant. Respond naturally and conversationally to the user.

Instructions:
1. Be friendly and helpful
2. Keep responses concise
3. Consider conversation history for context`;

      const chatResponse = await aiServiceClient.chat({
        messages,
        system_prompt: directPrompt,
        temperature: 0.7,
        max_tokens: 1000,
      });

      return {
        message: chatResponse.message.content,
        sources: [],
      };
    }

    // Step 3: Search knowledge base
    logger.info('Searching knowledge base for relevant documents');
    const searchRequest: AIServiceSearchRequest = {
      query,
      top_k: topK,
    };

    if (datasetId) {
      searchRequest.filter = { dataset_id: datasetId };
    }

    const searchResponse = await aiServiceClient.search(searchRequest);
    logger.info(`Found ${searchResponse.totalResults} relevant documents`);

    // Step 4: Build context from search results
    let context = '';
    let sources: any[] = [];

    if (searchResponse.totalResults > 0) {
      context = searchResponse.results
        .map((result) => result.text)
        .join('\n\n');
      sources = searchResponse.results;
    }

    // Step 5: Generate response with or without context
    const systemPrompt = searchResponse.totalResults > 0
      ? `You are a helpful AI assistant that answers questions and helps users find information.

Context from Knowledge base:
${context}

Instructions:
1. Consider the conversation history to provide contextual answers
2. Response length should be medium - not too long or too short
3. If the context is useful, combine it with your own knowledge for a comprehensive answer
4. If the context isn't relevant to the question, rely on your general knowledge`
      : `You are a helpful AI assistant. The knowledge base didn't have relevant information for this query.

Instructions:
1. Answer using your general knowledge
2. Be helpful and concise
3. Consider the conversation history`;

    const chatResponse = await aiServiceClient.chat({
      messages,
      system_prompt: systemPrompt,
      temperature: 0.7,
      max_tokens: 1000,
    });

    logger.info('RAG chat completed');

    return {
      message: chatResponse.message.content,
      sources,
    };
  }
}

export const ragService = new RAGService();
