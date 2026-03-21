import { useState } from 'react';
import type { ChatMessageProps } from './ChatMessage.types';
import { marked } from 'marked';
import { Copy, Check } from 'lucide-react';

// Configure marked to return HTML
marked.setOptions({
  breaks: true,
  gfm: true,
});

function renderMarkdown(text: string): string {
  try {
    return marked.parse(text) as string;
  } catch {
    return text;
  }
}

export default function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === 'user';
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy:', err);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: isUser ? 'row-reverse' : 'row', gap: '12px' }}>
      {/* Avatar - Only show for bot messages */}
      {!isUser && (
        <div style={{ flexShrink: 0, paddingTop: '4px' }}>
          <div style={{ width: '28px', height: '28px', borderRadius: '50%', backgroundColor: '#d97757', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <svg viewBox="0 0 24 24" style={{ width: '16px', height: '16px', color: 'white' }} fill="currentColor">
              <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"/>
            </svg>
          </div>
        </div>
      )}

      {/* Message content */}
      <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', alignItems: isUser ? 'flex-end' : 'flex-start' }}>
        {/* Header with name and timestamp */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px', flexDirection: isUser ? 'row-reverse' : 'row' }}>
          <span style={{ fontSize: '14px', fontWeight: 500, color: '#e5e5e5' }}>
            {isUser ? 'You' : 'Super Agent'}
          </span>
          <span style={{ fontSize: '12px', color: '#666' }}>
            {message.timestamp.toLocaleTimeString([], {
              hour: '2-digit',
              minute: '2-digit',
            })}
          </span>
        </div>

        {/* Message bubble */}
        {isUser ? (
          <div style={{ fontSize: '15px', lineHeight: '1.6', color: '#e5e5e5', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
            {message.content}
          </div>
        ) : (
          <div
            className="markdown-content"
            style={{
              fontSize: '15px',
              lineHeight: '1.7',
              color: '#e5e5e5',
              wordBreak: 'break-word',
            }}
            dangerouslySetInnerHTML={{ __html: renderMarkdown(message.content) }}
          />
        )}

        {/* Copy button for bot messages */}
        {!isUser && (
          <button
            onClick={handleCopy}
            title={copied ? 'Copied!' : 'Copy to clipboard'}
            style={{
              marginTop: '8px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '6px',
              backgroundColor: 'transparent',
              border: 'none',
              borderRadius: '6px',
              color: copied ? '#6fcf6f' : '#666',
              cursor: 'pointer',
              transition: 'all 0.2s ease',
            }}
            onMouseEnter={(e) => {
              if (!copied) {
                e.currentTarget.style.color = '#aaa';
                e.currentTarget.style.backgroundColor = '#2a2a2a';
              }
            }}
            onMouseLeave={(e) => {
              if (!copied) {
                e.currentTarget.style.color = '#666';
                e.currentTarget.style.backgroundColor = 'transparent';
              }
            }}
          >
            {copied ? (
              <Check size={16} />
            ) : (
              <Copy size={16} />
            )}
          </button>
        )}
      </div>

      {/* Markdown styles */}
      <style>{`
        .markdown-content h1 {
          font-size: 22px;
          font-weight: 600;
          color: #f5f5f5;
          margin: 20px 0 12px 0;
          padding-bottom: 8px;
          border-bottom: 1px solid #333;
        }
        .markdown-content h2 {
          font-size: 18px;
          font-weight: 600;
          color: #f5f5f5;
          margin: 18px 0 10px 0;
        }
        .markdown-content h3 {
          font-size: 16px;
          font-weight: 600;
          color: #e5e5e5;
          margin: 16px 0 8px 0;
        }
        .markdown-content h4 {
          font-size: 15px;
          font-weight: 600;
          color: #e5e5e5;
          margin: 14px 0 6px 0;
        }
        .markdown-content p {
          margin: 8px 0;
        }
        .markdown-content strong {
          font-weight: 600;
          color: #fff;
        }
        .markdown-content em {
          font-style: italic;
          color: #ccc;
        }
        .markdown-content ul, .markdown-content ol {
          margin: 10px 0;
          padding-left: 24px;
        }
        .markdown-content li {
          margin: 6px 0;
          line-height: 1.6;
        }
        .markdown-content code {
          background: #2a2a2a;
          padding: 2px 6px;
          border-radius: 4px;
          font-family: 'SF Mono', Monaco, 'Andale Mono', monospace;
          font-size: 13px;
          color: #f8f8f2;
        }
        .markdown-content pre {
          background: #2a2a2a;
          padding: 12px 16px;
          border-radius: 8px;
          overflow-x: auto;
          margin: 12px 0;
        }
        .markdown-content pre code {
          background: none;
          padding: 0;
        }
        .markdown-content blockquote {
          border-left: 3px solid #d97757;
          padding-left: 16px;
          margin: 12px 0;
          color: #aaa;
        }
        .markdown-content a {
          color: #d97757;
          text-decoration: none;
        }
        .markdown-content a:hover {
          text-decoration: underline;
        }
        .markdown-content hr {
          border: none;
          border-top: 1px solid #333;
          margin: 16px 0;
        }
      `}</style>
    </div>
  );
}
