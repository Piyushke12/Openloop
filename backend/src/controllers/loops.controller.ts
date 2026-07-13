import { Request, Response } from 'express';
import { loopsService } from '../services/loops.service';
import { getRedisClient } from '../services/redis.service';
import { loopChannel } from '../loops/pubsub';
import logger from '../utils/logger';

function sessionIdFromReq(req: Request): string {
  const id = req.params.id;
  if (typeof id !== 'string') throw new Error('Missing session id');
  return id;
}

export const loopsController = {
  async createLoop(req: Request, res: Response): Promise<void> {
    try {
      const { repoPath, planMd, buildTargets, maxIterations } = req.body ?? {};
      if (!repoPath || !planMd || !Array.isArray(buildTargets) || buildTargets.length === 0) {
        res.status(400).json({ success: false, error: 'repoPath, planMd, and at least one buildTarget are required' });
        return;
      }
      const session = await loopsService.createLoop({ repoPath, planMd, buildTargets, maxIterations });
      res.status(201).json({ success: true, data: session });
    } catch (e: any) {
      logger.error('createLoop failed', e);
      res.status(400).json({ success: false, error: e.message });
    }
  },

  async getLoop(req: Request, res: Response): Promise<void> {
    try {
      const session = await loopsService.getSession(sessionIdFromReq(req));
      if (!session) {
        res.status(404).json({ success: false, error: 'Session not found' });
        return;
      }
      res.json({ success: true, data: session });
    } catch (e: any) {
      logger.error('getLoop failed', e);
      res.status(500).json({ success: false, error: e.message });
    }
  },

  async listLoops(req: Request, res: Response): Promise<void> {
    try {
      const limit = parseInt((req.query.limit as string) || '50', 10);
      const sessions = await loopsService.listSessions(limit);
      res.json({ success: true, data: sessions });
    } catch (e: any) {
      logger.error('listLoops failed', e);
      res.status(500).json({ success: false, error: e.message });
    }
  },

  async getIteration(req: Request, res: Response): Promise<void> {
    try {
      const nRaw = req.params.n;
      const n = parseInt(typeof nRaw === 'string' ? nRaw : '0', 10);
      const iter = await loopsService.getIteration(sessionIdFromReq(req), n);
      if (!iter) {
        res.status(404).json({ success: false, error: 'Iteration not found' });
        return;
      }
      res.json({ success: true, data: iter });
    } catch (e: any) {
      logger.error('getIteration failed', e);
      res.status(500).json({ success: false, error: e.message });
    }
  },

  /** SSE stream of loop events for a session. Subscribes to Redis pub/sub. */
  async streamLoop(req: Request, res: Response): Promise<void> {
    const sessionId = sessionIdFromReq(req);
    res.setHeader('Content-Type', 'text/event-stream');
    res.setHeader('Cache-Control', 'no-cache');
    res.setHeader('Connection', 'keep-alive');
    res.setHeader('X-Accel-Buffering', 'no');
    res.flushHeaders?.();

    res.write(`data: ${JSON.stringify({ type: 'stream_open', sessionId })}\n\n`);

    const redis = getRedisClient();
    const subscriber = redis.duplicate();
    await subscriber.subscribe(loopChannel(sessionId));

    const onMessage = (_ch: string, message: string) => {
      try {
        res.write(`data: ${message}\n\n`);
      } catch {
        // client disconnected
      }
    };
    subscriber.on('message', onMessage);

    const heartbeat = setInterval(() => {
      try {
        res.write(`: heartbeat\n\n`);
      } catch {
        // disconnected
      }
    }, 15000);

    const cleanup = async () => {
      clearInterval(heartbeat);
      try {
        subscriber.off('message', onMessage);
        await subscriber.unsubscribe(loopChannel(sessionId));
        await subscriber.quit();
      } catch {
        // ignore
      }
    };

    res.on('close', cleanup);
    req.on('close', cleanup);
  },

  async pauseLoop(req: Request, res: Response): Promise<void> {
    try {
      const session = await loopsService.setSessionStatus(sessionIdFromReq(req), 'paused');
      res.json({ success: true, data: session });
    } catch (e: any) {
      res.status(500).json({ success: false, error: e.message });
    }
  },

  async resumeLoop(req: Request, res: Response): Promise<void> {
    try {
      const session = await loopsService.setSessionStatus(sessionIdFromReq(req), 'running');
      res.json({ success: true, data: session });
    } catch (e: any) {
      res.status(500).json({ success: false, error: e.message });
    }
  },

  async stopLoop(req: Request, res: Response): Promise<void> {
    try {
      const session = await loopsService.setSessionStatus(sessionIdFromReq(req), 'stopping');
      res.json({ success: true, data: session });
    } catch (e: any) {
      res.status(500).json({ success: false, error: e.message });
    }
  },

  async rerunLoop(req: Request, res: Response): Promise<void> {
    try {
      const session = await loopsService.rerunLoop(sessionIdFromReq(req));
      res.status(201).json({ success: true, data: session });
    } catch (e: any) {
      logger.error('rerunLoop failed', e);
      res.status(400).json({ success: false, error: e.message });
    }
  },

  async discussLoop(req: Request, res: Response): Promise<void> {
    try {
      const chat = await loopsService.discussLoop(sessionIdFromReq(req));
      res.status(201).json({ success: true, data: chat });
    } catch (e: any) {
      logger.error('discussLoop failed', e);
      res.status(400).json({ success: false, error: e.message });
    }
  },
};
