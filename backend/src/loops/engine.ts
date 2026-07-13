import { spawn, ChildProcess } from 'child_process';
import logger from '../utils/logger';
import { runPi } from './pi-client';

const DEFAULT_TIMEOUT_MS = 10 * 60 * 1000; // 10 minutes per agent run

export interface AgentEngine {
  run(opts: {
    prompt: string;
    cwd: string;
    signal?: AbortSignal;
    onOutput?: (chunk: string) => void;
    tools?: string;
  }): Promise<{ output: string; tokensUsed: number; durationMs: number; errorMessage?: string }>;
}

export interface RunEngineOptions {
  prompt: string;
  cwd: string;
  signal?: AbortSignal;
  onOutput?: (chunk: string) => void;
  timeoutMs?: number;
  tools?: string;
}

export interface RunEngineResult {
  output: string;
  tokensUsed: number;
  durationMs: number;
  errorMessage?: string;
}

export interface ClaudeEngineOptions {
  /** Base URL for the Anthropic-compatible endpoint (e.g. https://grid.ai.juspay.net/). */
  baseUrl: string;
  /** Auth token / API key for the endpoint. */
  authToken: string;
  /** Model id, e.g. glm-latest. */
  model: string;
}

export interface PiEngineOptions {
  provider: string;
  model: string;
  apiKey: string;
}

/**
 * Spawn Claude Code CLI in non-interactive --print mode with permissions bypassed.
 *
 * Mirrors the env-var setup from the user's `jclaude` zsh function so the loop
 * can use the Juspay grid Anthropic-compatible endpoint.
 *
 * WARNING: --dangerously-skip-permissions grants full local tool access. Only use
 * in a trusted local environment.
 */
export class ClaudeEngine implements AgentEngine {
  constructor(private opts: ClaudeEngineOptions) {}

  async run(opts: RunEngineOptions): Promise<RunEngineResult> {
    const start = Date.now();
    const args = [
      '-p',
      opts.prompt,
      '--print',
      '--dangerously-skip-permissions',
      '--effort',
      'high',
    ];

    logger.info(`[claude-engine] spawning claude in ${opts.cwd} with model ${this.opts.model}`);
    const child: ChildProcess = spawn('claude', args, {
      cwd: opts.cwd,
      stdio: ['ignore', 'pipe', 'pipe'],
      env: {
        ...process.env,
        // Match jclaude env setup
        ANTHROPIC_BASE_URL: this.opts.baseUrl,
        ANTHROPIC_AUTH_TOKEN: this.opts.authToken,
        ANTHROPIC_MODEL: this.opts.model,
        ANTHROPIC_SMALL_FAST_MODEL: this.opts.model,
        CLAUDE_CODE_SUBAGENT_MODEL: this.opts.model,
        DISABLE_INTERLEAVED_THINKING: 'true',
        API_TIMEOUT_MS: '600000',
        BASH_MAX_TIMEOUT_MS: '300000',
        CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS: '1',
        // Clear Google/Vertex related env to avoid accidental routing
        GEMINI_API_KEY: '',
        GOOGLE_CLOUD_PROJECT: '',
        GOOGLE_APPLICATION_CREDENTIALS: '',
        CLAUDE_CODE_USE_VERTEX: '',
        CLOUD_ML_REGION: '',
        GOOGLE_VERTEX_PROJECT: '',
        ANTHROPIC_VERTEX_PROJECT_ID: '',
      },
    });

    let output = '';
    let errorMessage: string | undefined;

    const abortHandler = () => {
      if (!child.killed) {
        logger.warn('[claude-engine] aborting claude subprocess');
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

    const timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    const timeoutId = setTimeout(() => {
      logger.warn(`[claude-engine] claude run timed out after ${timeoutMs}ms`);
      abortHandler();
      errorMessage = `claude timed out after ${timeoutMs}ms`;
    }, timeoutMs);

    return new Promise<RunEngineResult>((resolve) => {
      const stdout = child.stdout;
      const stderr = child.stderr;
      if (!stdout || !stderr) {
        clearTimeout(timeoutId);
        resolve({ output: '', tokensUsed: 0, durationMs: Date.now() - start, errorMessage: 'claude stdio unavailable' });
        return;
      }

      stdout.setEncoding('utf8');
      stdout.on('data', (chunk: string) => {
        output += chunk;
        if (opts.onOutput) {
          try {
            opts.onOutput(chunk);
          } catch (e) {
            logger.error('[claude-engine] onOutput handler threw', e);
          }
        }
      });

      let stderrBuffer = '';
      stderr.setEncoding('utf8');
      stderr.on('data', (chunk: string) => {
        stderrBuffer += chunk;
      });

      child.on('error', (err) => {
        clearTimeout(timeoutId);
        logger.error('[claude-engine] spawn error', err);
        resolve({
          output,
          tokensUsed: 0,
          durationMs: Date.now() - start,
          errorMessage: `Failed to spawn claude: ${err.message}. Is claude installed and on PATH?`,
        });
      });

      child.on('close', (code) => {
        clearTimeout(timeoutId);
        const durationMs = Date.now() - start;
        if (code !== 0 && !errorMessage) {
          errorMessage = `claude exited with code ${code}` + (stderrBuffer ? `: ${stderrBuffer.slice(0, 2000)}` : '');
        }
        // Claude --print writes the response to stdout; treat all stdout as the LLM output.
        resolve({ output, tokensUsed: 0, durationMs, errorMessage });
      });
    });
  }
}

/**
 * Engine that uses the pi-coding-agent CLI. Works with the same prompts as
 * ClaudeEngine; the runner supplies the appropriate tool allowlist per step.
 */
export class PiEngine implements AgentEngine {
  constructor(private opts: PiEngineOptions) {}

  async run(opts: RunEngineOptions): Promise<RunEngineResult> {
    logger.info(`[pi-engine] running pi in ${opts.cwd} with model ${this.opts.model} (tools: ${opts.tools ?? 'default'})`);
    const result = await runPi({
      prompt: opts.prompt,
      cwd: opts.cwd,
      provider: this.opts.provider,
      model: this.opts.model,
      apiKey: this.opts.apiKey,
      tools: opts.tools,
      signal: opts.signal,
    });
    return {
      output: result.finalText,
      tokensUsed: result.tokensUsed,
      durationMs: result.durationMs,
      errorMessage: result.errorMessage,
    };
  }
}

export type EngineOptions = ClaudeEngineOptions | PiEngineOptions;

export function createEngine(name: string, opts?: EngineOptions): AgentEngine {
  if (name === 'claude') {
    if (!opts || !('authToken' in opts)) throw new Error('ClaudeEngine requires baseUrl, authToken, and model');
    return new ClaudeEngine(opts as ClaudeEngineOptions);
  }
  if (name === 'pi') {
    if (!opts || !('apiKey' in opts)) throw new Error('PiEngine requires provider, model, and apiKey');
    return new PiEngine(opts as PiEngineOptions);
  }
  throw new Error(`Unsupported loop engine: ${name}. Supported: claude, pi`);
}
