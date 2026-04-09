import { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { marked } from 'marked';
import { backendClient } from '@/services/backend-client';
import { ChatContainer } from '@/components/chat';
import { ConfirmDialog } from '@/components';
import type { ToolStatus, AgentStatus } from '@/hooks/use-chat-stream';

// Configure marked for proper markdown rendering
marked.setOptions({
  breaks: true,
  gfm: true,
});

interface Chat {
  id: string;
  title: string | null;
  summary: string | null;
  createdAt: string;
  updatedAt: string | null;
  messageCount?: number;
}

interface Message {
  id: string;
  role: string;
  content: any;
  createdAt: string;
  metadata?: any;
}

// Tool labels for display
const TOOL_LABELS: Record<string, string> = {
  search_code: 'Searching code',
  get_file_content: 'Reading file',
  find_related: 'Finding related',
  web_search: 'Searching web',
};

// Agent labels for display
const AGENT_LABELS: Record<string, string> = {
  luffy: 'Luffy (Assistant)',
  browser: 'Browser Agent',
  repo: 'Repo Agent',
};

// Generate unique ID
const generateId = () => `${Date.now()}-${Math.random().toString(36).substring(2, 9)}`;

// Backend URL for streaming endpoint
const BACKEND_URL = window.location.origin + '/api';

export default function ChatPage() {
  const navigate = useNavigate();
  const { chatId } = useParams<{ chatId: string }>();

  // Chat list state
  const [chats, setChats] = useState<Chat[]>([]);
  const [selectedChat, setSelectedChat] = useState<Chat | null>(null);
  const [isLoadingChats, setIsLoadingChats] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');

  // Messages state (for ChatContainer)
  const [messages, setMessages] = useState<Array<{
    id: string;
    role: 'user' | 'assistant';
    content: string;
    timestamp: Date;
    sources?: any[];
  }>>([]);

  // Per-chat loading and agent state
  const [chatStates, setChatStates] = useState<Record<string, {
    isLoading: boolean;
    currentTool: ToolStatus | null;
    toolHistory: ToolStatus[];
    currentAgent: AgentStatus | null;
    agentHistory: AgentStatus[];
  }>>({});

  // Ref to track latest chatStates for use in async callbacks
  const chatStatesRef = useRef(chatStates);
  useEffect(() => {
    chatStatesRef.current = chatStates;
  }, [chatStates]);

  // Ref to track which chat is being processed (for async completion handling)
  const activeChatIdRef = useRef<string | null>(null);

  // Delete dialog state
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [chatToDelete, setChatToDelete] = useState<string | null>(null);

  // Ref for empty state input
  const emptyStateInputRef = useRef<HTMLTextAreaElement>(null);

  // Helper to get current chat state (reads from ref to avoid stale closure)
  const getChatState = useCallback((id: string | null | undefined) => {
    if (!id) return {
      isLoading: false,
      currentTool: null as ToolStatus | null,
      toolHistory: [] as ToolStatus[],
      currentAgent: null as AgentStatus | null,
      agentHistory: [] as AgentStatus[],
    };
    const state = chatStatesRef.current[id];
    return {
      isLoading: state?.isLoading ?? false,
      currentTool: state?.currentTool ?? null,
      toolHistory: state?.toolHistory ?? [],
      currentAgent: state?.currentAgent ?? null,
      agentHistory: state?.agentHistory ?? [],
    };
  }, []);

  // Helper to update chat state
  const updateChatState = (id: string, updates: Partial<typeof chatStates[string]>) => {
    setChatStates(prev => ({
      ...prev,
      [id]: { ...getChatState(id), ...updates },
    }));
  };

  // Auto-focus empty state input when no chat selected
  useEffect(() => {
    if (!chatId && !selectedChat) {
      emptyStateInputRef.current?.focus();
    }
  }, [chatId, selectedChat]);

  // Load chats on mount
  useEffect(() => {
    loadChats();
  }, []);

  // Load selected chat when chatId changes
  useEffect(() => {
    if (chatId) {
      loadChat(chatId);
    } else {
      setSelectedChat(null);
      setMessages([]);
    }
  }, [chatId]);

  const loadChats = async () => {
    setIsLoadingChats(true);
    try {
      const response = await backendClient.get<{ chats: Chat[] }>('/chats');
      setChats(response.data?.chats || []);
    } catch (error) {
      console.error('Failed to load chats:', error);
    } finally {
      setIsLoadingChats(false);
    }
  };

  const loadChat = async (id: string) => {
    try {
      // Load chat details
      const chatResponse = await backendClient.get<Chat>(`/chats/${id}`);
      if (chatResponse.data) {
        setSelectedChat(chatResponse.data);
      }

      // Load messages
      const messagesResponse = await backendClient.get<{ messages: Message[] }>(`/chats/${id}/messages`);
      if (messagesResponse.data?.messages) {
        const formattedMessages = messagesResponse.data.messages.map((m) => ({
          id: m.id || generateId(),
          role: m.role as 'user' | 'assistant',
          content: typeof m.content === 'string' ? m.content : m.content?.text || '',
          timestamp: new Date(m.createdAt),
          sources: m.metadata?.sources,
        }));
        setMessages(formattedMessages);
      }
    } catch (error) {
      console.error('Failed to load chat:', error);
    }
  };

  const createNewChat = async () => {
    try {
      const response = await backendClient.post<Chat>('/chats', {
        title: 'New Chat',
      });
      if (response.data) {
        setChats((prev) => [response.data, ...prev]);
        navigate(`/chat/${response.data.id}`);
      }
    } catch (error) {
      console.error('Failed to create chat:', error);
    }
  };

  const handleSendMessage = useCallback(async (content: string) => {
    const targetChatId = chatId;
    if (!content.trim() || getChatState(targetChatId).isLoading) return;

    // Initialize/clear state for this specific chat
    if (targetChatId) {
      updateChatState(targetChatId, {
        isLoading: true,
        currentTool: null,
        toolHistory: [],
        currentAgent: null,
        agentHistory: [],
      });
    }

    // Note: activeChatIdRef will be set after we have the actual chat ID (for new chats)

    // Add user message immediately
    const userMessage = {
      id: generateId(),
      role: 'user' as const,
      content: content.trim(),
      timestamp: new Date(),
    };
    setMessages((prev) => [...prev, userMessage]);

    try {
      let currentChatId = chatId;

      // Set this chat as active for async completion tracking
      activeChatIdRef.current = currentChatId || 'pending';

      // Stream from backend (which handles persistence)
      console.log('[Chat] Starting stream request to:', `${BACKEND_URL}/chats/chat/stream`);
      const response = await fetch(`${BACKEND_URL}/chats/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          chatId: currentChatId,
          initialTitle: content.slice(0, 50) + (content.length > 50 ? '...' : ''),
          messages: messages.map(m => ({ role: m.role, content: m.content })).concat({ role: 'user', content }),
        }),
      });

      console.log('[Chat] Stream response status:', response.status, response.statusText);

      if (!response.ok) {
        const errorText = await response.text();
        console.error('[Chat] Stream error response:', errorText);
        throw new Error(`Request failed: ${response.status} ${response.statusText} - ${errorText}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error('No response body');

      const decoder = new TextDecoder();
      let buffer = '';
      let finalResponse = '';
      const toolCalls: any[] = [];
      const sources: any[] = [];
      let generatedTitle: string | null = null;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6).trim();
            if (!data) continue;

            try {
              const event = JSON.parse(data);

              // Handle chat creation event (for new chats)
              if (event.type === 'chat_created') {
                currentChatId = event.chat_id;
                activeChatIdRef.current = currentChatId;
                // Add to chat list if new
                if (!chatId) {
                  setChats((prev) => {
                    if (prev.find(c => c.id === currentChatId)) return prev;
                    return [{ id: currentChatId, title: content.slice(0, 50), createdAt: new Date().toISOString(), updatedAt: new Date().toISOString(), summary: null }, ...prev];
                  });
                  navigate(`/chat/${currentChatId}`, { replace: true });
                }
                // Initialize state for this chat
                updateChatState(currentChatId, {
                  isLoading: true,
                  currentTool: null,
                  toolHistory: [],
                  currentAgent: null,
                  agentHistory: [],
                });
                continue;
              }

              // Handle title generation
              if (event.type === 'title_generated') {
                generatedTitle = event.title;
                setChats((prev) =>
                  prev.map((c) =>
                    c.id === currentChatId ? { ...c, title: event.title } : c
                  )
                );
                continue;
              }

              // Handle done event
              if (event.type === 'done') {
                finalResponse = event.data?.response || '';
                if (event.data?.generated_title) {
                  generatedTitle = event.data.generated_title;
                }
                continue;
              }

              // Handle agent events - scoped to the chat being processed
              const processingChatId = activeChatIdRef.current;
              if (!processingChatId || processingChatId === 'pending') continue;

              if (event.type === 'agent_start') {
                const agentStatus: AgentStatus = {
                  agent: event.agent_name,
                  label: AGENT_LABELS[event.agent_name] || event.agent_name,
                  status: 'running',
                };
                const currentState = getChatState(processingChatId);
                updateChatState(processingChatId, {
                  currentAgent: agentStatus,
                  agentHistory: [...currentState.agentHistory, agentStatus],
                });
              } else if (event.type === 'agent_end') {
                const currentState = getChatState(processingChatId);
                const updatedHistory = currentState.agentHistory.map((a) =>
                  a.agent === event.agent_name ? { ...a, status: 'complete' as const } : a
                );
                updateChatState(processingChatId, {
                  agentHistory: updatedHistory,
                  currentAgent: null,
                });
              } else if (event.type === 'handoff') {
                console.log(`Handoff: ${event.from_agent} -> ${event.to_agent}`);
              } else if (event.type === 'tool_start') {
                updateChatState(processingChatId, {
                  currentTool: {
                    tool: event.tool,
                    label: TOOL_LABELS[event.tool] || event.label || event.tool,
                    status: 'running',
                  },
                });
              } else if (event.type === 'tool_end') {
                const currentState = getChatState(processingChatId);
                updateChatState(processingChatId, {
                  toolHistory: [...currentState.toolHistory, { tool: event.tool, label: TOOL_LABELS[event.tool] || event.tool, status: 'complete' }],
                  currentTool: null,
                });
              } else if (event.type === 'complete') {
                finalResponse = event.data?.response || '';
                if (event.data?.tool_calls) toolCalls.push(...event.data.tool_calls);
                if (event.data?.sources) sources.push(...event.data.sources);
              } else if (event.type === 'error') {
                throw new Error(event.message);
              }
            } catch (e) {
              // Skip invalid JSON
            }
          }
        }
      }

      // Backend has already saved the messages, just refresh from server
      // This ensures we get the persisted messages (even if we reloaded during streaming)
      if (activeChatIdRef.current && activeChatIdRef.current !== 'pending') {
        loadChat(activeChatIdRef.current);
        loadChats();
      }
    } catch (error) {
      console.error('Failed to send message:', error);
      // Show error in UI
      const failedChatId = activeChatIdRef.current;
      if (failedChatId && failedChatId === chatId) {
        setMessages((prev) => [
          ...prev,
          {
            id: generateId(),
            role: 'assistant',
            content: 'Sorry, I encountered an error. Please try again.',
            timestamp: new Date(),
          },
        ]);
      }
    } finally {
      const finishedChatId = activeChatIdRef.current;
      if (finishedChatId) {
        updateChatState(finishedChatId, {
          isLoading: false,
          currentTool: null,
          currentAgent: null,
        });
        // Refresh chat list to show updated state for background chats
        loadChats();
      }
      activeChatIdRef.current = null;
    }
  }, [chatId, messages, navigate, getChatState]);

  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
    });
  };

  const openDeleteDialog = (chatIdToDelete: string, e: React.MouseEvent) => {
    e.stopPropagation(); // Prevent chat selection
    setChatToDelete(chatIdToDelete);
    setDeleteDialogOpen(true);
  };

  const confirmDeleteChat = async () => {
    if (!chatToDelete) return;

    try {
      await backendClient.delete(`/chats/${chatToDelete}`);
      setChats((prev) => prev.filter((c) => c.id !== chatToDelete));
      if (chatId === chatToDelete) {
        navigate('/chat');
      }
    } catch (error) {
      console.error('Failed to delete chat:', error);
    } finally {
      setDeleteDialogOpen(false);
      setChatToDelete(null);
    }
  };

  const filteredChats = chats.filter((chat) =>
    (chat.title || 'Untitled').toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div style={{ display: 'flex', height: '100%', backgroundColor: '#1a1a1a' }}>
      {/* Chat List Sidebar */}
      <div
        style={{
          width: '280px',
          minWidth: '280px',
          backgroundColor: '#141414',
          borderRight: '1px solid #2a2a2a',
          display: 'flex',
          flexDirection: 'column',
        }}
      >
        {/* Header */}
        <div style={{ padding: '16px', borderBottom: '1px solid #2a2a2a' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              marginBottom: '12px',
            }}
          >
            <h2 style={{ fontSize: '16px', fontWeight: 600, color: '#e5e5e5' }}>Chats</h2>
            <button
              onClick={createNewChat}
              style={{
                padding: '6px 12px',
                backgroundColor: '#d97757',
                color: 'white',
                border: 'none',
                borderRadius: '6px',
                fontSize: '13px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
              }}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="12" y1="5" x2="12" y2="19"></line>
                <line x1="5" y1="12" x2="19" y2="12"></line>
              </svg>
              New
            </button>
          </div>

          {/* Search */}
          <div style={{ position: 'relative' }}>
            <svg
              style={{
                position: 'absolute',
                left: '10px',
                top: '50%',
                transform: 'translateY(-50%)',
                width: '14px',
                height: '14px',
                color: '#666',
              }}
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <circle cx="11" cy="11" r="8"></circle>
              <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
            </svg>
            <input
              type="text"
              placeholder="Search chats..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 10px 8px 32px',
                backgroundColor: '#1a1a1a',
                color: '#e5e5e5',
                fontSize: '13px',
                borderRadius: '6px',
                border: '1px solid #2a2a2a',
                outline: 'none',
              }}
            />
          </div>
        </div>

        {/* Chat List */}
        <div style={{ flex: 1, overflowY: 'auto', padding: '8px' }}>
          {isLoadingChats ? (
            <div style={{ textAlign: 'center', padding: '20px', color: '#666' }}>Loading...</div>
          ) : filteredChats.length === 0 ? (
            <div style={{ textAlign: 'center', padding: '20px', color: '#666' }}>
              {searchQuery ? 'No chats found' : 'No chats yet'}
            </div>
          ) : (
            filteredChats.map((chat) => (
              <div
                key={chat.id}
                onClick={() => navigate(`/chat/${chat.id}`)}
                className="chat-item"
                style={{
                  width: '100%',
                  padding: '10px 12px',
                  marginBottom: '4px',
                  backgroundColor: selectedChat?.id === chat.id ? '#2a2a2a' : 'transparent',
                  border: 'none',
                  borderRadius: '6px',
                  cursor: 'pointer',
                  textAlign: 'left',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '8px',
                }}
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flex: 1, minWidth: 0 }}>
                  <span
                    style={{
                      fontSize: '13px',
                      fontWeight: 500,
                      color: selectedChat?.id === chat.id ? '#e5e5e5' : '#999',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {chat.title || 'Untitled Chat'}
                  </span>
                  <span style={{ fontSize: '11px', color: '#666' }}>{formatDate(chat.createdAt)}</span>
                </div>
                <button
                  onClick={(e) => openDeleteDialog(chat.id, e)}
                  className="delete-btn"
                  title="Delete chat"
                  style={{
                    padding: '4px',
                    backgroundColor: 'transparent',
                    border: 'none',
                    borderRadius: '4px',
                    cursor: 'pointer',
                    color: '#666',
                    opacity: 0,
                    transition: 'all 0.2s',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <polyline points="3 6 5 6 21 6"></polyline>
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                  </svg>
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Chat Interface using ChatContainer */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        {selectedChat || messages.length > 0 ? (
          <ChatContainer
            messages={messages}
            isLoading={getChatState(chatId).isLoading}
            onSend={handleSendMessage}
            currentTool={getChatState(chatId).currentTool}
            toolHistory={getChatState(chatId).toolHistory}
            currentAgent={getChatState(chatId).currentAgent}
            agentHistory={getChatState(chatId).agentHistory}
            chatId={chatId}
          />
        ) : (
          // Empty State - New Chat
          <div
            style={{
              flex: 1,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '0 32px',
            }}
          >
            <h1 style={{ fontSize: '28px', fontWeight: 500, color: '#e5e5e5', marginBottom: '32px' }}>
              Start a new chat
            </h1>

            <div style={{ width: '100%', maxWidth: '600px' }}>
              <div
                style={{
                  backgroundColor: '#2a2a2a',
                  borderRadius: '12px',
                  border: '1px solid #333',
                }}
              >
                <textarea
                  ref={emptyStateInputRef}
                  placeholder="How can I help you today?"
                  rows={1}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      const target = e.target as HTMLTextAreaElement;
                      if (target.value.trim()) {
                        handleSendMessage(target.value.trim());
                        target.value = '';
                      }
                    }
                  }}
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
                    maxHeight: '200px',
                  }}
                />
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Delete Confirmation Dialog */}
      <ConfirmDialog
        isOpen={deleteDialogOpen}
        onClose={() => {
          setDeleteDialogOpen(false);
          setChatToDelete(null);
        }}
        onConfirm={confirmDeleteChat}
        title="Delete Chat"
        description="Are you sure you want to delete this chat? This action cannot be undone."
        confirmText="Delete"
        cancelText="Cancel"
        confirmVariant="danger"
      />

      {/* Styles for delete button hover */}
      <style>{`
        .chat-item:hover .delete-btn {
          opacity: 1 !important;
        }
        .delete-btn:hover {
          color: #ff6b6b !important;
          background-color: rgba(255, 107, 107, 0.1) !important;
        }
      `}</style>
    </div>
  );
}
