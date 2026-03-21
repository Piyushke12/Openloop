import { datasetStore } from '../models/dataset.model';
import { documentStore } from '../models/document.model';
import { aiServiceClient } from './aiservice.client';
import { NotFoundError } from '../middleware/error.middleware';
import logger from '../utils/logger';
import type {
  Dataset,
  CreateDatasetInput,
  DatasetListResponse,
} from '../interfaces/dataset.types';

class DatasetService {
  // Create a new dataset
  create(input: CreateDatasetInput): Dataset {
    logger.info(`Creating dataset: ${input.name}`);
    const dataset = datasetStore.create(input);
    logger.info(`Dataset created with ID: ${dataset.id}`);
    return dataset;
  }

  // Get dataset by ID
  getById(id: string): Dataset {
    const dataset = datasetStore.findById(id);
    if (!dataset) {
      throw new NotFoundError('Dataset');
    }
    return dataset;
  }

  // List all datasets
  list(page: number = 1, limit: number = 10): DatasetListResponse {
    const allDatasets = datasetStore.findAll();
    const total = allDatasets.length;
    const start = (page - 1) * limit;
    const datasets = allDatasets.slice(start, start + limit);

    return {
      datasets,
      total,
      page,
      limit,
    };
  }

  // Delete dataset (also deletes documents from AI service)
  async delete(id: string): Promise<void> {
    const dataset = datasetStore.findById(id);
    if (!dataset) {
      throw new NotFoundError('Dataset');
    }

    logger.info(`Deleting dataset: ${id}`);

    // Delete from AI service
    try {
      await aiServiceClient.deleteDataset(id);
      logger.info(`Deleted dataset vectors from AI service: ${id}`);
    } catch (error) {
      logger.warn(`Failed to delete dataset from AI service: ${id}`, { error });
      // Continue with local deletion
    }

    // Delete local documents
    const deletedDocs = documentStore.deleteByDatasetId(id);
    logger.info(`Deleted ${deletedDocs} local documents for dataset: ${id}`);

    // Delete dataset
    datasetStore.delete(id);
    logger.info(`Dataset deleted: ${id}`);
  }
}

export const datasetService = new DatasetService();
