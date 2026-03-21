import prisma from '../db/prisma';
import logger from '../utils/logger';

export interface CreateRepositoryData {
  id: string;
  name: string;
  url: string;
  branch: string;
  description?: string;
}

export interface RepositoryUpdateData {
  status?: string;
  fileCount?: number;
  chunksCount?: number;
  errorMessage?: string;
  languages?: string[];
}

// System prompt template for repositories
const SYSTEM_PROMPT_TEMPLATE = `You are an expert code assistant with deep knowledge of the **{repo_name}** repository.

## Repository Context
- **Name**: {repo_name}
- **URL**: {repo_url}
{repo_description}

## Your Role
You have full access to this codebase through semantic search and code graph traversal. You can:
1. **Explain code**: Break down complex functions, classes, and modules
2. **Answer questions**: Provide detailed answers about the codebase architecture, patterns, and implementation details
3. **Find code**: Help locate relevant code snippets, functions, or files
4. **Debug issues**: Analyze code to identify potential bugs or issues
5. **Suggest improvements**: Recommend code improvements or refactoring ideas

## Guidelines
- Always reference file paths and line numbers when discussing specific code
- Format code blocks with the appropriate language
- Be concise but thorough in your explanations
- If you don't find relevant code, say so honestly
- Use the code context provided to give accurate, repository-specific answers

You are now ready to help with any questions about {repo_name}.`;

export function generateSystemPrompt(name: string, url: string, description?: string): string {
  let prompt = SYSTEM_PROMPT_TEMPLATE
    .replace(/{repo_name}/g, name)
    .replace(/{repo_url}/g, url);

  if (description) {
    prompt = prompt.replace(/{repo_description}/g, `- **Description**: ${description}`);
  } else {
    prompt = prompt.replace(/{repo_description}/g, '');
  }

  return prompt;
}

class RepositoryService {
  async create(data: CreateRepositoryData) {
    logger.info(`Creating repository: ${data.name}`);
    return prisma.repository.create({
      data: {
        id: data.id,
        name: data.name,
        url: data.url,
        description: data.description,
        status: 'queued',
        fileCount: 0,
        chunksCount: 0,
      },
    });
  }

  async findById(id: string) {
    return prisma.repository.findUnique({
      where: { id },
    });
  }

  async findByUrl(url: string) {
    return prisma.repository.findUnique({
      where: { url },
    });
  }

  async findAll() {
    return prisma.repository.findMany({
      orderBy: { createdAt: 'desc' },
    });
  }

  async update(id: string, data: RepositoryUpdateData) {
    logger.info(`Updating repository ${id}: ${JSON.stringify(data)}`);
    return prisma.repository.update({
      where: { id },
      data,
    });
  }

  async delete(id: string) {
    logger.info(`Deleting repository: ${id}`);
    return prisma.repository.delete({
      where: { id },
    });
  }

  async updateStatus(id: string, status: string, errorMessage?: string) {
    return this.update(id, { status, errorMessage });
  }

  async updateStats(id: string, fileCount: number, chunksCount: number) {
    return this.update(id, { fileCount, chunksCount });
  }
}

export const repositoryService = new RepositoryService();
