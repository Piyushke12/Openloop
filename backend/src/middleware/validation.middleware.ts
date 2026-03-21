import { Request, Response, NextFunction } from 'express';
import { AnyZodObject, ZodError } from 'zod';
import { ValidationError } from './error.middleware';
import logger from '../utils/logger';

type ValidationTarget = 'body' | 'query' | 'params';

export function validate(
  schema: AnyZodObject,
  target: ValidationTarget = 'body'
) {
  return async (req: Request, _res: Response, next: NextFunction): Promise<void> => {
    try {
      logger.info(`Validating ${target} - data: ${JSON.stringify(req[target])}`);
      const data = req[target];
      const parsed = await schema.parseAsync(data);
      logger.info(`Validation passed - parsed: ${JSON.stringify(parsed)}`);
      req[target] = parsed;
      next();
    } catch (error) {
      logger.error(`Validation failed for ${target}: ${error}`);
      if (error instanceof ZodError) {
        const messages = error.errors.map((e) => `${e.path.join('.')}: ${e.message}`);
        next(new ValidationError(messages.join('; ')));
      } else {
        next(error);
      }
    }
  };
}

// Combine multiple validation schemas
export function validateAll(schemas: {
  body?: AnyZodObject;
  query?: AnyZodObject;
  params?: AnyZodObject;
}) {
  return async (req: Request, _res: Response, next: NextFunction): Promise<void> => {
    try {
      if (schemas.body) {
        req.body = await schemas.body.parseAsync(req.body);
      }
      if (schemas.query) {
        req.query = await schemas.query.parseAsync(req.query);
      }
      if (schemas.params) {
        req.params = await schemas.params.parseAsync(req.params);
      }
      next();
    } catch (error) {
      if (error instanceof ZodError) {
        const messages = error.errors.map((e) => `${e.path.join('.')}: ${e.message}`);
        next(new ValidationError(messages.join('; ')));
      } else {
        next(error);
      }
    }
  };
}
