// Dataset entity
export interface Dataset {
  id: string;
  name: string;
  description?: string;
  createdAt: Date;
  updatedAt: Date;
}

// Dataset creation payload
export interface CreateDatasetInput {
  name: string;
  description?: string;
}

// Dataset update payload
export interface UpdateDatasetInput {
  name?: string;
  description?: string;
}

// Dataset list query params
export interface DatasetListQuery {
  page?: number;
  limit?: number;
}

// Dataset list response
export interface DatasetListResponse {
  datasets: Dataset[];
  total: number;
  page: number;
  limit: number;
}
