import prisma from '../db/prisma';
import logger from '../utils/logger';
import config from '../utils/config';
import { LoopRunner } from './runner';
import { createEngine } from './engine';

/**
 * Polls the DB for LoopSessions with status='running' and spawns a LoopRunner
 * for each. One runner per session, tracked in a Map. Matches the existing
 * DB-polling worker pattern in the codebase.
 */
export class LoopWorker {
  private pollTimer: NodeJS.Timeout | null = null;
  private runners = new Map<string, LoopRunner>();
  private isShuttingDown = false;
  private engine = createEngine(
    config.loopEngine,
    config.loopEngine === 'pi'
      ? { provider: config.llmProvider, model: config.llmModel, apiKey: config.llmApiKey }
      : {
          baseUrl: config.llmApiUrl.replace(/\/v1\/?$/, '/') || 'https://grid.ai.juspay.net/',
          authToken: config.llmApiKey,
          model: config.loopModel,
        }
  );

  start(): void {
    logger.info('[LoopWorker] starting, polling for running sessions every 3s');
    this.pollTimer = setInterval(() => this.poll().catch(e => logger.error('[LoopWorker] poll error', e)), 3000);
  }

  async stop(): Promise<void> {
    this.isShuttingDown = true;
    if (this.pollTimer) clearInterval(this.pollTimer);
    // Abort all running iterations
    for (const [id, runner] of this.runners) {
      runner.abort();
      await prisma.loopSession.update({ where: { id }, data: { status: 'stopped' } }).catch(() => {});
    }
    // Wait for runners to settle
    await new Promise(r => setTimeout(r, 2000));
    logger.info('[LoopWorker] stopped');
  }

  private async poll(): Promise<void> {
    if (this.isShuttingDown) return;
    const sessions = await prisma.loopSession.findMany({
      where: { status: 'running' },
    });
    for (const session of sessions) {
      if (this.runners.has(session.id)) continue; // already running
      this.startRunner(session.id);
    }
  }

  private startRunner(sessionId: string): void {
    logger.info(`[LoopWorker] starting runner for session ${sessionId}`);
    const runner = new LoopRunner(sessionId, this.engine);
    this.runners.set(sessionId, runner);
    runner.run()
      .then(() => {
        logger.info(`[LoopWorker] runner for session ${sessionId} exited`);
      })
      .catch(e => {
        logger.error(`[LoopWorker] runner for session ${sessionId} crashed`, e);
      })
      .finally(() => {
        this.runners.delete(sessionId);
      });
  }
}
