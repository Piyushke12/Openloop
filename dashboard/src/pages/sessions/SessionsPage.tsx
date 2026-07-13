import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { loopsService, chatsService } from '@/services';
import type { LoopSession } from '@/types';

interface ChatRow {
  id: string;
  title: string;
  updatedAt: string;
}

type Mode = 'all' | 'loop' | 'chat';

interface SessionsPageProps {
  mode: Mode;
}

const TAB_MODES: Mode[] = ['all', 'loop', 'chat'];

export default function SessionsPage({ mode }: SessionsPageProps) {
  const navigate = useNavigate();
  const [loops, setLoops] = useState<LoopSession[]>([]);
  const [chats, setChats] = useState<ChatRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [tab, setTab] = useState<Mode>(mode);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [loopData, chatData] = await Promise.all([
        loopsService.listLoops(),
        chatsService.listChats(),
      ]);
      setLoops(loopData);
      setChats(chatData.map((c) => ({ id: c.id, title: c.title, updatedAt: c.updatedAt })));
    } catch (e: any) {
      setError(e.message || 'Failed to load sessions');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    setTab(mode);
  }, [mode]);

  const filtered = useMemo(() => {
    const q = query.toLowerCase().trim();
    const loopRows = loops
      .filter(() => tab === 'all' || tab === 'loop')
      .map((s) => ({
        type: 'loop' as const,
        data: s,
        sortTs: new Date(s.createdAt).getTime(),
        search: `${repoName(s.repoPath)} ${s.gitBranch || ''} ${s.planMd}`.toLowerCase(),
      }));
    const chatRows = chats
      .filter(() => tab === 'all' || tab === 'chat')
      .map((c) => ({
        type: 'chat' as const,
        data: c,
        sortTs: new Date(c.updatedAt).getTime(),
        search: c.title.toLowerCase(),
      }));
    const combined = [...loopRows, ...chatRows]
      .filter((r) => !q || r.search.includes(q))
      .sort((a, b) => b.sortTs - a.sortTs);
    return combined;
  }, [loops, chats, tab, query]);

  const counts = useMemo(() => {
    return {
      total: loops.length,
      running: loops.filter((s) => s.status === 'running').length,
      passed: loops.filter((s) => s.status === 'done').length,
      failed: loops.filter((s) => ['failed', 'maxed', 'stopped'].includes(s.status)).length,
    };
  }, [loops]);

  const handleNewChat = async () => {
    try {
      const chat = await chatsService.createChat();
      navigate(`/chat/${chat.id}`);
    } catch (e: any) {
      alert(e.message || 'Failed to create chat');
    }
  };

  const title = mode === 'chat' ? 'Chats' : mode === 'loop' ? 'Loops' : 'Sessions';
  const subtitle =
    mode === 'chat'
      ? 'Conversations and brainstorming sessions.'
      : mode === 'loop'
      ? 'Continuous code-improvement sessions against your repos.'
      : 'Every loop and chat you’ve run, in one place.';

  return (
    <>
      <div className="page-header">
        <div className="page-title-row">
          <div className="page-icon">
            <LoopIcon />
          </div>
          <div className="page-title">
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>
        </div>

        <div className="header-right">
          <div className="stat-block">
            <div className="num loop">{counts.total}</div>
            <div className="lbl">Total</div>
          </div>
          <div className="stat-block">
            <div className="num">{counts.running}</div>
            <div className="lbl">Running</div>
          </div>
          <div className="stat-block">
            <div className="num">{counts.passed}</div>
            <div className="lbl">Passed</div>
          </div>
          <div className="stat-block">
            <div className="num">{counts.failed}</div>
            <div className="lbl">Failed</div>
          </div>
          <button onClick={handleNewChat} className="btn-primary">
            <ChatIcon />
            New chat
          </button>
          <Link to="/loops/new" className="btn-primary">
            <PlusIcon />
            New loop
          </Link>
        </div>
      </div>

      <div className="toolbar">
        <div className="tabs">
          {TAB_MODES.map((m) => (
            <button
              key={m}
              className={tab === m ? 'active' : ''}
              onClick={() => setTab(m)}
            >
              {m.charAt(0).toUpperCase() + m.slice(1)}
            </button>
          ))}
        </div>
        <div className="search">
          <SearchIcon />
          <input
            type="text"
            placeholder="Search sessions..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div className="status-pills">
          <div className="status-pill dot-running">Running <b>{counts.running}</b></div>
          <div className="status-pill dot-pass">Passed <b>{counts.passed}</b></div>
          <div className="status-pill dot-fail">Failed <b>{counts.failed}</b></div>
        </div>
      </div>

      {error && <div className="ol-error" style={{ marginBottom: '16px' }}>{error}</div>}

      <div className="section-label">
        {tab === 'all' ? 'All sessions' : tab === 'loop' ? 'Loops' : 'Chats'} · <b>{filtered.length}</b>
      </div>

      {loading && <div style={{ color: 'var(--text-faint)', padding: '24px 0' }}>Loading sessions…</div>}

      {!loading && filtered.length === 0 && !error && (
        <div className="table">
          <div className="row" style={{ justifyContent: 'center', color: 'var(--text-faint)' }}>
            No sessions found.
          </div>
        </div>
      )}

      {!loading && filtered.length > 0 && (
        <div className="table">
          {filtered.map((item) =>
            item.type === 'loop' ? (
              <LoopRow key={item.data.id} session={item.data} />
            ) : (
              <ChatRowComponent key={item.data.id} chat={item.data} />
            )
          )}
        </div>
      )}
    </>
  );
}

