import dotenv from 'dotenv';
import path from 'path';

// Load environment variables
dotenv.config({ path: path.resolve(__dirname, '../../.env') });

interface Config {
  port: number;
  nodeEnv: string;
  aiServiceUrl: string;
  aiServiceTimeout: number;
  redisUrl: string;
  databaseUrl: string;
}

const config: Config = {
  port: parseInt(process.env.PORT || '6896', 10),
  nodeEnv: process.env.NODE_ENV || 'development',
  aiServiceUrl: process.env.AI_SERVICE_URL || 'http://localhost:6895',
  aiServiceTimeout: parseInt(process.env.AI_SERVICE_TIMEOUT || '120000', 10), // 2 minutes default for LLM ops
  redisUrl: process.env.REDIS_URL || 'redis://localhost:6379',
  databaseUrl: process.env.DATABASE_URL || 'postgresql://superagent:superagent@localhost:5432/superagent',
};

export default config;
export type { Config };
