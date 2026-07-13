import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { MarkdownEditor } from '@/components';
import { loopsService } from '@/services';
import type { CreateLoopInput } from '@/types';

interface BuildTargetRow {
  label: string;
  path: string;
  command: string;
}

const DEFAULT_PLAN = `# Plan

Describe the work to do here. The coding agent reads this file (plan.md) and implements the next unfinished step each iteration. The validation agent runs your build commands and returns a verdict.

## Steps

- [ ] Step 1: ...
- [ ] Step 2: ...
- [ ] Step 3: ...

## Constraints

- Do not modify X.
- Keep changes minimal.
`;

export default function PlanNew() {
  const navigate = useNavigate();
  const [repoPath, setRepoPath] = useState('');
  const [planMd, setPlanMd] = useState(DEFAULT_PLAN);
  const [maxIterations, setMaxIterations] = useState(50);
  const [targets, setTargets] = useState<BuildTargetRow[]>([
    { label: 'Shared', path: '', command: 'npm run build' },
    { label: 'Dashboard', path: '', command: 'npm run build' },
    { label: 'Backend', path: '', command: 'npm run build' },
  ]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const updateTarget = (i: number, patch: Partial<BuildTargetRow>) => {
    setTargets(prev => prev.map((t, idx) => (idx === i ? { ...t, ...patch } : t)));
  };
  const addTarget = () => setTargets(prev => [...prev, { label: '', path: '', command: 'npm run build' }]);
  const removeTarget = (i: number) => setTargets(prev => prev.filter((_, idx) => idx !== i));

  const startLoop = async () => {
    setError(null);
    if (!repoPath.trim()) { setError('Repo path is required'); return; }
    if (!planMd.trim()) { setError('Plan is required'); return; }
    if (targets.length === 0 || targets.some(t => !t.label.trim() || !t.path.trim() || !t.command.trim())) {
      setError('Every build target needs a label, path, and command');
      return;
    }
    setSubmitting(true);
    try {
      const input: CreateLoopInput = {
        repoPath: repoPath.trim(),
        planMd,
        maxIterations,
        buildTargets: targets.map(t => ({ label: t.label.trim(), path: t.path.trim(), command: t.command.trim() })),
      };
      const session = await loopsService.createLoop(input);
      navigate(`/loops/${session.id}`);
    } catch (e: any) {
      setError(e.message || 'Failed to start loop');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="loop-page">
      <div className="loop-container">
        <h1 className="loop-h1">
          <span className="loop-h1-mark">New</span>
          <span>loop</span>
        </h1>
        <p className="loop-subtitle">
          Write a detailed plan. The coding agent implements it; the validation agent runs your build commands. The loop continues until the plan is complete or max iterations is reached. Every step is persisted for debugging.
        </p>

        <div style={{ marginBottom: '24px' }}>
          <label className="loop-label">Repo path · absolute, must be a git repo on this machine</label>
          <input
            value={repoPath}
            onChange={(e) => setRepoPath(e.target.value)}
            placeholder="/Users/you/project"
            className="loop-input"
          />
        </div>

        <div style={{ marginBottom: '24px' }}>
          <label className="loop-label">Max iterations</label>
          <input
            type="number"
            value={maxIterations}
            onChange={(e) => setMaxIterations(parseInt(e.target.value || '0', 10))}
            min={1}
            max={500}
            className="loop-input"
            style={{ width: '140px' }}
          />
        </div>

        <div style={{ marginBottom: '24px' }}>
          <label className="loop-label">Build targets · validation agent runs each, every iteration</label>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {targets.map((t, i) => (
              <div key={i} className="loop-target-row">
                <input
                  value={t.label}
                  onChange={(e) => updateTarget(i, { label: e.target.value })}
                  placeholder="Label"
                  className="loop-input"
                  style={{ flex: '0 0 140px' }}
                />
                <input
                  value={t.path}
                  onChange={(e) => updateTarget(i, { path: e.target.value })}
                  placeholder="Path (absolute or relative to repo)"
                  className="loop-input"
                  style={{ flex: 1 }}
                />
                <input
                  value={t.command}
                  onChange={(e) => updateTarget(i, { command: e.target.value })}
                  placeholder="npm run build"
                  className="loop-input"
                  style={{ flex: '0 0 220px' }}
                />
                <button onClick={() => removeTarget(i)} className="loop-icon-btn" title="Remove">−</button>
              </div>
            ))}
            <button onClick={addTarget} className="loop-add-btn">+ Add target</button>
          </div>
        </div>

        <div style={{ marginBottom: '24px' }}>
          <label className="loop-label">Plan · markdown, written to plan.md in the repo</label>
          <MarkdownEditor value={planMd} onChange={setPlanMd} minHeight={420} />
        </div>

        {error && <div className="loop-error" style={{ marginBottom: '16px' }}>{error}</div>}

        <div style={{ display: 'flex', gap: '12px' }}>
          <button onClick={startLoop} disabled={submitting} className="loop-btn">
            {submitting ? 'Starting…' : 'Start Loop'}
          </button>
          <button onClick={() => navigate('/loops')} className="loop-btn loop-btn-ghost">
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
