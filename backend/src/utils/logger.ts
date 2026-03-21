type LogLevel = 'debug' | 'info' | 'warn' | 'error';

interface Logger {
  debug: (message: string, meta?: unknown) => void;
  info: (message: string, meta?: unknown) => void;
  warn: (message: string, meta?: unknown) => void;
  error: (message: string, meta?: unknown) => void;
}

const LOG_LEVELS: Record<LogLevel, number> = {
  debug: 0,
  info: 1,
  warn: 2,
  error: 3,
};

const currentLevel: LogLevel = (process.env.LOG_LEVEL as LogLevel) || 'info';

function formatTimestamp(): string {
  return new Date().toISOString();
}

function serializeMeta(meta: unknown): string {
  if (meta === undefined || meta === null) {
    return '';
  }
  if (meta instanceof Error) {
    return ` ${JSON.stringify({ error: meta.message, stack: meta.stack })}`;
  }
  if (typeof meta === 'object') {
    try {
      return ` ${JSON.stringify(meta)}`;
    } catch {
      return ` ${String(meta)}`;
    }
  }
  return ` ${String(meta)}`;
}

function formatMessage(
  level: LogLevel,
  message: string,
  meta?: unknown
): string {
  const timestamp = formatTimestamp();
  const metaStr = serializeMeta(meta);
  return `${timestamp} [${level.toUpperCase()}] ${message}${metaStr}`;
}

function shouldLog(level: LogLevel): boolean {
  return LOG_LEVELS[level] >= LOG_LEVELS[currentLevel];
}

const logger: Logger = {
  debug: (message: string, meta?: unknown): void => {
    if (shouldLog('debug')) {
      console.debug(formatMessage('debug', message, meta));
    }
  },

  info: (message: string, meta?: unknown): void => {
    if (shouldLog('info')) {
      console.info(formatMessage('info', message, meta));
    }
  },

  warn: (message: string, meta?: unknown): void => {
    if (shouldLog('warn')) {
      console.warn(formatMessage('warn', message, meta));
    }
  },

  error: (message: string, meta?: unknown): void => {
    if (shouldLog('error')) {
      console.error(formatMessage('error', message, meta));
    }
  },
};

export default logger;
