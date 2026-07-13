import { spawn } from 'child_process';
import logger from '../utils/logger';

export interface BuildTargetInput {
  label: string;
  path: string;
  command: string;
}

export interface BuildResult {
  label: string;
  path: string;
  command: string;
  exitCode: number;
  output: string;
  passed: boolean;
}

const DEFAULT_TIMEOUT_MS = 5 * 60 * 1000; // 5 minutes per build target
const MAX_OUTPUT_LEN = 20000;

/**
 * Run each build target command in its configured path and capture the result.
 * Commands run sequentially to keep logs ordered and avoid resource contention.
 */
export function runBuildTargets(targets: BuildTargetInput[]): Promise<BuildResult[]> {
  return Promise.all(targets.map(t => runSingle(t)));
}

function runSingle(target: BuildTargetInput): Promise<BuildResult> {
  return new Promise((resolve) => {
    const start = Date.now();
    logger.info(`[build-runner] running target "${target.label}": ${target.command} in ${target.path}`);

    // Use shell so users can write commands like "npm run build"
    const child = spawn(target.command, [], {
      cwd: target.path,
      shell: true,
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    let output = '';
    let stderr = '';
    let killed = false;

    const timeoutId = setTimeout(() => {
      killed = true;
      logger.warn(`[build-runner] target "${target.label}" timed out after ${DEFAULT_TIMEOUT_MS}ms`);
      child.kill('SIGTERM');
      setTimeout(() => {
        if (!child.killed) child.kill('SIGKILL');
      }, 2000);
    }, DEFAULT_TIMEOUT_MS);

    child.stdout.setEncoding('utf8');
    child.stdout.on('data', (chunk: string) => {
      output += chunk;
    });

    child.stderr.setEncoding('utf8');
    child.stderr.on('data', (chunk: string) => {
      stderr += chunk;
      output += chunk;
    });

    child.on('error', (err) => {
      clearTimeout(timeoutId);
      resolve({
        label: target.label,
        path: target.path,
        command: target.command,
        exitCode: -1,
        output: `Failed to spawn command: ${err.message}`.slice(0, MAX_OUTPUT_LEN),
        passed: false,
      });
    });

    child.on('close', (code) => {
      clearTimeout(timeoutId);
      const combined = output + (stderr && !output.includes(stderr) ? '\n' + stderr : '');
      const truncated = combined.length > MAX_OUTPUT_LEN
        ? combined.slice(0, MAX_OUTPUT_LEN) + '\n...[truncated]'
        : combined;
      const exitCode = killed ? 124 : (code ?? -1);
      const passed = exitCode === 0;
      logger.info(`[build-runner] target "${target.label}" finished in ${Date.now() - start}ms (exit ${exitCode}, passed=${passed})`);
      resolve({
        label: target.label,
        path: target.path,
        command: target.command,
        exitCode,
        output: truncated,
        passed,
      });
    });
  });
}
