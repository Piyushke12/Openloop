import prisma from '../db/prisma';
import logger from '../utils/logger';
import type { AgentEngine } from './engine';
import { planPrompt, validationPrompt, improvementPrompt } from './prompts';
import { parseVerdict, parseImprovement } from './verifier';
import { runBuildTargets } from './build-runner';
import { currentDiff, commitAll } from './git';
import { publishLoopEvent } from './pubsub';

export class LoopRunner {
  private abortController: AbortController | null = null;

  constructor(private sessionId: string, private engine: AgentEngine) {}

  /**
   * Main loop. Runs iterations until the plan is complete, max iterations
   * is hit, or the user pauses/stops.
   */
  async run(): Promise<void> {
    const session = await prisma.loopSession.findUnique({
      where: { id: this.sessionId },
      include: { buildTargets: true, iterations: { orderBy: { n: 'desc' }, take: 1 } },
    });
    if (!session) {
      logger.error(`[runner] session ${this.sessionId} not found`);
      return;
    }

    this.abortController = new AbortController();

    try {
      while (session.status === 'running' || session.status === 'paused') {
        const fresh = await prisma.loopSession.findUnique({ where: { id: this.sessionId } });
        if (!fresh) break;
        if (fresh.status === 'paused') {
          await this.waitForResume();
          continue;
        }
        if (fresh.status === 'stopping' || fresh.status === 'stopped') {
          logger.info(`[runner] session ${this.sessionId} stopping`);
          break;
        }
        if (fresh.currentIter >= fresh.maxIterations) {
          await prisma.loopSession.update({ where: { id: this.sessionId }, data: { status: 'maxed' } });
          await publishLoopEvent(this.sessionId, { type: 'session_maxed', sessionId: this.sessionId });
          break;
        }

        const n = fresh.currentIter + 1;
        await prisma.loopSession.update({ where: { id: this.sessionId }, data: { currentIter: n } });
        await publishLoopEvent(this.sessionId, { type: 'iteration_start', sessionId: this.sessionId, n });

        const iteration = await prisma.loopIteration.create({
          data: { sessionId: this.sessionId, n, status: 'running' },
        });

        try {
          const outcome = await this.runIteration(iteration.id, n, fresh.planMd, fresh.repoPath, session.buildTargets);
          if (outcome === 'done') {
            await prisma.loopSession.update({ where: { id: this.sessionId }, data: { status: 'done' } });
            await publishLoopEvent(this.sessionId, { type: 'session_done', sessionId: this.sessionId });
            break;
          }
        } catch (e: any) {
          logger.error(`[runner] iteration ${n} failed`, e);
          await prisma.loopIteration.update({
            where: { id: iteration.id },
            data: { status: 'failed', endedAt: new Date(), diff: e.message },
          });
          await publishLoopEvent(this.sessionId, { type: 'iteration_error', sessionId: this.sessionId, n, error: e.message });
        }

        const after = await prisma.loopSession.findUnique({ where: { id: this.sessionId } });
        if (!after) break;
        if (after.status === 'stopping' || after.status === 'stopped') break;
        if (after.status === 'paused') continue;
      }
    } catch (e: any) {
      logger.error(`[runner] fatal error in session ${this.sessionId}`, e);
      await prisma.loopSession.update({
        where: { id: this.sessionId },
        data: { status: 'failed', errorMessage: e.message },
      });
      await publishLoopEvent(this.sessionId, { type: 'session_error', sessionId: this.sessionId, error: e.message });
    } finally {
      this.abortController = null;
    }
  }

