import { ChatContainer } from '@/components';
import { useChatStream } from '@/hooks/use-chat-stream';
import { useState } from 'react';

const SUGGESTIONS = [
  { icon: '✍️', label: 'Write' },
  { icon: '📚', label: 'Learn' },
  { icon: '💻', label: 'Code' },
  { icon: '🎯', label: 'Life stuff' },
];

export default function ChatPage() {
  const { messages, isLoading, currentTool, toolHistory, sendMessage } = useChatStream();
  const [inputValue, setInputValue] = useState('');
  const [isFocused, setIsFocused] = useState(false);

  const handleSend = () => {
    if (inputValue.trim() && !isLoading) {
      sendMessage(inputValue.trim());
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
      {messages.length === 0 ? (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '0 32px' }}>
          {/* Heading */}
          <h1 style={{ fontSize: '32px', fontWeight: 500, color: '#e5e5e5', marginBottom: '40px' }}>
            Back at it! Piyush
          </h1>

          {/* Main Input Box Container */}
          <div style={{ width: '100%', maxWidth: '700px' }}>
            {/* Input Box */}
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
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={handleKeyDown}
                onFocus={() => setIsFocused(true)}
                onBlur={() => setIsFocused(false)}
                placeholder="How can I help you today?"
                rows={1}
                style={{
                  width: '100%',
                  padding: '16px 20px',
                  backgroundColor: 'transparent',
                  color: '#e5e5e5',
                  fontSize: '15px',
                  border: 'none',
                  outline: 'none',
                  resize: 'none',
                  minHeight: '56px',
                  maxHeight: '200px'
                }}
              />
              {/* Toolbar */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 12px 12px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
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

            {/* Suggestion Buttons */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '10px', marginTop: '24px', flexWrap: 'wrap' }}>
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion.label}
                  onClick={() => setInputValue(`Help me ${suggestion.label.toLowerCase()} `)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '8px',
                    padding: '8px 16px',
                    backgroundColor: '#2a2a2a',
                    color: '#999',
                    fontSize: '14px',
                    borderRadius: '9999px',
                    border: '1px solid #333',
                    cursor: 'pointer'
                  }}
                >
                  <span>{suggestion.icon}</span>
                  <span>{suggestion.label}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        // Chat Interface
        <ChatContainer
          messages={messages}
          isLoading={isLoading}
          onSend={sendMessage}
          currentTool={currentTool}
          toolHistory={toolHistory}
        />
      )}
    </div>
  );
}
