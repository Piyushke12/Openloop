import express from 'express';
import cors from 'cors';
import config from './utils/config';
import logger from './utils/logger';
import { errorHandler, notFoundHandler } from './middleware/error.middleware';
import { requestLogger } from './middleware/requestLogger';
import loopsRoutes from './routes/loops.routes';
import chatRoutes from './chat/chat.routes';

const app = express();

app.use(cors());
app.use(requestLogger);

app.get('/health', (_req, res) => {
  res.json({ status: 'healthy', version: '2.0.0', service: 'loop-engineering' });
});

app.use(express.json({ limit: '10mb' }));
app.use(express.urlencoded({ extended: true }));

app.use('/loops', loopsRoutes);
app.use('/chats', chatRoutes);

app.get('/', (_req, res) => {
  res.json({
    service: 'loop-engineering',
    version: '2.0.0',
    endpoints: {
      health: '/health',
      loops: '/loops',
      chats: '/chats',
    },
  });
});

app.use(notFoundHandler);
app.use(errorHandler);

const server = app.listen(config.port, () => {
  logger.info(`Server running on port ${config.port}`);
  logger.info(`Environment: ${config.nodeEnv}`);
});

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
