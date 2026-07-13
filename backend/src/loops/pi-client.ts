import { spawn, ChildProcess } from 'child_process';
import logger from '../utils/logger';

const DEFAULT_TIMEOUT_MS = 10 * 60 * 1000; // 10 minutes per agent run

export interface PiEvent {
  type: string;
  [key: string]: any;
}

export interface RunPiOptions {
  prompt: string;
  cwd: string;
  provider: string;
  model: string;
  apiKey: string;
  /** Comma-separated tool allowlist, e.g. "read,edit,write". */
  tools?: string;
  onEvent?: (event: PiEvent) => void;
  signal?: AbortSignal;
  timeoutMs?: number;
}

export interface RunPiResult {
  finalText: string;
  tokensUsed: number;
  durationMs: number;
  errorMessage?: string;
}

/**
 * Run the pi-coding-agent CLI in JSON mode and stream events.
 *
 * Spawns `pi --print --mode json --no-session --approve --no-skills --no-prompt-templates
 *        --provider --model --api-key [--tools <tools>] "<prompt>"`
 * in `opts.cwd`, parses each stdout line as a JSON event, and calls onEvent for each.
 * Returns the final assistant text and token usage aggregated from agent_end.
 */
export async function runPi(opts: RunPiOptions): Promise<RunPiResult> {
  const start = Date.now();
  const args: string[] = [
    '--print',
    '--mode', 'json',
    '--no-session',
    '--approve',
    '--no-skills',
    '--no-prompt-templates',
    '--provider', opts.provider,
    '--model', opts.model,
    '--api-key', opts.apiKey,
  ];
  if (opts.tools) {
    args.push('--tools', opts.tools);
  }
  args.push(opts.prompt);

  logger.info(`[pi-client] spawning pi in ${opts.cwd}${opts.tools ? ` (tools: ${opts.tools})` : ''}`);
  const child: ChildProcess = spawn('pi', args, {
    cwd: opts.cwd,
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  let finalText = '';
  let tokensUsed = 0;
  let errorMessage: string | undefined;

  // External abort (e.g. user stop)
  const abortHandler = () => {
    if (!child.killed) {
      logger.warn('[pi-client] aborting pi subprocess');
      child.kill('SIGTERM');
      setTimeout(() => {
        if (!child.killed) child.kill('SIGKILL');
      }, 2000);
    }
  };
  if (opts.signal) {
    if (opts.signal.aborted) abortHandler();
    else opts.signal.addEventListener('abort', abortHandler, { once: true });
  }

  // Default timeout so a run cannot hang forever
  const timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const timeoutId = setTimeout(() => {
    logger.warn(`[pi-client] pi run timed out after ${timeoutMs}ms`);
    abortHandler();
    errorMessage = `pi timed out after ${timeoutMs}ms`;
  }, timeoutMs);

  return new Promise<RunPiResult>((resolve) => {
    let buffer = '';

    const stdout = child.stdout;
    const stderr = child.stderr;
    if (!stdout || !stderr) {
      clearTimeout(timeoutId);
      resolve({ finalText: '', tokensUsed: 0, durationMs: Date.now() - start, errorMessage: 'pi stdio unavailable' });
      return;
    }

    const processLine = (line: string) => {
      line = line.trim();
      if (!line) return;
      let event: PiEvent;
      try {
        event = JSON.parse(line);
      } catch {
        return; // not JSON, skip
      }
      // Extract final assistant text and usage from agent_end
      if (event.type === 'agent_end' && Array.isArray(event.messages)) {
        for (const m of event.messages) {
          if (m.role === 'assistant' && Array.isArray(m.content)) {
            for (const c of m.content) {
              if (c.type === 'text' && typeof c.text === 'string') {
                finalText += c.text;
              }
            }
          }
        }
        if (typeof (event as any).usage === 'object' && (event as any).usage) {
          tokensUsed = ((event as any).usage.totalTokens) || tokensUsed;
        }
      }
      if (event.type === 'error') {
        errorMessage = (event as any).message || (event as any).error || 'pi error';
      }
      if (opts.onEvent) {
        try {
          opts.onEvent(event);
        } catch (e) {
          logger.error('[pi-client] onEvent handler threw', e);
        }
      }
    };

    stdout.setEncoding('utf8');
    stdout.on('data', (chunk: string) => {
      buffer += chunk;
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      for (const line of lines) processLine(line);
    });

    let stderrBuffer = '';
    stderr.setEncoding('utf8');
    stderr.on('data', (chunk: string) => {
      stderrBuffer += chunk;
    });

    child.on('error', (err) => {
      clearTimeout(timeoutId);
      logger.error('[pi-client] spawn error', err);
      resolve({
        finalText,
        tokensUsed,
        durationMs: Date.now() - start,
        errorMessage: `Failed to spawn pi: ${err.message}. Is pi installed and on PATH?`,
      });
    });

    child.on('close', (code) => {
      clearTimeout(timeoutId);
      // flush remaining buffer
      if (buffer) processLine(buffer);
      const durationMs = Date.now() - start;
      if (code !== 0 && !errorMessage && !finalText) {
        errorMessage = `pi exited with code ${code}` + (stderrBuffer ? `: ${stderrBuffer.slice(0, 2000)}` : '');
      }
      resolve({ finalText, tokensUsed, durationMs, errorMessage });
    });
  });
}
