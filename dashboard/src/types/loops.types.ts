export interface BuildTarget {
  id: string;
  sessionId: string;
  label: string;
  path: string;
  command: string;
}

export interface AgentEvent {
  id: string;
  agentRunId: string;
  seq: number;
  type: string;
  toolName?: string | null;
  toolInput?: any;
  toolOutput?: string | null;
  payload?: any;
  createdAt: string;
}

export interface AgentRun {
  id: string;
  iterationId: string;
  agent: 'coding' | 'validation' | 'improvement';
  status: 'running' | 'done' | 'error';
  prompt?: string | null;
  finalText?: string | null;
  tokensUsed: number;
  durationMs: number;
  errorMessage?: string | null;
  createdAt: string;
  events?: AgentEvent[];
}

export interface BuildResult {
  label: string;
  path: string;
  command: string;
  exitCode: number;
  output: string;
  passed: boolean;
}

export interface LoopIteration {
  id: string;
  sessionId: string;
  n: number;
  status: 'running' | 'passed' | 'failed' | 'interrupted';
  verdict?: 'pass' | 'fail' | null;
  improvements?: string | null;
  mistakes?: string | null;
  committed: boolean;
  commitSha?: string | null;
  diff?: string | null;
  buildResults?: BuildResult[] | null;
  tokensUsed: number;
  durationMs: number;
  createdAt: string;
  endedAt?: string | null;
  agentRuns?: AgentRun[];
}

export interface LoopSession {
  id: string;
  repoPath: string;
  planMd: string;
  maxIterations: number;
  status: 'running' | 'paused' | 'stopping' | 'done' | 'maxed' | 'stopped' | 'failed';
  currentIter: number;
  gitBranch?: string | null;
  engine?: string | null;
  errorMessage?: string | null;
  createdAt: string;
  updatedAt: string;
  buildTargets: BuildTarget[];
  iterations?: LoopIteration[];
}

export interface CreateLoopInput {
  repoPath: string;
  planMd: string;
  maxIterations?: number;
  buildTargets: Array<{ label: string; path: string; command: string }>;
}
