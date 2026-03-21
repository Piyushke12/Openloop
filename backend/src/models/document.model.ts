import { v4 as uuidv4 } from 'uuid';
import type { Document, CreateDocumentInput } from '../interfaces/document.types';

// In-memory storage for documents (replace with database in production)
class DocumentStore {
  private documents: Map<string, Document> = new Map();

  create(input: CreateDocumentInput & { chunksCount: number; externalId?: string }): Document {
    const now = new Date();
    const document: Document = {
      id: uuidv4(),
      datasetId: input.datasetId,
      externalId: input.externalId,
      source: input.source,
      status: 'processed',
      chunksCount: input.chunksCount,
      createdAt: now,
      updatedAt: now,
    };
    this.documents.set(document.id, document);
    return document;
  }

  findById(id: string): Document | undefined {
    return this.documents.get(id);
  }

  findByDatasetId(datasetId: string): Document[] {
    return Array.from(this.documents.values()).filter(
      (doc) => doc.datasetId === datasetId
    );
  }

  findAll(): Document[] {
    return Array.from(this.documents.values());
  }

  updateStatus(id: string, status: Document['status']): Document | undefined {
    const document = this.documents.get(id);
    if (!document) return undefined;

    document.status = status;
    document.updatedAt = new Date();
    this.documents.set(id, document);
    return document;
  }

  delete(id: string): boolean {
    return this.documents.delete(id);
  }

  deleteByDatasetId(datasetId: string): number {
    let count = 0;
    for (const [id, doc] of this.documents) {
      if (doc.datasetId === datasetId) {
        this.documents.delete(id);
        count++;
      }
    }
    return count;
  }
}

// Export singleton instance
export const documentStore = new DocumentStore();
