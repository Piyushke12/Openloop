import { Request, Response, NextFunction } from 'express';
import logger from '../utils/logger';

/**
 * Request/Response Logger Middleware
 *
 * Logs all incoming requests and outgoing responses
 */
export function requestLogger(req: Request, res: Response, next: NextFunction): void {
  const startTime = Date.now();
  const requestId = Math.random().toString(36).substring(2, 10);

  // Log incoming request
  logger.info(`[${requestId}] → Request: ${req.method} ${req.url}`, {
    requestId,
    method: req.method,
    url: req.url,
    query: req.query,
    body: sanitizeBody(req.body),
    ip: req.ip,
    userAgent: req.get('user-agent'),
  });

  // Capture original json method to intercept response
  const originalJson = res.json.bind(res);

  res.json = function(body: unknown): Response {
    const duration = Date.now() - startTime;

    // Log response
    logger.info(`[${requestId}] ← Response: ${req.method} ${req.url} - ${res.statusCode} (${duration}ms)`, {
      requestId,
      method: req.method,
      url: req.url,
      statusCode: res.statusCode,
      duration,
      responseBody: sanitizeResponse(body),
    });

    return originalJson(body);
  };

  // Handle cases where response is sent without json()
  res.on('finish', () => {
    if (!res.writableEnded) return;

    const duration = Date.now() - startTime;
    logger.info(`[${requestId}] ← Response: ${req.method} ${req.url} - ${res.statusCode} (${duration}ms)`, {
      requestId,
      method: req.method,
      url: req.url,
      statusCode: res.statusCode,
      duration,
    });
  });

  next();
}

/**
 * Sanitize request body for logging (remove sensitive data)
 */
function sanitizeBody(body: unknown): unknown {
  if (!body || typeof body !== 'object') return body;

  const sensitiveFields = ['password', 'token', 'secret', 'key', 'authorization'];
  const sanitized = { ...body as Record<string, unknown> };

  for (const field of sensitiveFields) {
    if (field in sanitized) {
      sanitized[field] = '***REDACTED***';
    }
  }

  return sanitized;
}

/**
 * Sanitize response body for logging (truncate large responses)
 */
function sanitizeResponse(body: unknown): unknown {
  if (!body) return body;

  const str = JSON.stringify(body);
  if (str.length > 2000) {
    return `[Response truncated - ${str.length} chars]`;
  }

  return body;
}
