import express from 'express';
import cors from 'cors';
import config from './utils/config';
import logger from './utils/logger';
import { errorHandler, notFoundHandler } from './middleware/error.middleware';
import { requestLogger } from './middleware/requestLogger';
import { datasetRoutes, ragRoutes, ragDatasetRoutes, repositoryRoutes } from './routes';
import chatRoutes from './routes/chat.routes';
import { aiServiceClient } from './services/aiservice.client';

const app = express();

// Middleware
app.use(cors());

// Request logging - log raw headers
app.use((req, _res, next) => {
  logger.info(`${req.method} ${req.path}`);
  console.log('Request Content-Type:', req.headers['content-type']);
  next();
});

// Request/Response logging middleware (detailed logging)
app.use(requestLogger);

// Health check endpoint (before body parsers)
app.get('/health', async (_req, res) => {
  try {
    const aiHealth = await aiServiceClient.health();
    res.json({
      status: 'healthy',
      version: '1.0.0',
      components: {
        backend: 'running',
        aiService: aiHealth.status,
      },
    });
  } catch (error) {
    res.status(503).json({
      status: 'degraded',
      version: '1.0.0',
      components: {
        backend: 'running',
        aiService: 'unavailable',
      },
    });
  }
});

// Mount upload routes FIRST (before any body parsers)
// This ensures multer can process multipart data before JSON parser touches it
app.use('/datasets', ragDatasetRoutes);

// JSON body parser for other routes (AFTER file upload routes)
app.use(express.json({ limit: '10mb' }));
app.use(express.urlencoded({ extended: true }));

// API Routes that need JSON parsing
app.use('/datasets', datasetRoutes);
app.use('/rag', ragRoutes);
app.use('/repositories', repositoryRoutes);
app.use('/chats', chatRoutes);

// Root endpoint
app.get('/', (_req, res) => {
  res.json({
    service: 'backend-api',
    version: '1.0.0',
    endpoints: {
      health: '/health',
      datasets: '/datasets',
      search: '/rag/search',
      stats: '/rag/stats',
      repositories: '/repositories',
    },
  });
});

// 404 handler
app.use(notFoundHandler);

// Error handler
app.use(errorHandler);

// Start server
const server = app.listen(config.port, () => {
  logger.info(`Server running on port ${config.port}`);
  logger.info(`Environment: ${config.nodeEnv}`);
  logger.info(`AI Service URL: ${config.aiServiceUrl}`);
});

// Graceful shutdown
process.on('SIGTERM', () => {
  logger.info('SIGTERM received, shutting down gracefully');
  server.close(() => {
    logger.info('Server closed');
    process.exit(0);
  });
});

process.on('SIGINT', () => {
  logger.info('SIGINT received, shutting down gracefully');
  server.close(() => {
    logger.info('Server closed');
    process.exit(0);
  });
});

export default app;
