import type { AgentStatus, ToolStatus } from '@/hooks/use-chat-stream';

interface AgentActivityIndicatorProps {
  agents: AgentStatus[];
}

// Tool icons mapping
const TOOL_ICONS: Record<string, React.ReactNode> = {
  code: (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <polyline points="16 18 22 12 16 6" />
      <polyline points="8 6 2 12 8 18" />
    </svg>
  ),
  file: (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
    </svg>
  ),
  link: (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
      <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
    </svg>
  ),
  globe: (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="12" cy="12" r="10" />
      <line x1="2" y1="12" x2="22" y2="12" />
      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
    </svg>
  ),
  users: (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  ),
  message: (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  ),
  inbox: (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <polyline points="22 12 16 12 14 15 10 15 8 12 2 12" />
      <path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
    </svg>
  ),
  default: (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="12" cy="12" r="3" />
    </svg>
  ),
};

const TOOL_ICON_MAP: Record<string, string> = {
  search_code: 'code',
  get_file_content: 'file',
  find_related: 'link',
  web_search: 'globe',
  delegate_multiple: 'users',
  send_message: 'message',
  read_messages: 'inbox',
  browser_navigate: 'globe',
  browser_step: 'default',
  browser_task: 'globe',
};

function ToolIndicator({ tool, isRunning, agentColor }: { tool: ToolStatus; isRunning: boolean; agentColor: string }) {
  const iconKey = TOOL_ICON_MAP[tool.tool] || 'default';

  return (
    <div style={{
      display: 'flex',
      alignItems: 'center',
      gap: '6px',
      color: isRunning ? '#d97757' : '#666',
      fontSize: '12px',
      padding: '4px 0',
    }}>
      <span style={{ color: isRunning ? agentColor : '#555' }}>
        {TOOL_ICONS[iconKey]}
      </span>
      <span>{tool.label}</span>
      {isRunning && (
        <span className="tool-dots">
          <span>.</span><span>.</span><span>.</span>
        </span>
      )}
      {!isRunning && (
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#6fcf6f" strokeWidth="3" style={{ marginLeft: '2px' }}>
          <polyline points="20 6 9 17 4 12" />
        </svg>
      )}
    </div>
  );
}

// Agent color map (same as hook)
const AGENT_COLORS: Record<string, string> = {
  coordinator: '#d97757',
  luffy: '#d97757',
  browser: '#4ade80',
  repo: '#60a5fa',
  explore: '#a78bfa',
  plan: '#f472b6',
  verify: '#34d399',
  general: '#fbbf24',
};

const agentColor = '#d97757'; // Default fallback

export default function AgentActivityIndicator({ agents }: AgentActivityIndicatorProps) {
  if (!agents || agents.length === 0) return null;

  // Sort: running agents first, then completed
  const sortedAgents = [...agents].sort((a, b) => {
    if (a.status === 'running' && b.status !== 'running') return -1;
    if (a.status !== 'running' && b.status === 'running') return 1;
    return 0;
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', paddingLeft: '40px' }}>
      {sortedAgents.map((agent, idx) => {
        const isRunning = agent.status === 'running';
        const color = AGENT_COLORS[agent.agent] || '#888';
        const tools = agent.tools || [];
        const completedTools = tools.filter(t => t.status === 'complete');
        const runningTools = tools.filter(t => t.status === 'running');
        const currentTool = agent.currentTool;

        return (
          <div key={`${agent.agent}-${idx}`} style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '4px',
            opacity: isRunning ? 1 : 0.5,
            transition: 'opacity 0.3s ease',
          }}>
            {/* Agent header */}
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              padding: '8px 12px',
              backgroundColor: isRunning ? '#2a2a2a' : '#1f1f1f',
              borderRadius: '8px',
              border: `1px solid ${color}33`,
              color: '#e5e5e5',
              fontSize: '13px',
              maxWidth: 'fit-content',
            }}>
              {/* Pulsing indicator for running agents */}
              {isRunning && (
                <div style={{
                  width: '8px',
                  height: '8px',
                  backgroundColor: color,
                  borderRadius: '50%',
                  animation: 'pulse 1.5s infinite',
                  boxShadow: `0 0 6px ${color}`,
                }} />
              )}
              {!isRunning && (
                <div style={{
                  width: '8px',
                  height: '8px',
                  backgroundColor: color,
                  borderRadius: '50%',
                  opacity: 0.6,
                }} />
              )}
              <span style={{ fontWeight: 500, color: '#e5e5e5' }}>{agent.label}</span>

              {/* Task description */}
              {agent.task && (
                <>
                  <span style={{ color: '#444' }}>|</span>
                  <span style={{ color: '#888', maxWidth: '200px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {agent.task}
                  </span>
                </>
              )}

              {/* Running animation dots */}
              {isRunning && (
                <span className="agent-dots" style={{ marginLeft: '4px' }}>
                  <span style={{ animation: 'dotPulse 1.4s infinite', opacity: 0 }}>.</span>
                  <span style={{ animation: 'dotPulse 1.4s infinite 0.2s', opacity: 0 }}>.</span>
                  <span style={{ animation: 'dotPulse 1.4s infinite 0.4s', opacity: 0 }}>.</span>
                </span>
              )}
            </div>

            {/* Tool calls - show current tool with indent */}
            {(currentTool || runningTools.length > 0) && (
              <div style={{
                display: 'flex',
                flexDirection: 'column',
                gap: '2px',
                paddingLeft: '26px',
                marginTop: '2px',
              }}>
                {currentTool && (
                  <ToolIndicator tool={currentTool} isRunning={true} agentColor={color} />
                )}
              </div>
            )}

            {/* Show completed tools if any (smaller, less prominent) */}
            {completedTools.length > 0 && (
              <div style={{
                display: 'flex',
                flexDirection: 'column',
                gap: '1px',
                paddingLeft: '26px',
                opacity: 0.7,
              }}>
                {completedTools.slice(-3).map((tool, tidx) => (
                  <ToolIndicator key={`${tool.tool}-${tidx}`} tool={tool} isRunning={false} agentColor={color} />
                ))}
              </div>
            )}
          </div>
        );
      })}

      <style>{`
        @keyframes pulse {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.6; transform: scale(0.9); }
        }
        @keyframes dotPulse {
          0%, 60%, 100% { opacity: 0; }
          30% { opacity: 1; }
        }
        .tool-dots span {
          animation: dotPulse 1.4s infinite;
          opacity: 0;
          color: #d97757;
        }
        .tool-dots span:nth-child(1) { animation-delay: 0s; }
        .tool-dots span:nth-child(2) { animation-delay: 0.2s; }
        .tool-dots span:nth-child(3) { animation-delay: 0.4s; }
      `}</style>
    </div>
  );
}
