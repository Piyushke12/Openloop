import dotenv from 'dotenv';
import path from 'path';

// Load environment variables
dotenv.config({ path: path.resolve(__dirname, '../.env') });

import { createRepositoryIngestionWorker } from './workers/repository.processor';
import prisma from './db/prisma';
import logger from './utils/logger';

/**
 * Worker Service
 *
 * Manages all background workers. Which workers run is controlled
 * by environment variables.
 *
 * Example usage:
 *   ENABLE_REPO_WORKER=true npm run dev:worker
 *   ENABLE_REPO_WORKER=true ENABLE_EMAIL_WORKER=true npm run dev:worker
 */

class WorkerService {
  private workers: Array<{ name: string; stop: () => Promise<void> }> = [];
  private isShuttingDown = false;

  async start(): Promise<void> {
    logger.info('[WorkerService] Starting workers...');

    const enableRepoWorker = process.env.ENABLE_REPO_WORKER === 'true';

    if (enableRepoWorker) {
      logger.info('[WorkerService] Starting repository ingestion worker...');
      const worker = createRepositoryIngestionWorker();
      worker.start(); // Start the polling worker
      this.workers.push({
        name: 'repository-ingestion',
        stop: async () => {
          await worker.close();
        },
      });
    }

    if (this.workers.length === 0) {
      logger.warn('[WorkerService] No workers enabled. Set ENABLE_*_WORKER=true to start workers.');
      logger.info('[WorkerService] Available workers: ENABLE_REPO_WORKER');
      process.exit(1);
    }

    logger.info(`[WorkerService] ${this.workers.length} worker(s) started`);

    // Setup shutdown handlers
    process.on('SIGINT', () => this.shutdown());
    process.on('SIGTERM', () => this.shutdown());

    // Handle uncaught exceptions
    process.on('uncaughtException', (error) => {
      logger.error('[WorkerService] Uncaught exception:', error);
      this.shutdown();
    });

    process.on('unhandledRejection', (reason) => {
      logger.error('[WorkerService] Unhandled rejection:', reason);
    });
  }

  async shutdown(): Promise<void> {
    if (this.isShuttingDown) {
      logger.info('[WorkerService] Shutdown already in progress...');
      return;
    }

    this.isShuttingDown = true;
    logger.info('[WorkerService] Shutting down gracefully...');

    try {
      // Stop all workers
      for (const worker of this.workers) {
        logger.info(`[WorkerService] Stopping ${worker.name} worker...`);
        await worker.stop();
      }

      // Disconnect from database
      await prisma.$disconnect();

      logger.info('[WorkerService] Shutdown complete');
      process.exit(0);
    } catch (error) {
      logger.error('[WorkerService] Error during shutdown:', error);
      process.exit(1);
    }
  }
}

// Start the worker service
const workerService = new WorkerService();
workerService.start();