  /**
   * Run one iteration: plan/coding → builds → validation → improvement or success.
   * Returns 'done' if the loop should end, 'continue' otherwise.
   */
  private async runIteration(
    iterationId: string,
    n: number,
    planMd: string,
    repoPath: string,
    buildTargets: { id: string; label: string; path: string; command: string }[]
  ): Promise<'done' | 'continue'> {
    const iterStart = Date.now();

    // Fetch all previous failed iterations for continuous improvement feedback
    const prevIterations = await prisma.loopIteration.findMany({
      where: { sessionId: this.sessionId, n: { lt: n } },
      orderBy: { n: 'asc' },
    });
    const previousIterations = prevIterations.map((it) => ({
      n: it.n,
      mistakes: it.mistakes,
      improvements: it.improvements,
      diff: it.diff,
    }));
    const feedbackCount = previousIterations.filter((p) => p.mistakes || p.improvements).length;
    logger.info(`[runner] iteration ${n} has ${feedbackCount} previous failed iteration(s) with feedback`);

    // Step 1: Plan / coding
    const planRun = await prisma.agentRun.create({
      data: {
        iterationId,
        agent: 'coding',
        status: 'running',
        prompt: planPrompt({ planMd, repoPath, previousIterations }),
      },
    });
    await publishLoopEvent(this.sessionId, { type: 'agent_start', sessionId: this.sessionId, n, agent: 'coding', agentRunId: planRun.id });

    const planResult = await this.runAgent({
      agentRunId: planRun.id,
      agent: 'coding',
      prompt: planRun.prompt!,
      repoPath,
    });

    if (planResult.errorMessage) {
      await prisma.agentRun.update({
        where: { id: planRun.id },
        data: { status: 'error', errorMessage: planResult.errorMessage, finalText: planResult.output, durationMs: planResult.durationMs },
      });
      await publishLoopEvent(this.sessionId, { type: 'agent_error', sessionId: this.sessionId, n, agent: 'coding', error: planResult.errorMessage });
      await prisma.loopIteration.update({
        where: { id: iterationId },
        data: { status: 'failed', endedAt: new Date(), durationMs: Date.now() - iterStart },
      });
      // Auth / setup errors will fail identically every iteration; stop the session.
      if (isFatalEngineError(planResult.errorMessage)) {
        throw new Error(planResult.errorMessage);
      }
      return 'continue';
    }

    await prisma.agentRun.update({
      where: { id: planRun.id },
      data: { status: 'done', finalText: planResult.output, durationMs: planResult.durationMs },
    });
    await publishLoopEvent(this.sessionId, { type: 'agent_end', sessionId: this.sessionId, n, agent: 'coding', agentRunId: planRun.id });
    await publishLoopEvent(this.sessionId, {
      type: 'step_output',
      sessionId: this.sessionId,
      n,
      agent: 'coding',
      agentRunId: planRun.id,
      prompt: planRun.prompt,
      output: planResult.output,
    });

    // Step 2: Deterministic build execution
    const buildResults = await runBuildTargets(
      buildTargets.map((t) => ({ label: t.label, path: t.path, command: t.command }))
    );
    await publishLoopEvent(this.sessionId, {
      type: 'build_complete',
      sessionId: this.sessionId,
      n,
      results: buildResults,
    });

    // Step 3: Validation
    const diff = await currentDiff(repoPath);
    const validationRun = await prisma.agentRun.create({
      data: {
        iterationId,
        agent: 'validation',
        status: 'running',
        prompt: validationPrompt({ planMd, repoPath, buildResults, diffSummary: diff }),
      },
    });
    await publishLoopEvent(this.sessionId, { type: 'agent_start', sessionId: this.sessionId, n, agent: 'validation', agentRunId: validationRun.id });

    const validationResult = await this.runAgent({
      agentRunId: validationRun.id,
      agent: 'validation',
      prompt: validationRun.prompt!,
      repoPath,
    });

    await prisma.agentRun.update({
      where: { id: validationRun.id },
      data: {
        status: validationResult.errorMessage ? 'error' : 'done',
        errorMessage: validationResult.errorMessage,
        finalText: validationResult.output,
        durationMs: validationResult.durationMs,
      },
    });
    await publishLoopEvent(this.sessionId, { type: 'agent_end', sessionId: this.sessionId, n, agent: 'validation', agentRunId: validationRun.id });
    await publishLoopEvent(this.sessionId, {
      type: 'step_output',
      sessionId: this.sessionId,
      n,
      agent: 'validation',
      agentRunId: validationRun.id,
      prompt: validationRun.prompt,
      output: validationResult.output,
    });

    if (validationResult.errorMessage) {
      await prisma.loopIteration.update({
        where: { id: iterationId },
        data: { status: 'failed', endedAt: new Date(), durationMs: Date.now() - iterStart, diff, buildResults: buildResults as any },
      });
      return 'continue';
    }

    const verdict = parseVerdict(validationResult.output);

    if (verdict.verdict === 'pass') {
      // Step 4a: Success
      await prisma.loopIteration.update({
        where: { id: iterationId },
        data: {
          status: 'passed',
          verdict: 'pass',
          diff,
          buildResults: buildResults as any,
          durationMs: Date.now() - iterStart,
          endedAt: new Date(),
        },
      });
      await publishLoopEvent(this.sessionId, {
        type: 'success_message',
        sessionId: this.sessionId,
        n,
        message: verdict.reasoning || 'Implementation matches the plan.',
      });

      // Commit accumulated changes on final success
      let commitSha: string | null = null;
      try {
        commitSha = await commitAll(repoPath, `loop-${this.sessionId.slice(0, 8)}-success`);
      } catch (e: any) {
        logger.error(`[runner] final commit failed for session ${this.sessionId}`, e);
      }
      await prisma.loopSession.update({
        where: { id: this.sessionId },
        data: { status: 'done' },
      });
      await publishLoopEvent(this.sessionId, {
        type: 'iteration_end',
        sessionId: this.sessionId,
        n,
        verdict: 'pass',
        committed: !!commitSha,
        commitSha,
      });
      return 'done';
    }

    // Step 4b: Failure → improvement guidance
    const improvementRun = await prisma.agentRun.create({
      data: {
        iterationId,
        agent: 'improvement',
        status: 'running',
        prompt: improvementPrompt({ planMd, repoPath, validationOutput: validationResult.output, diffSummary: diff }),
      },
    });
    await publishLoopEvent(this.sessionId, { type: 'agent_start', sessionId: this.sessionId, n, agent: 'improvement', agentRunId: improvementRun.id });

    const improvementResult = await this.runAgent({
      agentRunId: improvementRun.id,
      agent: 'improvement',
      prompt: improvementRun.prompt!,
      repoPath,
    });

    await prisma.agentRun.update({
      where: { id: improvementRun.id },
      data: {
        status: improvementResult.errorMessage ? 'error' : 'done',
        errorMessage: improvementResult.errorMessage,
        finalText: improvementResult.output,
        durationMs: improvementResult.durationMs,
      },
    });
    await publishLoopEvent(this.sessionId, { type: 'agent_end', sessionId: this.sessionId, n, agent: 'improvement', agentRunId: improvementRun.id });
    await publishLoopEvent(this.sessionId, {
      type: 'step_output',
      sessionId: this.sessionId,
      n,
      agent: 'improvement',
      agentRunId: improvementRun.id,
      prompt: improvementRun.prompt,
      output: improvementResult.output,
    });

    const improvement = parseImprovement(improvementResult.output);
    const resolvedMistakes = improvement.mistakes || verdict.reasoning || validationResult.output.slice(0, 2000) || 'Validation failed; see validation output.';
    const resolvedImprovements = improvement.improvements || 'Fix the issues described in the validation output and re-apply the plan.';

    await prisma.loopIteration.update({
      where: { id: iterationId },
      data: {
        status: 'failed',
        verdict: 'fail',
        mistakes: resolvedMistakes,
        improvements: resolvedImprovements,
        diff,
        buildResults: buildResults as any,
        durationMs: Date.now() - iterStart,
        endedAt: new Date(),
      },
    });
    await publishLoopEvent(this.sessionId, {
      type: 'iteration_end',
      sessionId: this.sessionId,
      n,
      verdict: 'fail',
      mistakes: resolvedMistakes,
      improvements: resolvedImprovements,
    });

    return 'continue';
  }