function LoopRow({ session }: { session: LoopSession }) {
  const status = sessionStatus(session);
  const statusDotClass = status === 'pass' ? 'pass' : status === 'fail' ? 'fail' : 'warn';
  const statusText = session.status === 'running' ? 'Running' : session.status === 'done' ? 'Passed' : 'Failed';
  const statusClass = status === 'pass' ? 'pass' : status === 'fail' ? 'fail' : 'warn';
  const ringBg = ringColor(session);
  const initials = repoInitials(session.repoPath);
  const desc = firstLine(session.planMd);

  return (
    <Link to={`/loops/${session.id}`} className="row">
      <div
        className="row-avatar ringed"
        style={{ background: ringBg.gradient }}
        title={`Iteration ring: ${session.currentIter}/${session.maxIterations}`}
      >
        <div className="core" style={{ background: ringBg.coreBg, color: ringBg.coreColor }}>
          {initials}
        </div>
        <div className={`status-dot ${statusDotClass}`} />
      </div>
      <div className="row-name">
        <div className="title">{repoName(session.repoPath)}</div>
        <div className="sub">
          {session.gitBranch || 'main'} · {session.currentIter}/{session.maxIterations}
        </div>
      </div>
      <div className={`row-desc${desc ? '' : ' empty'}`}>{desc || 'No plan description'}</div>
      <div className="row-tags">
        <span className="tag loop">Loop</span>
        {session.engine && <span className="tag">{session.engine}</span>}
      </div>
      <div className="row-owner">
        <div className="oav" style={{ background: 'var(--loop)' }}>PK</div>
        <div className="oname">Piyush K.</div>
      </div>
      <div className={`row-status ${statusClass}`}>
        {session.status === 'running' && <span className="pulse-dot" />}
        {statusText}
      </div>
      <div className="row-chevron">
        <ChevronIcon />
      </div>
    </Link>
  );
}

function ChatRowComponent({ chat }: { chat: ChatRow }) {
  const initials = chatInitials(chat.title);
  return (
    <Link to={`/chat/${chat.id}`} className="row">
      <div className="row-avatar">
        <div className="core" style={{ background: 'var(--chat-soft)', color: 'var(--chat)', inset: 0 }}>
          {initials}
        </div>
      </div>
      <div className="row-name">
        <div className="title">{chat.title}</div>
        <div className="sub">{timeAgo(new Date(chat.updatedAt))}</div>
      </div>
      <div className="row-desc empty">Chat conversation</div>
      <div className="row-tags">
        <span className="tag chat">Chat</span>
      </div>
      <div className="row-owner">
        <div className="oav" style={{ background: 'var(--loop)' }}>PK</div>
        <div className="oname">Piyush K.</div>
      </div>
      <div className="row-status dim">—</div>
      <div className="row-chevron">
        <ChevronIcon />
      </div>
    </Link>
  );
}

function sessionStatus(session: LoopSession): 'pass' | 'fail' | 'warn' {
  if (session.status === 'running' || session.status === 'paused' || session.status === 'stopping') return 'warn';
  if (session.status === 'done') return 'pass';
  return 'fail';
}

function ringColor(session: LoopSession) {
  const status = sessionStatus(session);
  if (status === 'pass') return { gradient: '#1a3733', coreBg: '#0d211e', coreColor: '#4CC9C0' };
  if (status === 'fail') return { gradient: '#3a1e22', coreBg: '#210f12', coreColor: '#FB7185' };
  return { gradient: '#3a2f18', coreBg: '#211b0d', coreColor: '#F5C144' };
}

function repoName(path: string): string {
  return path.split('/').filter(Boolean).pop() || path;
}

function repoInitials(path: string): string {
  const name = repoName(path);
  const parts = name.split(/[-_]/).filter(Boolean);
  if (parts.length >= 2) return (parts[0]!.charAt(0) + parts[1]!.charAt(0)).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

function chatInitials(title: string): string {
  const words = title.split(/\s+/).filter(Boolean);
  if (words.length >= 2) return (words[0]!.charAt(0) + words[1]!.charAt(0)).toUpperCase();
  return title.slice(0, 2).toUpperCase();
}

function firstLine(md: string): string {
  const line = md.split('\n').map((l) => l.trim()).find((l) => l.length > 0 && !l.startsWith('#'));
  return line || '';
}

function timeAgo(date: Date): string {
  const seconds = Math.floor((Date.now() - date.getTime()) / 1000);
  if (seconds < 60) return 'just now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function LoopIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 20 20" fill="none">
      <path d="M10 3C14 3 17 6.1 17 10C17 12.8 15.3 15.2 12.9 16.2" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
      <path d="M10 17C6 17 3 13.9 3 10C3 7.2 4.7 4.8 7.1 3.8" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
      <path d="M12.9 13L13.2 16.4L16.5 15.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 20 20" fill="none">
      <path d="M10 4V16M4 10H16" stroke="#052723" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function SearchIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none">
      <circle cx="9" cy="9" r="5.5" stroke="currentColor" strokeWidth="1.6" />
      <path d="M17 17L13.5 13.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

function ChevronIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 20 20" fill="none">
      <path d="M7.5 4.5L13 10L7.5 15.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ChatIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 20 20" fill="none">
      <path d="M3 10C3 6.1 6.6 3 11 3C15.4 3 18 6 18 9.5C18 13 15.4 15.5 11 15.5C10.1 15.5 9.3 15.4 8.5 15.1L4.5 17L5.5 13.7C4 12.4 3 11.1 3 10Z" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" />
    </svg>
  );
}
