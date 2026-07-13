import prisma from '../db/prisma';
import logger from '../utils/logger';
import { writeFileSync } from 'fs';
import { join } from 'path';
import { currentBranch, isGitRepo } from '../loops/git';
import { chatService } from '../chat/chat.service';

export interface CreateLoopInput {
  repoPath: string;
  planMd: string;
  maxIterations?: number;
  buildTargets: Array<{ label: string; path: string; command: string }>;
}

export const loopsService = {
  async createLoop(input: CreateLoopInput) {
    // Validate repo path is a git repo
    const isRepo = await isGitRepo(input.repoPath);
    if (!isRepo) {
      throw new Error(`Repo path is not a git repository: ${input.repoPath}`);
    }
    // Write plan.md into the repo root
    const planPath = join(input.repoPath, 'plan.md');
    writeFileSync(planPath, input.planMd, 'utf8');

    const branch = await currentBranch(input.repoPath);
    const session = await prisma.loopSession.create({
      data: {
        repoPath: input.repoPath,
        planMd: input.planMd,
        maxIterations: input.maxIterations ?? 50,
        gitBranch: branch,
        status: 'running',
        buildTargets: {
          create: input.buildTargets.map(t => ({ label: t.label, path: t.path, command: t.command })),
        },
      },
      include: { buildTargets: true },
    });
    logger.info(`[loops-service] created session ${session.id} for ${input.repoPath}`);
    return session;
  },

  async getSession(id: string) {
    return prisma.loopSession.findUnique({
      where: { id },
      include: {
        buildTargets: true,
        iterations: {
          orderBy: { n: 'desc' },
          include: { agentRuns: { orderBy: { createdAt: 'asc' } } },
        },
      },
    });
  },

  async listSessions(limit = 50) {
    return prisma.loopSession.findMany({
      orderBy: { createdAt: 'desc' },
      take: limit,
      include: {
        buildTargets: true,
        iterations: {
          orderBy: { n: 'asc' },
        },
      },
    });
  },

  async getIteration(sessionId: string, n: number) {
    return prisma.loopIteration.findFirst({
      where: { sessionId, n },
      include: {
        agentRuns: {
          orderBy: { createdAt: 'asc' },
          include: { events: { orderBy: { seq: 'asc' } } },
        },
      },
    });
  },

  async setSessionStatus(id: string, status: string) {
    return prisma.loopSession.update({ where: { id }, data: { status } });
  },

  async rerunLoop(id: string) {
    const original = await prisma.loopSession.findUnique({
      where: { id },
      include: { buildTargets: true },
    });
    if (!original) {
      throw new Error(`Loop session not found: ${id}`);
    }

    // Write a fresh plan.md in case the repo has changed.
    const planPath = join(original.repoPath, 'plan.md');
    writeFileSync(planPath, original.planMd, 'utf8');

    const branch = await currentBranch(original.repoPath);
    const session = await prisma.loopSession.create({
      data: {
        repoPath: original.repoPath,
        planMd: original.planMd,
        maxIterations: original.maxIterations,
        gitBranch: branch,
        engine: original.engine,
        status: 'running',
        buildTargets: {
          create: original.buildTargets.map((t) => ({ label: t.label, path: t.path, command: t.command })),
        },
      },
      include: { buildTargets: true },
    });
    logger.info(`[loops-service] reran session ${id} as ${session.id}`);
    return session;
  },

  async discussLoop(id: string) {
    const session = await prisma.loopSession.findUnique({
      where: { id },
      include: { buildTargets: true, iterations: { orderBy: { n: 'desc' }, take: 1, include: { agentRuns: true } } },
    });
    if (!session) {
      throw new Error(`Loop session not found: ${id}`);
    }

    const lastIter = session.iterations[0];
    const context = buildLoopContext(session, lastIter);

    const chat = await chatService.createChat({
      title: `Loop discussion: ${session.id.slice(0, 8)}`,
      repoPath: session.repoPath,
    });

    await chatService.addMessage({
      sessionId: chat.id,
      role: 'assistant',
      content: context,
    });

    logger.info(`[loops-service] created discussion chat ${chat.id} for session ${id}`);
    return chatService.getChat(chat.id);
  },
};

function buildLoopContext(
  session: {
    id: string;
    repoPath: string;
    planMd: string;
    maxIterations: number;
    status: string;
    currentIter: number;
    engine: string | null;
    buildTargets: { label: string; path: string; command: string }[];
  },
  lastIter?: {
    n: number;
    status: string;
    verdict: string | null;
    mistakes: string | null;
    improvements: string | null;
    diff: string | null;
    agentRuns?: { agent: string; finalText: string | null; errorMessage: string | null }[];
  }
): string {
  const codingOutput = lastIter?.agentRuns?.find((r) => r.agent === 'coding')?.finalText || '';
  const validationOutput = lastIter?.agentRuns?.find((r) => r.agent === 'validation')?.finalText || '';

  const parts = [
    'You are reviewing a completed loop engineering session. Answer the user\'s questions about the implementation and plan.',
    '',
    `Session: ${session.id.slice(0, 8)}`,
    `Repo: ${session.repoPath}`,
    `Engine: ${session.engine || 'claude'}`,
    `Status: ${session.status}`,
    `Iterations run: ${session.currentIter}/${session.maxIterations}`,
    '',
    '## Build targets',
    session.buildTargets.map((t) => `- ${t.label}: \`${t.command}\` in ${t.path}`).join('\n') || '(none)',
    '',
    '## Plan',
    '```markdown',
    session.planMd,
    '```',
    '',
  ];

  if (lastIter) {
    parts.push(
      `## Last iteration (#${lastIter.n})`,
      `Status: ${lastIter.status}`,
      `Verdict: ${lastIter.verdict || 'n/a'}`,
      '',
      '### Mistakes / improvements from last iteration',
      `Mistakes: ${lastIter.mistakes || '(none)'}`,
      `Improvements: ${lastIter.improvements || '(none)'}`,
      '',
      '### Last coding agent output',
      '```',
      codingOutput.slice(0, 4000) || '(none)',
      '```',
      '',
      '### Last validation agent output',
      '```',
      validationOutput.slice(0, 4000) || '(none)',
      '```',
      '',
      '### Final diff',
      '```diff',
      (lastIter.diff || '').slice(0, 6000),
      '```',
      ''
    );
  }

  parts.push('The user will now ask questions about this loop.');
  return parts.join('\n');
}
