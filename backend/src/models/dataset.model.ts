import { v4 as uuidv4 } from 'uuid';
import type { Dataset, CreateDatasetInput } from '../interfaces/dataset.types';

// In-memory storage for datasets (replace with database in production)
class DatasetStore {
  private datasets: Map<string, Dataset> = new Map();

  create(input: CreateDatasetInput): Dataset {
    const now = new Date();
    const dataset: Dataset = {
      id: uuidv4(),
      name: input.name,
      description: input.description,
      createdAt: now,
      updatedAt: now,
    };
    this.datasets.set(dataset.id, dataset);
    return dataset;
  }

  findById(id: string): Dataset | undefined {
    return this.datasets.get(id);
  }

  findAll(): Dataset[] {
    return Array.from(this.datasets.values());
  }

  update(id: string, input: Partial<CreateDatasetInput>): Dataset | undefined {
    const dataset = this.datasets.get(id);
    if (!dataset) return undefined;

    if (input.name !== undefined) dataset.name = input.name;
    if (input.description !== undefined) dataset.description = input.description;
    dataset.updatedAt = new Date();

    this.datasets.set(id, dataset);
    return dataset;
  }

  delete(id: string): boolean {
    return this.datasets.delete(id);
  }
}

// Export singleton instance
export const datasetStore = new DatasetStore();
