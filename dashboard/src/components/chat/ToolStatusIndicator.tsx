import type { ToolStatus } from '@/hooks/use-chat-stream';

interface ToolStatusIndicatorProps {
  currentTool: ToolStatus | null;
  toolHistory: ToolStatus[];
}

// Tool icons
const TOOL_ICONS: Record<string, React.ReactNode> = {
  code: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <polyline points="16 18 22 12 16 6" />
      <polyline points="8 6 2 12 8 18" />
    </svg>
  ),
  file: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
    </svg>
  ),
  link: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
      <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
    </svg>
  ),
  globe: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="12" cy="12" r="10" />
      <line x1="2" y1="12" x2="22" y2="12" />
      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
    </svg>
  ),
  users: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  ),
  message: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  ),
  inbox: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <polyline points="22 12 16 12 14 15 10 15 8 12 2 12" />
      <path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
    </svg>
  ),
  default: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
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
};

export default function ToolStatusIndicator({ currentTool, toolHistory }: ToolStatusIndicatorProps) {
  if (!currentTool && toolHistory.length === 0) return null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', padding: '8px 0' }}>
      {/* Show current tool with animation */}
      {currentTool && (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            color: '#d97757',
            fontSize: '13px',
            fontWeight: 500,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            {TOOL_ICONS[TOOL_ICON_MAP[currentTool.tool] || 'default']}
            <span>{currentTool.label}</span>
            <span className="tool-dots" style={{ marginLeft: '2px' }}>
              <span>.</span><span>.</span><span>.</span>
            </span>
          </div>
        </div>
      )}

      {/* Show completed tools */}
      {toolHistory.filter(t => t.status === 'complete').map((tool, index) => (
        <div
          key={`${tool.tool}-${index}`}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            color: '#6fcf6f',
            fontSize: '12px',
          }}
        >
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="20 6 9 17 4 12" />
          </svg>
          <span>{tool.label}</span>
        </div>
      ))}

      {/* Styles for animation */}
      <style>{`
        .tool-dots span {
          animation: dotPulse 1.4s infinite;
          opacity: 0;
        }
        .tool-dots span:nth-child(1) { animation-delay: 0s; }
        .tool-dots span:nth-child(2) { animation-delay: 0.2s; }
        .tool-dots span:nth-child(3) { animation-delay: 0.4s; }

        @keyframes dotPulse {
          0%, 60%, 100% { opacity: 0; }
          30% { opacity: 1; }
        }
      `}</style>
    </div>
  );
}
