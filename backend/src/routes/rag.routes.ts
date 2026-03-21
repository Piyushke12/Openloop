import { Router } from 'express';
import multer from 'multer';
import { ragController } from '../controllers/rag.controller';
import { validate } from '../middleware/validation.middleware';
import {
  ingestDocumentSchema,
  batchIngestSchema,
  // searchQuerySchema,
  searchBodySchema,
  ragDatasetParamsSchema,
} from '../validations/rag.schema';

// Configure multer for file uploads
const upload = multer({
  storage: multer.memoryStorage(),
  limits: {
    fileSize: 50 * 1024 * 1024, // 50MB limit
  },
  fileFilter: (_req, file, cb) => {
    if (file.mimetype === 'application/pdf') {
      cb(null, true);
    } else {
      cb(new Error('Only PDF files are allowed'));
    }
  },
});

// Router for dataset-scoped operations (mounted under /datasets)
const datasetRouter = Router({ mergeParams: true });

// POST /:datasetId/documents - Ingest a document
datasetRouter.post(
  '/:datasetId/documents',
  validate(ragDatasetParamsSchema, 'params'),
  validate(ingestDocumentSchema),
  ragController.ingestDocument.bind(ragController)
);

// POST /:datasetId/documents/upload - Upload and ingest a PDF
datasetRouter.post(
  '/:datasetId/documents/upload',
  validate(ragDatasetParamsSchema, 'params'),
  (req, res, next): void => {
    console.log('Upload request received:', req.headers['content-type']);
    console.log('Request body before multer:', req.body);
    upload.single('file')(req, res, (err) => {
      if (err) {
        console.error('Multer error:', err);
        res.status(400).json({
          success: false,
          error: {
            message: err.message || 'File upload failed',
            code: 'UploadError',
          },
        });
        return;
      }
      console.log('Multer processed. req.file:', req.file);
      next();
    });
  },
  ragController.uploadPdf.bind(ragController)
);

// POST /:datasetId/documents/batch - Batch ingest documents
datasetRouter.post(
  '/:datasetId/documents/batch',
  validate(ragDatasetParamsSchema, 'params'),
  validate(batchIngestSchema),
  ragController.batchIngest.bind(ragController)
);

// Router for RAG operations (mounted under /rag)
const router = Router();

// GET /rag/search - Search documents (query params)
router.get(
  '/search',
  // validate(searchQuerySchema, 'query'),
  ragController.search.bind(ragController)
);

// POST /rag/search - Search documents (body)
router.post(
  '/search',
  validate(searchBodySchema),
  ragController.searchPost.bind(ragController)
);

// GET /rag/stats - Get collection statistics
router.get('/stats', ragController.getStats.bind(ragController));

// POST /rag/chat - RAG chat with LLM
router.post('/chat', ragController.chat.bind(ragController));

export { datasetRouter };
export default router;
