import { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { marked } from 'marked';
import { backendClient } from '@/services/backend-client';

marked.setOptions({ breaks: true, gfm: true, async: false });

interface Chat {
  id: string;
  title: string;
  repoPath: string | null;
  createdAt: string;
  updatedAt: string;
  _count?: { messages: number };
}

interface StoredMessage {
  id: string;
  sessionId: string;
  role: string;
  content: string;
  tokensUsed: number;
  durationMs: number;
  createdAt: string;
}

interface UIMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
}

interface ToolCall {
  tool: string;
  status: 'running' | 'complete' | 'error';
  output?: string;
}

const BACKEND_URL = window.location.origin + '/api';
const generateId = () => `${Date.now()}-${Math.random().toString(36).substring(2, 9)}`;

function renderMarkdown(text: string): string {
  try { return marked.parse(text) as string; } catch { return text; }
}

export default function ChatPage() {
  const navigate = useNavigate();
  const { chatId } = useParams<{ chatId: string }>();

  const [chats, setChats] = useState<Chat[]>([]);
  const [isLoadingChats, setIsLoadingChats] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [toolCalls, setToolCalls] = useState<ToolCall[]>([]);
  const [streamingText, setStreamingText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [repoPath, setRepoPath] = useState('');
  const [showRepoInput, setShowRepoInput] = useState(false);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [chatToDelete, setChatToDelete] = useState<string | null>(null);
  const emptyInputRef = useRef<HTMLTextAreaElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    loadChats();
  }, []);

  useEffect(() => {
    if (chatId) {
      loadChat(chatId);
    } else {
      setMessages([]);
      setStreamingText('');
      setToolCalls([]);
      setError(null);
    }
  }, [chatId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingText, toolCalls, isLoading]);

  useEffect(() => {
    if (!chatId) emptyInputRef.current?.focus();
  }, [chatId]);

  const loadChats = async () => {
    setIsLoadingChats(true);
    try {
      const res = await backendClient.get<Chat[]>('/chats');
      setChats(res.data || []);
    } catch (e) {
      console.error('Failed to load chats', e);
    } finally {
      setIsLoadingChats(false);
    }
  };

  const loadChat = async (id: string) => {
    try {
      const res = await backendClient.get<Chat & { messages: StoredMessage[] }>(`/chats/${id}`);
      const chat = res.data;
      if (!chat) return;
      setMessages(chat.messages.map((m) => ({
        id: m.id,
        role: m.role === 'user' ? 'user' : 'assistant',
        content: m.content,
        timestamp: new Date(m.createdAt),
      })));
      setRepoPath(chat.repoPath || '');
      setStreamingText('');
      setToolCalls([]);
      setError(null);
    } catch (e) {
      console.error('Failed to load chat', e);
    }
  };

  const handleSend = useCallback(async (content: string) => {
    if (!content.trim() || isLoading) return;

    const userMsg: UIMessage = {
      id: generateId(),
      role: 'user',
      content: content.trim(),
      timestamp: new Date(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setIsLoading(true);
    setStreamingText('');
    setToolCalls([]);
    setError(null);

    try {
      const response = await fetch(`${BACKEND_URL}/chats/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          chatId: chatId || null,
          content: content.trim(),
          repoPath: repoPath || null,
          initialTitle: content.trim().slice(0, 60),
        }),
      });

      if (!response.ok) {
        const text = await response.text();
        throw new Error(`Request failed: ${response.status} ${response.statusText} - ${text}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error('No response body');

      const decoder = new TextDecoder();
      let buffer = '';
      let acc = '';
      let newChatId: string | null = null;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          const data = line.slice(6).trim();
          if (!data) continue;
          try {
            const evt = JSON.parse(data);
            if (evt.type === 'chat_created') {
              newChatId = evt.chat_id;
              if (!chatId) {
                navigate(`/chat/${newChatId}`, { replace: true });
                loadChats();
              }
            } else if (evt.type === 'agent_start') {
              // nothing visual needed beyond loading dots
            } else if (evt.type === 'message_update' || evt.type === 'message_start') {
              const msg = evt.message;
              if (msg && Array.isArray(msg.content)) {
                let text = '';
                for (const c of msg.content) {
                  if (c.type === 'text' && typeof c.text === 'string') text += c.text;
                }
                if (text) {
                  acc = text;
                  setStreamingText(text);
                }
              }
            } else if (evt.type === 'tool_start') {
              setToolCalls((prev) => [...prev, { tool: evt.tool, status: 'running' }]);
            } else if (evt.type === 'tool_end') {
              setToolCalls((prev) => prev.map((t, i) => {
                const last = prev.length - 1;
                if (i === last && t.status === 'running') {
                  return { ...t, status: evt.isError ? 'error' : 'complete', output: evt.output };
                }
                return t;
              }));
            } else if (evt.type === 'complete') {
              if (evt.response) {
                acc = evt.response;
                setStreamingText(evt.response);
              }
            } else if (evt.type === 'error') {
              throw new Error(evt.message || 'Stream error');
            }
          } catch (e) {
            // JSON parse skip
          }
        }
      }

      if (acc.trim()) {
        const assistantMsg: UIMessage = {
          id: generateId(),
          role: 'assistant',
          content: acc,
          timestamp: new Date(),
        };
        setMessages((prev) => [...prev, assistantMsg]);
      }
      setStreamingText('');
      setToolCalls([]);
      loadChats();
      if (newChatId) loadChat(newChatId);
    } catch (e: any) {
      console.error('Send failed', e);
      setError(e.message || 'Failed to send message');
    } finally {
      setIsLoading(false);
    }
  }, [chatId, isLoading, repoPath, navigate]);

  const createNewChat = async () => {
    try {
      const res = await backendClient.post<Chat>('/chats', {
        title: 'New chat',
        repoPath: repoPath || null,
      });
      const chat = res.data;
      if (chat) {
        setChats((prev) => [chat, ...prev]);
        navigate(`/chat/${chat.id}`);
      }
    } catch (e) {
      console.error('Failed to create chat', e);
    }
  };

  const confirmDelete = async () => {
    if (!chatToDelete) return;
    try {
      await backendClient.delete(`/chats/${chatToDelete}`);
      setChats((prev) => prev.filter((c) => c.id !== chatToDelete));
      if (chatId === chatToDelete) navigate('/chat');
    } catch (e) {
      console.error('Failed to delete chat', e);
    } finally {
      setDeleteDialogOpen(false);
      setChatToDelete(null);
    }
  };

  const filteredChats = chats.filter((c) => c.title.toLowerCase().includes(searchQuery.toLowerCase()));

  return (
    <div
      className="chat-page-root"
      style={{
        display: 'flex',
        height: 'calc(100vh - 60px)',
        margin: '-28px -32px -60px',
        backgroundColor: 'var(--surface)',
      }}
    >
      {/* Chat list */}
      <div style={{ width: '280px', minWidth: '280px', backgroundColor: 'var(--bg)', borderRight: '1px solid var(--border)', display: 'flex', flexDirection: 'column' }}>
        <div style={{ padding: '16px', borderBottom: '1px solid var(--border)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
            <h2 style={{ fontSize: '16px', fontWeight: 600, color: 'var(--text)' }}>Chats</h2>
            <button onClick={createNewChat} style={{ padding: '6px 12px', backgroundColor: 'var(--loop)', color: '#052723', border: 'none', borderRadius: '6px', fontSize: '13px', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 600 }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
              New
            </button>
          </div>
          <div style={{ position: 'relative' }}>
            <svg style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', width: '14px', height: '14px', color: 'var(--text-faint)' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="8" /><line x1="21" y1="21" x2="16.65" y2="16.65" /></svg>
            <input type="text" placeholder="Search chats..." value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} style={{ width: '100%', padding: '8px 10px 8px 32px', backgroundColor: 'var(--surface)', color: 'var(--text)', fontSize: '13px', borderRadius: '6px', border: '1px solid var(--border)', outline: 'none' }} />
          </div>
        </div>
        <div style={{ flex: 1, overflowY: 'auto', padding: '8px' }}>
          {isLoadingChats ? (
            <div style={{ textAlign: 'center', padding: '20px', color: 'var(--text-faint)' }}>Loading...</div>
          ) : filteredChats.length === 0 ? (
            <div style={{ textAlign: 'center', padding: '20px', color: 'var(--text-faint)' }}>{searchQuery ? 'No chats found' : 'No chats yet'}</div>
          ) : (
            filteredChats.map((chat) => (
              <div key={chat.id} onClick={() => navigate(`/chat/${chat.id}`)} className="chat-item" style={{ width: '100%', padding: '10px 12px', marginBottom: '4px', backgroundColor: chatId === chat.id ? 'var(--surface-hover)' : 'transparent', border: 'none', borderRadius: '6px', cursor: 'pointer', textAlign: 'left', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flex: 1, minWidth: 0 }}>
                  <span style={{ fontSize: '13px', fontWeight: 500, color: chatId === chat.id ? 'var(--text)' : 'var(--text-dim)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{chat.title}</span>
                  <span style={{ fontSize: '11px', color: 'var(--text-faint)' }}>{new Date(chat.createdAt).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}</span>
                </div>
                <button onClick={(e) => { e.stopPropagation(); setChatToDelete(chat.id); setDeleteDialogOpen(true); }} className="delete-btn" title="Delete chat" style={{ padding: '4px', backgroundColor: 'transparent', border: 'none', borderRadius: '4px', cursor: 'pointer', color: 'var(--text-faint)', opacity: 0, transition: 'all 0.2s', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /></svg>
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Chat area */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        {/* Optional repo path bar */}
        <div style={{ padding: '8px 24px', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', gap: '12px', fontSize: '12px', color: 'var(--text-dim)' }}>
          <span style={{ fontFamily: 'var(--font-mono)' }}>cwd:</span>
          {showRepoInput ? (
            <input
              value={repoPath}
              onChange={(e) => setRepoPath(e.target.value)}
              placeholder="/path/to/repo (optional, agent will work here)"
              autoFocus
              onBlur={() => setShowRepoInput(false)}
              style={{ flex: 1, padding: '4px 8px', backgroundColor: 'var(--surface)', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: '4px', fontSize: '12px', fontFamily: 'var(--font-mono)', outline: 'none' }}
            />
          ) : (
            <button onClick={() => setShowRepoInput(true)} style={{ flex: 1, textAlign: 'left', padding: '4px 8px', backgroundColor: 'transparent', color: repoPath ? 'var(--text)' : 'var(--text-faint)', border: '1px dashed var(--border)', borderRadius: '4px', fontSize: '12px', fontFamily: 'var(--font-mono)', cursor: 'pointer' }}>
              {repoPath || 'click to set repo path (optional)'}
            </button>
          )}
        </div>

        {error && (
          <div style={{ margin: '12px 24px', padding: '10px 14px', backgroundColor: 'var(--fail-soft)', color: 'var(--fail)', borderRadius: '6px', fontSize: '13px' }}>{error}</div>
        )}

        {/* Messages */}
        <div style={{ flex: 1, overflowY: 'auto' }}>
          <div style={{ maxWidth: '56rem', margin: '0 auto', padding: '24px 16px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
              {messages.map((m) => (
                <MessageBubble key={m.id} message={m} />
              ))}

              {/* Tool calls */}
              {toolCalls.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', paddingLeft: '40px' }}>
                  {toolCalls.map((t, i) => (
                    <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', color: 'var(--text-dim)', fontFamily: 'var(--font-mono)' }}>
                      <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: t.status === 'running' ? 'var(--loop)' : t.status === 'error' ? 'var(--fail)' : 'var(--pass)' }} />
                      <span>{t.tool}</span>
                      <span style={{ color: 'var(--text-faint)' }}>· {t.status}</span>
                    </div>
                  ))}
                </div>
              )}

              {/* Streaming assistant text */}
              {isLoading && streamingText && (
                <div style={{ display: 'flex', flexDirection: 'row', gap: '12px' }}>
                  <Avatar />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: '14px', fontWeight: 500, color: 'var(--text)', marginBottom: '4px' }}>Super Agent</div>
                    <div className="markdown-content" style={{ fontSize: '15px', lineHeight: '1.7', color: 'var(--text)', wordBreak: 'break-word' }} dangerouslySetInnerHTML={{ __html: renderMarkdown(streamingText) }} />
                  </div>
                </div>
              )}

              {/* Loading dots */}
              {isLoading && !streamingText && toolCalls.length === 0 && (
                <div style={{ display: 'flex', gap: '12px' }}>
                  <Avatar />
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--text-faint)', padding: '8px 0' }}>
                    <div style={{ display: 'flex', gap: '4px' }}>
                      <span style={{ width: '6px', height: '6px', backgroundColor: 'var(--text-faint)', borderRadius: '50%', animation: 'bounce 1s infinite' }} />
                      <span style={{ width: '6px', height: '6px', backgroundColor: 'var(--text-faint)', borderRadius: '50%', animation: 'bounce 1s infinite 0.15s' }} />
                      <span style={{ width: '6px', height: '6px', backgroundColor: 'var(--text-faint)', borderRadius: '50%', animation: 'bounce 1s infinite 0.3s' }} />
                    </div>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          </div>
        </div>

        {/* Input */}
        <div style={{ backgroundColor: 'var(--surface)' }}>
          <div style={{ maxWidth: '48rem', margin: '0 auto', padding: '0 16px 24px' }}>
            <ChatInput onSend={handleSend} disabled={isLoading} />
            <p style={{ textAlign: 'center', fontSize: '11px', color: 'var(--text-faint)', marginTop: '8px' }}>AI can make mistakes. Please verify important information.</p>
          </div>
        </div>
      </div>

      {/* Delete dialog */}
      {deleteDialogOpen && (
        <div style={{ position: 'fixed', inset: 0, backgroundColor: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }} onClick={() => { setDeleteDialogOpen(false); setChatToDelete(null); }}>
          <div onClick={(e) => e.stopPropagation()} style={{ backgroundColor: 'var(--surface-2)', borderRadius: '12px', padding: '24px', maxWidth: '400px', width: '90%', border: '1px solid var(--border)' }}>
            <h3 style={{ fontSize: '18px', fontWeight: 600, color: 'var(--text)', marginBottom: '12px' }}>Delete Chat</h3>
            <p style={{ fontSize: '14px', color: 'var(--text-dim)', marginBottom: '20px' }}>Are you sure you want to delete this chat? This action cannot be undone.</p>
            <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end' }}>
              <button onClick={() => { setDeleteDialogOpen(false); setChatToDelete(null); }} style={{ padding: '8px 16px', backgroundColor: 'transparent', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: '6px', cursor: 'pointer', fontSize: '14px' }}>Cancel</button>
              <button onClick={confirmDelete} style={{ padding: '8px 16px', backgroundColor: 'var(--fail)', color: 'white', border: 'none', borderRadius: '6px', cursor: 'pointer', fontSize: '14px' }}>Delete</button>
            </div>
          </div>
        </div>
      )}

      <style>{`
        .chat-item:hover .delete-btn { opacity: 1 !important; }
        .delete-btn:hover { color: var(--fail) !important; background-color: var(--fail-soft) !important; }
        @keyframes bounce { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-4px); } }
      `}</style>
    </div>
  );
}

function Avatar() {
  return (
    <div style={{ flexShrink: 0, paddingTop: '4px' }}>
      <div style={{ width: '28px', height: '28px', borderRadius: '50%', backgroundColor: 'var(--loop)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <svg viewBox="0 0 24 24" style={{ width: '16px', height: '16px', color: '#052723' }} fill="currentColor"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z" /></svg>
      </div>
    </div>
  );
}

function MessageBubble({ message }: { message: UIMessage }) {
  const isUser = message.role === 'user';
  return (
    <div style={{ display: 'flex', flexDirection: isUser ? 'row-reverse' : 'row', gap: '12px' }}>
      {!isUser && <Avatar />}
      <div style={{ flex: 1, minWidth: 0, maxWidth: 'calc(100% - 40px)', display: 'flex', flexDirection: 'column', alignItems: isUser ? 'flex-end' : 'flex-start' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px', flexDirection: isUser ? 'row-reverse' : 'row' }}>
          <span style={{ fontSize: '14px', fontWeight: 500, color: 'var(--text)' }}>{isUser ? 'You' : 'Super Agent'}</span>
          <span style={{ fontSize: '12px', color: 'var(--text-faint)' }}>{message.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
        </div>
        {isUser ? (
          <div style={{ fontSize: '15px', lineHeight: '1.6', color: 'var(--text)', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{message.content}</div>
        ) : (
          <div className="markdown-content" style={{ fontSize: '15px', lineHeight: '1.7', color: 'var(--text)', wordBreak: 'break-word', overflow: 'hidden', maxWidth: '100%' }} dangerouslySetInnerHTML={{ __html: renderMarkdown(message.content) }} />
        )}
      </div>
    </div>
  );
}

function ChatInput({ onSend, disabled }: { onSend: (content: string) => void; disabled: boolean }) {
  const [value, setValue] = useState('');
  const [focused, setFocused] = useState(false);
  const ref = useRef<HTMLTextAreaElement>(null);

  const send = () => {
    if (value.trim() && !disabled) {
      onSend(value.trim());
      setValue('');
    }
  };

  return (
    <div style={{ position: 'relative', backgroundColor: 'var(--surface-2)', borderRadius: '16px', border: `1px solid ${focused ? 'var(--text-faint)' : 'var(--border)'}`, transition: 'all 0.2s' }}>
      <textarea
        ref={ref}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } }}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        placeholder="Reply to AI..."
        rows={1}
        style={{ width: '100%', padding: '10px 16px', backgroundColor: 'transparent', color: 'var(--text)', fontSize: '15px', border: 'none', outline: 'none', resize: 'none', minHeight: '40px', maxHeight: '120px' }}
      />
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', padding: '4px 8px 8px' }}>
        <button onClick={send} disabled={!value.trim() || disabled} style={{ padding: '8px', borderRadius: '8px', border: 'none', backgroundColor: 'transparent', color: value.trim() && !disabled ? 'var(--loop)' : 'var(--text-faint)', cursor: value.trim() && !disabled ? 'pointer' : 'not-allowed', transition: 'color 0.2s' }}>
          <svg style={{ width: '20px', height: '20px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="22" y1="2" x2="11" y2="13" /><polygon points="22 2 15 22 11 13 2 9 22 2" /></svg>
        </button>
      </div>
    </div>
  );
}
