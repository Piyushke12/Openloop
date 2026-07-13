import dotenv from 'dotenv';
import path from 'path';

dotenv.config({ path: path.resolve(__dirname, '../../.env') });

interface Config {
  port: number;
  nodeEnv: string;
  redisUrl: string;
  databaseUrl: string;
  // Loop engineering
  loopEngine: 'claude' | 'pi' | 'codex';
  loopModel: string;
  piBinary: string;
  llmProvider: string;
  llmModel: string;
  llmApiKey: string;
  llmApiUrl: string;
  enableLoopWorker: boolean;
  // Chat
  chatWorkspace: string;
}

const config: Config = {
  port: parseInt(process.env.PORT || '6896', 10),
  nodeEnv: process.env.NODE_ENV || 'development',
  redisUrl: process.env.REDIS_URL || 'redis://localhost:6379',
  databaseUrl: process.env.DATABASE_URL || 'postgresql://superagent:superagent@localhost:5432/superagent',
  // Loop engineering
  loopEngine: (process.env.LOOP_ENGINE as 'claude' | 'pi' | 'codex') || 'claude',
  loopModel: process.env.LOOP_MODEL || process.env.LLM_MODEL || 'glm-latest',
  piBinary: process.env.PI_BINARY || 'pi',
  llmProvider: process.env.LLM_PROVIDER || 'juspay-grid',
  llmModel: process.env.LLM_MODEL || 'glm-latest',
  llmApiKey: process.env.LLM_API_KEY || '',
  llmApiUrl: process.env.LLM_API_URL || 'https://grid.ai.juspay.net/v1',
  enableLoopWorker: process.env.ENABLE_LOOP_WORKER === 'true',
  // Chat
  chatWorkspace: process.env.CHAT_WORKSPACE || path.resolve(process.env.HOME || '/tmp', '.openwing', 'chat-workspace'),
};

export default config;
export type { Config };
