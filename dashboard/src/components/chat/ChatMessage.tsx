import { useState } from 'react';
import type { ChatMessageProps } from './ChatMessage.types';
import { marked } from 'marked';
import { Copy, Check } from 'lucide-react';

// Configure marked to return HTML synchronously
marked.setOptions({
  breaks: true,
  gfm: true,
  async: false,
});

// Pre-process markdown to fix nested list formatting
// Converts numbered sub-items under a parent (ending with :) to indented bullets
function preprocessMarkdown(text: string): string {
  const parentPattern = /^\d+\.\s+[^:]+:/m;
  const lines = text.split('\n');
  const result: string[] = [];
  let inSublist = false;

  for (const line of lines) {
    const isNumberedItem = /^\d+\.\s+/.test(line);
    const isParent = parentPattern.test(line);

    if (isParent) {
      inSublist = true;
      result.push(line);
    } else if (inSublist && isNumberedItem) {
      // Convert to bullet
      result.push(line.replace(/^\d+\.\s+/, '  - '));
    } else {
      inSublist = false;
      result.push(line);
    }
  }

  return result.join('\n');
}

function renderMarkdown(text: string): string {
  try {
    const processed = preprocessMarkdown(text);
    return marked.parse(processed) as string;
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
      <div style={{ flex: 1, minWidth: 0, maxWidth: 'calc(100% - 40px)', display: 'flex', flexDirection: 'column', alignItems: isUser ? 'flex-end' : 'flex-start' }}>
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
              overflow: 'hidden',
              maxWidth: '100%',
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
    </div>
  );
}
