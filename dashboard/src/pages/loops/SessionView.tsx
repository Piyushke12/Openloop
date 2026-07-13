import { useEffect, useRef, useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { marked } from 'marked';
import { loopsService } from '@/services';
import type { LoopSession, LoopIteration, AgentRun, BuildResult } from '@/types';

export default function SessionView() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [session, setSession] = useState<LoopSession | null>(null);
  const [liveEvents, setLiveEvents] = useState<any[]>([]);
  const [showPlan, setShowPlan] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;

    const load = async () => {
      try {
        const s = await loopsService.getLoop(id);
        if (cancelled) return;
        setSession(s);
      } catch (e: any) {
        if (!cancelled) setError(e.message || 'Failed to load loop');
      }
    };
    load();

    const es = loopsService.streamLoop(id, (evt) => {
      if (cancelled) return;
      if (evt.type === 'heartbeat') return;
      setLiveEvents((prev) => [...prev, evt]);
      if (['iteration_end', 'agent_end', 'session_update', 'session_done', 'session_maxed', 'success_message'].includes(evt.type)) {
        load();
      }
    });
    esRef.current = es;

    return () => {
      cancelled = true;
      es.close();
    };
  }, [id]);

  const refresh = async () => {
    if (!id) return;
    try {
      const s = await loopsService.getLoop(id);
      setSession(s);
    } catch (e: any) {
      setError(e.message || 'Failed to load loop');
    }
  };

  const onPause = async () => { if (!id) return; await loopsService.pauseLoop(id); refresh(); };
  const onResume = async () => { if (!id) return; await loopsService.resumeLoop(id); refresh(); };
  const onStop = async () => {
    if (!id) return;
    if (!confirm('Stop this loop? The current iteration will be interrupted.')) return;
    await loopsService.stopLoop(id);
    refresh();
  };
  const onRerun = async () => {
    if (!id) return;
    if (!confirm('Create a fresh copy of this loop and run it again?')) return;
    try {
      const next = await loopsService.rerunLoop(id);
      navigate(`/loops/${next.id}`);
    } catch (e: any) {
      setError(e.message || 'Failed to rerun loop');
    }
  };
  const onDiscuss = async () => {
    if (!id) return;
    try {
      const chat = await loopsService.discussLoop(id);
      navigate(`/chat/${chat.id}`);
    } catch (e: any) {
      setError(e.message || 'Failed to create discussion chat');
    }
  };

  if (error && !session) {
    return (
      <div className="loop-page">
        <div className="loop-container">
          <div className="loop-error">{error}</div>
          <button className="loop-btn loop-btn-ghost" onClick={() => navigate('/loops')}>Back</button>
        </div>
      </div>
    );
  }

  if (!session) {
    return (
      <div className="loop-page">
        <div className="loop-container">
          <div className="loop-empty">Loading loop</div>
        </div>
      </div>
    );
  }

  const progress = Math.min(100, (session.currentIter / session.maxIterations) * 100);
  const iterations = [...(session.iterations || [])].sort((a, b) => b.n - a.n);
  const isRunning = session.status === 'running';
  const isPaused = session.status === 'paused';
  const isStopped = session.status === 'stopping' || session.status === 'stopped';

  return (
    <div className="loop-page">
      <div className="loop-container">
        {/* Header */}
        <div className="loop-session-header">
          <div>
            <h1 className="loop-h1">
              <span className="loop-h1-mark">Loop</span>
              <span>session {session.id.slice(0, 8)}</span>
            </h1>
            <div className="loop-session-meta" style={{ marginTop: '8px' }}>
              <div><strong>repo</strong> {session.repoPath}</div>
              <div>
                <strong>iter</strong> {session.currentIter}/{session.maxIterations}
                {session.gitBranch && <> <strong>branch</strong> {session.gitBranch}</>}
                {session.engine && <> <strong>engine</strong> {session.engine}</>}
              </div>
              <div><strong>started</strong> {new Date(session.createdAt).toLocaleString()}</div>
              {session.errorMessage && (
                <div style={{ color: 'var(--loop-red)' }}><strong>error</strong> {session.errorMessage}</div>
              )}
            </div>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', alignItems: 'flex-end' }}>
            <span className={`loop-status ${session.status}`}>{session.status}</span>
            <div style={{ display: 'flex', gap: '8px' }}>
              {isRunning && <button className="loop-btn loop-btn-ghost" onClick={onPause}>Pause</button>}
              {isPaused && <button className="loop-btn" onClick={onResume}>Resume</button>}
              {!isStopped && <button className="loop-btn loop-btn-danger" onClick={onStop}>Stop</button>}
              <button className="loop-btn loop-btn-ghost" onClick={onDiscuss}>Discuss</button>
              <button className="loop-btn loop-btn-ghost" onClick={onRerun}>Rerun</button>
            </div>
          </div>
        </div>

        {/* Progress */}
        <div className="loop-progress" style={{ marginBottom: '24px' }}>
          <div className="loop-progress-fill" style={{ width: `${progress}%` }} />
        </div>

        {/* Build targets */}
        {session.buildTargets.length > 0 && (
          <div style={{ marginBottom: '24px' }}>
            <span className="loop-label">Build Targets</span>
            <div className="loop-target-chips">
              {session.buildTargets.map((t) => (
                <span key={t.id} className="loop-target-chip" title={t.path}>
                  {t.label} {t.command}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Live stream */}
        {(isRunning || isPaused) && liveEvents.length > 0 && (
          <div className="loop-card" style={{ marginBottom: '24px' }}>
            <div className="loop-card-header">
              <span className="loop-live"><span className="loop-live-dot" />Live</span>
              <span className="loop-label" style={{ margin: 0 }}>Event Stream {liveEvents.length} events</span>
            </div>
            <div className="loop-card-body">
              <LiveEventList events={liveEvents.slice(-50)} />
            </div>
          </div>
        )}

        {/* Plan panel */}
        <div className="loop-card" style={{ marginBottom: '24px' }}>
          <div className="loop-card-header" onClick={() => setShowPlan(!showPlan)}>
            <span className="loop-label" style={{ margin: 0 }}>Plan</span>
            <span className="loop-iter-chevron" style={{ transform: showPlan ? 'rotate(90deg)' : 'none' }}>▶</span>
          </div>
          {showPlan && (
            <div
              className="loop-card-body"
              style={{ fontSize: '13px', lineHeight: '1.7', color: 'var(--loop-text-dim)' }}
              dangerouslySetInnerHTML={{ __html: marked.parse(session.planMd) as string }}
            />
          )}
        </div>

        {/* Iterations */}
        <div>
          <span className="loop-label">Iterations {iterations.length} total</span>
          {iterations.length === 0 ? (
            <div className="loop-empty">No iterations yet.</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginTop: '8px' }}>
              {iterations.map((it) => <IterationCard key={it.id} iteration={it} />)}
            </div>
          )}
        </div>

        <div style={{ marginTop: '32px', display: 'flex', gap: '12px' }}>
          <Link to="/loops" className="loop-btn loop-btn-ghost" style={{ textDecoration: 'none' }}>All loops</Link>
          <Link to="/loops/new" className="loop-btn loop-btn-ghost" style={{ textDecoration: 'none' }}>+ New loop</Link>
        </div>
      </div>
    </div>
  );
}

function IterationCard({ iteration }: { iteration: LoopIteration }) {
  const [open, setOpen] = useState(false);
  const planRun = iteration.agentRuns?.find((r) => r.agent === 'coding');
  const validationRun = iteration.agentRuns?.find((r) => r.agent === 'validation');
  const improvementRun = iteration.agentRuns?.find((r) => r.agent === 'improvement');
  const passed = iteration.verdict === 'pass';
  const statusClass = passed ? 'passed' : iteration.verdict === 'fail' ? 'failed' : iteration.status;

  return (
    <div className={`loop-card loop-iter-card ${open ? 'open' : ''}`}>
      <div className="loop-card-header" onClick={() => setOpen(!open)}>
        <span className="loop-iter-num">#{iteration.n}</span>
        <span className={`loop-status ${statusClass}`}>{iteration.verdict || iteration.status}</span>
        <span className="loop-iter-chevron">▶</span>
        <div className="loop-iter-meta">
          {iteration.committed && <span>committed {iteration.commitSha?.slice(0, 7)}</span>}
          <span>{(iteration.durationMs / 1000).toFixed(1)}s</span>
        </div>
      </div>
      {open && (
        <div className="loop-card-body" style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <StepCard
            step={1}
            title="Plan"
            subtitle="Claude reads the plan and edits files"
            run={planRun}
          />
          <StepCard
            step={2}
            title="Validation"
            subtitle="Builds run; Claude checks diff + output"
            run={validationRun}
            buildResults={iteration.buildResults}
          />
          <StepCard
            step={3}
            title={passed ? 'Success' : 'Improvement'}
            subtitle={passed ? 'Implementation accepted' : 'Claude produces guidance for the next attempt'}
            run={improvementRun}
            successMessage={passed ? (iteration.improvements || 'Implementation matches the plan.') : undefined}
          />
          {iteration.diff && (
            <div>
              <span className="loop-label">Diff</span>
              <pre className="loop-diff">{formatDiff(iteration.diff)}</pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function StepCard({
  step,
  title,
  subtitle,
  run,
  buildResults,
  successMessage,
}: {
  step: number;
  title: string;
  subtitle: string;
  run?: AgentRun;
  buildResults?: BuildResult[] | null;
  successMessage?: string;
}) {
  const [showPrompt, setShowPrompt] = useState(false);

  if (successMessage) {
    return (
      <div className="loop-agent-run" style={{ borderColor: '#2d4a2d' }}>
        <div className="loop-agent-run-header" style={{ color: 'var(--loop-green)' }}>
          <span className="loop-iter-num">{step}</span>
          <span className="loop-agent-label" style={{ color: 'var(--loop-green)' }}>{title}</span>
          <span style={{ marginLeft: 'auto', color: 'var(--loop-green)', fontSize: '11px' }}>done</span>
        </div>
        <div className="loop-agent-run-body">
          <div style={{ color: 'var(--loop-text)', fontSize: '13px', whiteSpace: 'pre-wrap' }}>{successMessage}</div>
        </div>
      </div>
    );
  }

  if (!run) {
    return (
      <div className="loop-agent-run" style={{ opacity: 0.6 }}>
        <div className="loop-agent-run-header">
          <span className="loop-iter-num">{step}</span>
          <span className="loop-agent-label">{title}</span>
          <span style={{ marginLeft: 'auto', color: 'var(--loop-text-faint)', fontSize: '11px' }}>pending</span>
        </div>
        <div className="loop-agent-run-body">
          <div className="loop-empty" style={{ padding: '12px' }}>{subtitle}</div>
        </div>
      </div>
    );
  }

  return (
    <div className="loop-agent-run">
      <div className="loop-agent-run-header">
        <span className="loop-iter-num">{step}</span>
        <span className={`loop-agent-label ${run.agent}`}>{title}</span>
        <span className="loop-status" style={{
          color: run.status === 'error' ? 'var(--loop-red)' : 'var(--loop-text-dim)',
          borderColor: run.status === 'error' ? '#4a2424' : 'var(--loop-border)',
          backgroundColor: 'var(--loop-bg-elev)',
        }}>{run.status}</span>
        <span style={{ marginLeft: 'auto', color: 'var(--loop-text-faint)', fontSize: '11px' }}>
          {(run.durationMs / 1000).toFixed(1)}s
        </span>
      </div>
      <div className="loop-agent-run-body">
        {run.errorMessage && <div className="loop-error" style={{ marginBottom: '12px' }}>{run.errorMessage}</div>}
        {run.prompt && (
          <div style={{ marginBottom: '12px' }}>
            <button
              className="loop-btn loop-btn-ghost"
              style={{ padding: '4px 12px', fontSize: '10px', marginBottom: '8px' }}
              onClick={() => setShowPrompt(!showPrompt)}
            >
              {showPrompt ? 'Hide prompt' : 'Show prompt'}
            </button>
            {showPrompt && <pre className="loop-pre" style={{ maxHeight: '300px' }}>{run.prompt}</pre>}
          </div>
        )}
        {run.finalText && (
          <div>
            <span className="loop-label">LLM output</span>
            <pre className="loop-pre" style={{ maxHeight: '360px' }}>{run.finalText}</pre>
          </div>
        )}
        {buildResults && buildResults.length > 0 && (
          <div style={{ marginTop: '12px' }}>
            <span className="loop-label">Build results</span>
            {buildResults.map((br) => (
              <div key={br.label} style={{ marginBottom: '8px', border: '1px solid var(--loop-border-soft)', borderRadius: '3px' }}>
                <div style={{ padding: '6px 10px', backgroundColor: 'var(--loop-bg-elev-2)', fontFamily: 'var(--loop-mono)', fontSize: '11px', display: 'flex', justifyContent: 'space-between' }}>
                  <span>{br.label}: <code>{br.command}</code></span>
                  <span style={{ color: br.passed ? 'var(--loop-green)' : 'var(--loop-red)' }}>{br.passed ? 'PASS' : 'FAIL'} (exit {br.exitCode})</span>
                </div>
                <pre className="loop-pre" style={{ maxHeight: '160px', border: 'none' }}>{br.output}</pre>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function LiveEventList({ events }: { events: any[] }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1px' }}>
      {events.map((ev) => (
        <div key={ev.id} className="loop-event-row">
          <span className="loop-event-seq">{ev.seq}</span>
          <span className={`loop-event-type ${ev.type}`}>{ev.type}</span>
          {ev.agent && <span className="loop-event-tool">{ev.agent}</span>}
        </div>
      ))}
    </div>
  );
}

function formatDiff(diff: string): string {
  return diff
    .split('\n')
    .map((line) => {
      if (line.startsWith('+') && !line.startsWith('+++')) return `+ ${line.slice(1)}`;
      if (line.startsWith('-') && !line.startsWith('---')) return `- ${line.slice(1)}`;
      return line;
    })
    .join('\n');
}
