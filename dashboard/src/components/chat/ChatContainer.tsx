import { useRef, useEffect, useState } from 'react';
import type { ChatContainerProps } from './ChatContainer.types';
import ChatMessage from './ChatMessage';
import AgentActivityIndicator from './AgentActivityIndicator';
import type { ToolStatus, AgentStatus } from '@/hooks/use-chat-stream';

interface ExtendedChatContainerProps extends ChatContainerProps {
  currentTool?: ToolStatus | null;
  toolHistory?: ToolStatus[];
  currentAgent?: AgentStatus | null;
  agentHistory?: AgentStatus[];
  chatId?: string;
}

export default function ChatContainer({ messages, isLoading, onSend, currentTool, toolHistory, currentAgent, agentHistory, chatId }: ExtendedChatContainerProps) {
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const [inputValue, setInputValue] = useState('');
  const [isFocused, setIsFocused] = useState(false);

  // Auto-focus input on mount and when chat changes
  useEffect(() => {
    inputRef.current?.focus();
  }, [chatId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading, currentTool, currentAgent]);

  const handleSend = () => {
    if (inputValue.trim() && !isLoading) {
      onSend(inputValue.trim());
      setInputValue('');
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', backgroundColor: '#1a1a1a' }}>
      {/* Messages area */}
      <div style={{ flex: 1, overflowY: 'auto' }}>
        <div style={{ maxWidth: '48rem', margin: '0 auto', padding: '24px 16px' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
            {messages.map((message) => (
              <ChatMessage key={message.id} message={message} />
            ))}

            {/* Agent Activity Indicator - Shows agents with their tool calls */}
            {isLoading && agentHistory && agentHistory.length > 0 && (
              <AgentActivityIndicator agents={agentHistory} />
            )}

            {/* Default loading dots when no agent activity yet */}
            {isLoading && (!agentHistory || agentHistory.length === 0) && (
              <div style={{ display: 'flex', justifyContent: 'flex-start' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#666', padding: '8px 0', paddingLeft: '40px' }}>
                  <div style={{ display: 'flex', gap: '4px' }}>
                    <span style={{ width: '6px', height: '6px', backgroundColor: '#666', borderRadius: '50%', animation: 'bounce 1s infinite' }} />
                    <span style={{ width: '6px', height: '6px', backgroundColor: '#666', borderRadius: '50%', animation: 'bounce 1s infinite 0.15s' }} />
                    <span style={{ width: '6px', height: '6px', backgroundColor: '#666', borderRadius: '50%', animation: 'bounce 1s infinite 0.3s' }} />
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>
        </div>
      </div>

      {/* Input area */}
      <div style={{ backgroundColor: '#1a1a1a' }}>
        <div style={{ maxWidth: '48rem', margin: '0 auto', padding: '0 16px 24px' }}>
          <div
            style={{
              position: 'relative',
              backgroundColor: '#2a2a2a',
              borderRadius: '16px',
              border: `1px solid ${isFocused ? '#555' : '#333'}`,
              transition: 'all 0.2s'
            }}
          >
            <textarea
              ref={inputRef}
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={handleKeyDown}
              onFocus={() => setIsFocused(true)}
              onBlur={() => setIsFocused(false)}
              placeholder="Reply to AI..."
              rows={1}
              style={{
                width: '100%',
                padding: '14px 16px',
                backgroundColor: 'transparent',
                color: '#e5e5e5',
                fontSize: '15px',
                border: 'none',
                outline: 'none',
                resize: 'none',
                minHeight: '52px',
                maxHeight: '200px'
              }}
            />
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '4px 8px 8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '2px' }}>
                <button style={{ padding: '8px', color: '#666', backgroundColor: 'transparent', border: 'none', borderRadius: '8px', cursor: 'pointer' }}>
                  <svg style={{ width: '20px', height: '20px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M12 5v14M5 12h14"/>
                  </svg>
                </button>
                <button style={{ padding: '8px', color: '#666', backgroundColor: 'transparent', border: 'none', borderRadius: '8px', cursor: 'pointer' }}>
                  <svg style={{ width: '20px', height: '20px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/>
                  </svg>
                </button>
              </div>
              <button
                onClick={handleSend}
                disabled={!inputValue.trim() || isLoading}
                style={{
                  padding: '8px',
                  borderRadius: '8px',
                  border: 'none',
                  backgroundColor: 'transparent',
                  color: inputValue.trim() && !isLoading ? '#d97757' : '#666',
                  cursor: inputValue.trim() && !isLoading ? 'pointer' : 'not-allowed',
                  transition: 'color 0.2s'
                }}
              >
                <svg style={{ width: '20px', height: '20px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <line x1="22" y1="2" x2="11" y2="13"/>
                  <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                </svg>
              </button>
            </div>
          </div>
          <p style={{ textAlign: 'center', fontSize: '11px', color: '#666', marginTop: '8px' }}>
            AI can make mistakes. Please verify important information.
          </p>
        </div>
      </div>

      <style>{`
        @keyframes bounce {
          0%, 100% { transform: translateY(0); }
          50% { transform: translateY(-4px); }
        }
        @keyframes pulse {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.5; }
        }
        @keyframes dotPulse {
          0%, 60%, 100% { opacity: 0; }
          30% { opacity: 1; }
        }
      `}</style>
    </div>
  );
}
