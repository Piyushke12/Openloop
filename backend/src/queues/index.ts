import { Queue } from 'bullmq';
import config from '../utils/config';
import logger from '../utils/logger';

// Parse Redis URL for BullMQ connection options
const redisUrl = config.redisUrl;
const host = redisUrl.replace('redis://', '').split(':')[0] || 'localhost';
const port = parseInt(redisUrl.split(':')[2] || '6379');

// Redis connection options for BullMQ
const connectionOptions = {
  host,
  port,
  maxRetriesPerRequest: null as null,
};

// Job data types
export interface RepositoryIngestionJobData {
  repoId: string;
  repoName: string;
  repoUrl: string;
  branch: string;
}

export interface RepositoryIngestionJobResult {
  repoId: string;
  status: 'ready' | 'failed';
  stats?: {
    files_processed: number;
    entities_created: number;
    vectors_stored: number;
  };
  error?: string;
}

// Queue name
export const QUEUE_NAMES = {
  REPOSITORY_INGESTION: 'repository-ingestion',
} as const;

// Create the queue with connection options
export const repositoryIngestionQueue = new Queue<RepositoryIngestionJobData>(
  QUEUE_NAMES.REPOSITORY_INGESTION,
  {
    connection: connectionOptions,
    defaultJobOptions: {
      attempts: 3,
      backoff: {
        type: 'exponential',
        delay: 5000,
      },
      removeOnComplete: {
        count: 100,
        age: 24 * 3600,
      },
      removeOnFail: {
        count: 50,
        age: 7 * 24 * 3600,
      },
    },
  }
);

// Log queue events
repositoryIngestionQueue.on('error', (error: Error) => {
  logger.error('Queue error:', { message: error.message, stack: error.stack });
});

repositoryIngestionQueue.on('waiting', (job) => {
  logger.debug(`Job ${job.id} waiting`);
});

// Graceful shutdown helper
export async function closeQueue(): Promise<void> {
  await repositoryIngestionQueue.close();
  logger.info('Queue connections closed');
}
