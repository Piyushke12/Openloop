import { z } from 'zod';

export const ingestDocumentSchema = z.object({
  content: z.string().min(1, 'Content is required'),
  documentId: z.string().optional(),
  source: z.string().max(255).optional(),
  tags: z.array(z.string()).optional(),
  metadata: z.record(z.unknown()).optional(),
  chunkSize: z.number().int().min(100).max(10000).optional(),
  chunkOverlap: z.number().int().min(0).max(1000).optional(),
});

export const batchIngestSchema = z.object({
  documents: z.array(ingestDocumentSchema).min(1, 'At least one document is required'),
});

export const searchQuerySchema = z.object({
  query: z.string().min(1, 'Query is required'),
  datasetId: z.string().uuid().optional(),
  topK: z.string().regex(/^\d+$/).optional().transform((val) => val ? Number(val) : undefined),
  scoreThreshold: z.string().regex(/^\d*\.?\d+$/).optional().transform((val) => val ? parseFloat(val) : undefined),
});

export const searchBodySchema = z.object({
  query: z.string().min(1, 'Query is required'),
  datasetId: z.string().uuid().optional(),
  topK: z.number().int().min(1).max(100).optional(),
  scoreThreshold: z.number().min(0).max(1).optional(),
});

export const ragDatasetParamsSchema = z.object({
  datasetId: z.string().uuid('Invalid dataset ID'),
});
