import dotenv from 'dotenv';
import path from 'path';

dotenv.config({ path: path.resolve(__dirname, '../.env') });

import prisma from './db/prisma';
import logger from './utils/logger';
import { LoopWorker } from './loops/loop.worker';

class WorkerService {
  private loopWorker: LoopWorker | null = null;
  private isShuttingDown = false;

  async start(): Promise<void> {
    logger.info('[WorkerService] starting...');

    if (!process.env.ENABLE_LOOP_WORKER || process.env.ENABLE_LOOP_WORKER !== 'true') {
      logger.warn('[WorkerService] ENABLE_LOOP_WORKER not set. Set ENABLE_LOOP_WORKER=true to start the loop worker.');
      process.exit(1);
    }

    this.loopWorker = new LoopWorker();
    this.loopWorker.start();
    logger.info('[WorkerService] LoopWorker started');

    process.on('SIGINT', () => this.shutdown());
    process.on('SIGTERM', () => this.shutdown());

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
      if (this.loopWorker) await this.loopWorker.stop();
      await prisma.$disconnect();
      logger.info('[WorkerService] Shutdown complete');
      process.exit(0);
    } catch (error) {
      logger.error('[WorkerService] Error during shutdown:', error);
      process.exit(1);
    }
  }
}

const workerService = new WorkerService();
workerService.start();
