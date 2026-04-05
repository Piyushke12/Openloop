import Redis from 'ioredis';
import config from '../utils/config';
import logger from '../utils/logger';

// Redis client singleton
let redisClient: Redis | null = null;

export function getRedisClient(): Redis {
  if (!redisClient) {
    redisClient = new Redis(config.redisUrl, {
      retryStrategy: (times) => {
        const delay = Math.min(times * 50, 2000);
        return delay;
      },
      maxRetriesPerRequest: 3,
    });

    redisClient.on('error', (err) => {
      logger.error('Redis error:', err);
    });

    redisClient.on('connect', () => {
      logger.info('Redis connected');
    });
  }

  return redisClient;
}

export async function closeRedis(): Promise<void> {
  if (redisClient) {
    await redisClient.quit();
    redisClient = null;
    logger.info('Redis connection closed');
  }
}

// Chat storage key helpers
export const chatKeys = {
  chat: (chatId: string) => `chat:${chatId}`,
  chatMessages: (chatId: string) => `chat:${chatId}:messages`,
  chatLastRead: (chatId: string) => `chat:${chatId}:last_read`,
  session: (sessionId: string) => `session:${sessionId}`,
  sessionEvents: (sessionId: string) => `session:${sessionId}:events`,
  sessionTools: (sessionId: string) => `session:${sessionId}:tools`,
  tool: (toolId: string) => `tool:${toolId}`,
  activeChats: () => 'chats:active',
  pendingSessions: () => 'sessions:pending',
};

// TTL constants
export const TTL = {
  CHAT: 3600, // 1 hour
  SESSION: 86400, // 24 hours
};

export default getRedisClient;
