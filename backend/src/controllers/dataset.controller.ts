import { Request, Response, NextFunction } from 'express';
import { datasetService } from '../services/dataset.service';
import logger from '../utils/logger';

class DatasetController {
  // POST /datasets
  async create(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const dataset = datasetService.create(req.body);
      logger.info(`Dataset created: ${dataset.id}`);

      res.status(201).json({
        success: true,
        data: dataset,
      });
    } catch (error) {
      next(error);
    }
  }

  // GET /datasets
  async list(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      logger.info(`List datasets request - query: ${JSON.stringify(req.query)}`);

      // After validation, these are already numbers or undefined
      const page = (req.query.page as number | undefined) ?? 1;
      const limit = (req.query.limit as number | undefined) ?? 10;

      logger.info(`List datasets - page: ${page}, limit: ${limit}`);

      const result = datasetService.list(page, limit);

      logger.info(`List datasets - found ${result.total} datasets`);

      res.status(200).json({
        success: true,
        data: result,
      });
    } catch (error) {
      logger.error(`List datasets error: ${error}`);
      next(error);
    }
  }

  // GET /datasets/:id
  async getById(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const id = req.params.id as string;
      const dataset = datasetService.getById(id);

      res.status(200).json({
        success: true,
        data: dataset,
      });
    } catch (error) {
      next(error);
    }
  }

  // DELETE /datasets/:id
  async delete(req: Request, res: Response, next: NextFunction): Promise<void> {
    try {
      const id = req.params.id as string;
      await datasetService.delete(id);

      res.status(200).json({
        success: true,
        message: 'Dataset deleted successfully',
      });
    } catch (error) {
      next(error);
    }
  }
}

export const datasetController = new DatasetController();
