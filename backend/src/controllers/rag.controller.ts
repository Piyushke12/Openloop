import { Request, Response, NextFunction } from 'express';
import { ragService } from '../services/rag.service';
import logger from '../utils/logger';
import type { SearchRequest } from '../interfaces/rag.types';

class RAGController {
  // POST /datasets/:datasetId/documents
  async ingestDocument(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const datasetId = req.params.datasetId as string;
      const result = await ragService.ingestDocument(datasetId, req.body);

      logger.info(`Document ingested into dataset ${datasetId}: ${result.documentId}`);

      res.status(201).json({
        success: true,
        data: result,
      });
    } catch (error) {
      next(error);
    }
  }

  // POST /datasets/:datasetId/documents/upload - Upload and ingest a PDF
  async uploadPdf(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const datasetId = req.params.datasetId as string;
      const file = req.file;

      if (!file) {
        res.status(400).json({
          success: false,
          error: {
            message: 'No PDF file provided',
            code: 'ValidationError',
          },
        });
        return;
      }

      logger.info(`Processing PDF upload for dataset ${datasetId}: ${file.originalname}`);

      const result = await ragService.processPdf(datasetId, file);

      logger.info(`PDF processed successfully: ${result.documentId}`);

      res.status(201).json({
        success: true,
        data: result,
      });
    } catch (error) {
      next(error);
    }
  }

  // POST /datasets/:datasetId/documents/batch
  async batchIngest(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const datasetId = req.params.datasetId as string;
      const result = await ragService.batchIngest({
        documents: req.body.documents,
        datasetId: datasetId,
      });

      logger.info(
        `Batch ingest into dataset ${datasetId}: ${result.successful}/${result.totalDocuments}`
      );

      res.status(201).json({
        success: result.success,
        data: result,
      });
    } catch (error) {
      next(error);
    }
  }

  // GET /rag/search
  async search(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const query = req.query.query as string;
      const datasetId = req.query.datasetId as string | undefined;
      const topK = req.query.topK ? parseInt(req.query.topK as string) : undefined;
      const scoreThreshold = req.query.scoreThreshold ? parseFloat(req.query.scoreThreshold as string) : undefined;

      const searchRequest: SearchRequest = {
        query,
        datasetId,
        topK,
        scoreThreshold,
      };

      const result = await ragService.search(searchRequest);

      logger.info(`Search completed: ${result.totalResults} results`);

      res.status(200).json({
        success: true,
        data: result,
      });
    } catch (error) {
      next(error);
    }
  }

  // POST /rag/search (for complex queries)
  async searchPost(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const result = await ragService.search(req.body);

      logger.info(`Search completed: ${result.totalResults} results`);

      res.status(200).json({
        success: true,
        data: result,
      });
    } catch (error) {
      next(error);
    }
  }

  // GET /rag/stats
  async getStats(_req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const stats = await ragService.getStats();

      res.status(200).json({
        success: true,
        data: stats,
      });
    } catch (error) {
      next(error);
    }
  }

  // POST /rag/chat - RAG chat with LLM
  async chat(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const { query, datasetId, repositoryId, topK = 5, messages } = req.body;

      logger.info(`RAG chat query: "${query}" repositoryId: ${repositoryId || 'none'}`);

      const result = await ragService.chat(query, datasetId, topK, messages, repositoryId);

      logger.info(`RAG chat completed`);

      res.status(200).json({
        success: true,
        data: result,
      });
    } catch (error) {
      next(error);
    }
  }
}

export const ragController = new RAGController();
