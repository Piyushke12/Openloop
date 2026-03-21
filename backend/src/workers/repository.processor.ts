import prisma from '../db/prisma';
import { aiServiceClient } from '../services/aiservice.client';
import config from '../utils/config';
import logger from '../utils/logger';

const POLLING_INTERVAL_MS = 5000; // Poll every 5 seconds

export interface RepositoryIngestionJobData {
  repoId: string;
  repoName: string;
  repoUrl: string;
  branch: string;
}

class RepositoryPollingWorker {
  private intervalId: NodeJS.Timeout | null = null;
  private isProcessing = false;
  private isShuttingDown = false;

  start(): void {
    logger.info('[RepoWorker] Starting database polling worker...');
    logger.info(`[RepoWorker] Polling interval: ${POLLING_INTERVAL_MS}ms`);
    logger.info(`[RepoWorker] AI Service URL: ${config.aiServiceUrl}`);

    // Start polling
    this.poll();
    this.intervalId = setInterval(() => this.poll(), POLLING_INTERVAL_MS);

    logger.info('[RepoWorker] Worker started and listening for queued repositories');
  }

  async stop(): Promise<void> {
    logger.info('[RepoWorker] Stopping worker...');
    this.isShuttingDown = true;

    if (this.intervalId) {
      clearInterval(this.intervalId);
      this.intervalId = null;
    }

    // Wait for current processing to complete
    while (this.isProcessing) {
      logger.info('[RepoWorker] Waiting for current job to complete...');
      await new Promise(resolve => setTimeout(resolve, 1000));
    }

    logger.info('[RepoWorker] Worker stopped');
  }

  private async poll(): Promise<void> {
    if (this.isProcessing || this.isShuttingDown) {
      return;
    }

    try {
      // Find and lock a queued repository
      const repository = await this.findAndLockQueuedRepository();

      if (repository) {
        this.isProcessing = true;
        try {
          await this.processRepository(repository);
        } finally {
          this.isProcessing = false;
        }
      }
    } catch (error) {
      logger.error('[RepoWorker] Error during polling:', error);
    }
  }

  private async findAndLockQueuedRepository() {
    // Use a transaction to find and update atomically
    // This prevents multiple workers from picking up the same job
    const result = await prisma.$transaction(async (tx) => {
      // Find a queued repository
      const queuedRepo = await tx.repository.findFirst({
        where: { status: 'queued' },
        orderBy: { createdAt: 'asc' }, // Process oldest first
      });

      if (!queuedRepo) {
        return null;
      }

      // Mark as processing
      const updated = await tx.repository.update({
        where: { id: queuedRepo.id },
        data: {
          status: 'processing',
          updatedAt: new Date(),
        },
      });

      return updated;
    });

    if (result) {
      logger.info(`[RepoWorker] Found and locked queued repository: ${result.id} (${result.name})`);
    }

    return result;
  }

  private async processRepository(repo: { id: string; name: string; url: string }): Promise<void> {
    const { id: repoId, name: repoName, url: repoUrl } = repo;

    logger.info(`\n[RepoWorker] =========================================`);
    logger.info(`[RepoWorker] Starting repository ingestion`);
    logger.info(`[RepoWorker] Repository: ${repoName}`);
    logger.info(`[RepoWorker] ID: ${repoId}`);
    logger.info(`[RepoWorker] URL: ${repoUrl}`);
    logger.info(`[RepoWorker] =========================================\n`);

    try {
      // Step 1: Call AI service to ingest the repository
      logger.info(`[RepoWorker] Calling AI service to ingest repository...`);
      logger.info(`[RepoWorker] AI Service URL: ${config.aiServiceUrl}`);
      const startTime = Date.now();

      const result = await aiServiceClient.ingestRepository({
        repo_id: repoId,
        repo_name: repoName,
        repo_url: repoUrl,
        branch: 'main',
      });

      const duration = Date.now() - startTime;
      logger.info(`[RepoWorker] AI service completed in ${duration}ms`);
      logger.info(`[RepoWorker] Files processed: ${result.stats?.files_processed || 0}`);
      logger.info(`[RepoWorker] Entities created: ${result.stats?.entities_created || 0}`);
      logger.info(`[RepoWorker] Vectors stored: ${result.stats?.vectors_stored || 0}`);

      // Step 2: Update status to ready with stats
      logger.info(`[RepoWorker] Updating database status to 'ready'...`);
      await prisma.repository.update({
        where: { id: repoId },
        data: {
          status: 'ready',
          fileCount: result.stats?.files_processed || 0,
          chunksCount: result.stats?.vectors_stored || 0,
        },
      });
      logger.info(`[RepoWorker] Database updated to ready`);

      logger.info(`\n[RepoWorker] =========================================`);
      logger.info(`[RepoWorker] ✓✓✓ SUCCESS ✓✓✓`);
      logger.info(`[RepoWorker] Repository ${repoName} ingested successfully`);
      logger.info(`[RepoWorker] =========================================\n`);

    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'Unknown error';
      const errorStack = error instanceof Error ? error.stack : '';

      logger.error(`\n[RepoWorker] =========================================`);
      logger.error(`[RepoWorker] ✗✗✗ FAILED ✗✗✗`);
      logger.error(`[RepoWorker] Repository: ${repoName}`);
      logger.error(`[RepoWorker] Error: ${errorMessage}`);
      if (errorStack) {
        logger.error(`[RepoWorker] Stack: ${errorStack}`);
      }
      logger.error(`[RepoWorker] =========================================\n`);

      // Update status to failed
      logger.info(`[RepoWorker] Updating database status to 'failed'...`);
      try {
        await prisma.repository.update({
          where: { id: repoId },
          data: {
            status: 'failed',
            errorMessage,
          },
        });
        logger.info(`[RepoWorker] Database updated to failed`);
      } catch (dbError) {
        logger.error(`[RepoWorker] Failed to update database status:`, dbError);
      }
    }
  }
}

// Singleton instance
const worker = new RepositoryPollingWorker();

export function createRepositoryIngestionWorker() {
  return {
    close: () => worker.stop(),
    start: () => worker.start(),
  };
}

export { RepositoryPollingWorker };