  /** Run a single agent via the configured engine and persist/stream the output. */
  private async runAgent(opts: {
    agentRunId: string;
    agent: 'coding' | 'validation' | 'improvement';
    prompt: string;
    repoPath: string;
  }): Promise<{ output: string; tokensUsed: number; durationMs: number; errorMessage?: string }> {
    logger.info(`[runner] running ${opts.agent} agent for run ${opts.agentRunId}`);
    const tools = opts.agent === 'coding'
      ? 'read,edit,write'
      : opts.agent === 'validation'
        ? 'read,bash'
        : 'read';
    return this.engine.run({
      prompt: opts.prompt,
      cwd: opts.repoPath,
      signal: this.abortController?.signal,
      tools,
    });
  }

  /** Wait while session is paused, polling every 2s. */
  private async waitForResume(): Promise<void> {
    while (true) {
      await new Promise((r) => setTimeout(r, 2000));
      const fresh = await prisma.loopSession.findUnique({ where: { id: this.sessionId } });
      if (!fresh) return;
      if (fresh.status !== 'paused') return;
    }
  }

  /** Stop the current iteration's agent subprocess. */
  abort(): void {
    if (this.abortController) {
      this.abortController.abort();
    }
  }
}

function isFatalEngineError(message: string): boolean {
  const lower = message.toLowerCase();
  return (
    lower.includes('invalid_grant') ||
    lower.includes('authentication') ||
    lower.includes('unauthorized') ||
    lower.includes('api key') ||
    lower.includes('failed to spawn claude')
  );
}
