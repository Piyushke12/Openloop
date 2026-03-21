import { Router } from 'express';
import { v4 as uuidv4 } from 'uuid';
import { aiServiceClient, type AddRepositoryRequest, type CodeSearchRequest } from '../services/aiservice.client';
import { repositoryService } from '../services/repository.service';
import logger from '../utils/logger';

const router = Router();

// POST /repositories - Add a new repository (async)
router.post('/', async (req, res, next): Promise<void> => {
  logger.info(`[POST /repositories] Request received: ${JSON.stringify(req.body)}`);

  try {
    const request: AddRepositoryRequest = req.body;

    if (!request.url) {
      logger.warn(`[POST /repositories] Validation failed: URL is required`);
      res.status(400).json({
        success: false,
        error: {
          message: 'Repository URL is required',
          code: 'ValidationError',
        },
      });
      return;
    }

    logger.info(`[POST /repositories] Adding repository: ${request.url}`);

    // Check if repository already exists
    const existing = await repositoryService.findByUrl(request.url);
    if (existing) {
      logger.info(`[POST /repositories] Repository already exists: ${existing.id}`);
      res.status(200).json({
        success: true,
        data: existing,
        message: 'Repository already exists',
      });
      return;
    }

    // Generate repository ID
    const repoId = uuidv4();

    // Extract name from URL if not provided
    let name = request.name;
    if (!name) {
      const urlParts = request.url.replace(/\/$/, '').split('/');
      const lastPart = urlParts[urlParts.length - 1] || '';
      const secondLastPart = urlParts[urlParts.length - 2] || '';
      name = urlParts.length >= 2
        ? `${secondLastPart}/${lastPart.replace('.git', '')}`
        : lastPart.replace('.git', '') || 'unknown';
    }

    // Create repository record in database with 'queued' status
    // The polling worker will pick it up automatically
    const repository = await repositoryService.create({
      id: repoId,
      name,
      url: request.url,
      branch: request.branch || 'main',
      description: request.description,
    });

    logger.info(`Created repository with queued status: ${repoId}. Worker will pick it up automatically.`);

    res.status(201).json({
      success: true,
      data: repository,
    });
  } catch (error) {
    next(error);
  }
});

// GET /repositories - List all repositories
router.get('/', async (_req, res, next) => {
  logger.info(`[GET /repositories] Request received`);

  try {
    logger.info(`[GET /repositories] Fetching repositories from database...`);
    const repositories = await repositoryService.findAll();
    logger.info(`[GET /repositories] Found ${repositories.length} repositories`);

    res.json({
      success: true,
      data: repositories,
    });
  } catch (error) {
    logger.error(`[GET /repositories] Error fetching repositories:`, error);
    next(error);
  }
});

// GET /repositories/stats - Get repository stats
router.get('/stats', async (_req, res, next) => {
  try {
    const result = await aiServiceClient.getRepoStats();

    res.json({
      success: true,
      data: result,
    });
  } catch (error) {
    next(error);
  }
});

// POST /repositories/search - Search code in repositories
router.post('/search', async (req, res, next): Promise<void> => {
  try {
    const request: CodeSearchRequest = req.body;

    if (!request.query) {
      res.status(400).json({
        success: false,
        error: {
          message: 'Query is required',
          code: 'ValidationError',
        },
      });
      return;
    }

    logger.info(`Code search: ${request.query.substring(0, 50)}...`);

    const result = await aiServiceClient.searchCode(request);

    res.json({
      success: true,
      data: result,
    });
  } catch (error) {
    next(error);
  }
});

// GET /repositories/stats - Get repository stats
router.get('/stats', async (_req, res, next) => {
  try {
    const result = await aiServiceClient.getRepoStats();

    res.json({
      success: true,
      data: result,
    });
  } catch (error) {
    next(error);
  }
});

// GET /repositories/:id - Get repository by ID
router.get('/:id', async (req, res, next): Promise<void> => {
  try {
    const { id } = req.params;

    const repository = await repositoryService.findById(id);

    if (!repository) {
      res.status(404).json({
        success: false,
        error: {
          message: 'Repository not found',
          code: 'NotFoundError',
        },
      });
      return;
    }

    res.json({
      success: true,
      data: repository,
    });
  } catch (error) {
    next(error);
  }
});

// DELETE /repositories/:id - Delete a repository
router.delete('/:id', async (req, res, next) => {
  try {
    const { id } = req.params;

    logger.info(`Deleting repository: ${id}`);

    // Delete from AI service (Qdrant, Neo4j)
    await aiServiceClient.deleteRepository(id);

    // Delete from database
    await repositoryService.delete(id);

    res.status(204).send();
  } catch (error) {
    next(error);
  }
});

export default router;
