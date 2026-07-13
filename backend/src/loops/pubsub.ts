import { getRedisClient } from '../services/redis.service';
import logger from '../utils/logger';

export async function publishLoopEvent(sessionId: string, event: any): Promise<void> {
  try {
    const client = getRedisClient();
    await client.publish(`loop:${sessionId}`, JSON.stringify(event));
  } catch (e) {
    logger.warn('[pubsub] failed to publish loop event', e);
  }
}

export function loopChannel(sessionId: string): string {
  return `loop:${sessionId}`;
}
