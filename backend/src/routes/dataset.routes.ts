import { Router } from 'express';
import { datasetController } from '../controllers/dataset.controller';
import { validate } from '../middleware/validation.middleware';
import {
  createDatasetSchema,
  // datasetListQuerySchema,
  datasetParamsSchema,
} from '../validations/dataset.schema';

const router = Router();

// POST /datasets - Create a new dataset
router.post(
  '/',
  validate(createDatasetSchema),
  datasetController.create.bind(datasetController)
);

// GET /datasets - List all datasets
router.get(
  '/',
  // validate(datasetListQuerySchema, 'query'),
  datasetController.list.bind(datasetController)
);

// GET /datasets/:id - Get dataset by ID
router.get(
  '/:id',
  validate(datasetParamsSchema, 'params'),
  datasetController.getById.bind(datasetController)
);

// DELETE /datasets/:id - Delete dataset
router.delete(
  '/:id',
  validate(datasetParamsSchema, 'params'),
  datasetController.delete.bind(datasetController)
);

export default router;
