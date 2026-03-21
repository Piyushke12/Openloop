import { useState, useEffect, useRef } from 'react';
import { backendClient } from '@/services/backend-client';
import { marked } from 'marked';
import ToolStatusIndicator from '@/components/chat/ToolStatusIndicator';
import type { ToolStatus } from '@/hooks/use-chat-stream';

// Configure marked for proper markdown rendering
marked.setOptions({
  breaks: true,
  gfm: true,
});

// Tool labels for display
const TOOL_LABELS: Record<string, string> = {
  search_code: 'Searching code',
  get_file_content: 'Reading file',
  find_related: 'Finding related',
  web_search: 'Searching web',
};

interface Repository {
  id: string;
  name: string;
  url: string;
  branch: string;
  status: string;
  fileCount: number;
  chunksCount: number;
  errorMessage?: string;
  createdAt: string;
  updatedAt: string;
}

interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

export default function RepositoryPage() {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [selectedRepo, setSelectedRepo] = useState<Repository | null>(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [repoUrl, setRepoUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [isAdding, setIsAdding] = useState(false);
  const [isLoadingRepos, setIsLoadingRepos] = useState(true);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [currentTool, setCurrentTool] = useState<ToolStatus | null>(null);
  const [toolHistory, setToolHistory] = useState<ToolStatus[]>([]);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  // Load repositories on mount
  useEffect(() => {
    loadRepositories();
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const loadRepositories = async () => {
    setIsLoadingRepos(true);
    try {
      const response = await backendClient.get<Repository[]>('/repositories');
      setRepositories(response.data || []);
    } catch (error) {
      console.error('Failed to load repositories:', error);
    } finally {
      setIsLoadingRepos(false);
    }
  };

  const refreshRepository = async (repoId: string) => {
    try {
      const response = await backendClient.get<Repository>(`/repositories/${repoId}`);
      if (response.data) {
        setRepositories(prev =>
          prev.map(r => r.id === repoId ? response.data : r)
        );
        if (selectedRepo?.id === repoId) {
          setSelectedRepo(response.data);
        }
      }
    } catch (error) {
      console.error('Failed to refresh repository:', error);
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'queued':
        return '#9ca3af';
      case 'processing':
        return '#f59e0b';
      case 'ready':
        return '#22c55e';
      case 'failed':
        return '#ef4444';
      default:
        return '#9ca3af';
    }
  };

  const getStatusLabel = (status: string) => {
    switch (status) {
      case 'queued':
        return 'Queued';
      case 'processing':
        return 'Processing...';
      case 'ready':
        return 'Ready';
      case 'failed':
        return 'Failed';
      default:
        return status;
    }
  };

  const handleAddRepository = async () => {
    if (!repoUrl.trim()) return;

    setIsAdding(true);
    try {
      const response = await backendClient.post<Repository>('/repositories', {
        url: repoUrl,
        branch: branch,
      });
      // Add the new repository to the list
      setRepositories(prev => [response.data, ...prev]);
      setRepoUrl('');
      setBranch('main');
      setShowAddForm(false);

      // Start polling for status updates if not ready
      const newRepo = response.data;
      if (newRepo.status === 'queued' || newRepo.status === 'processing') {
        pollForStatus(newRepo.id);
      }
    } catch (error) {
      console.error('Failed to add repository:', error);
      alert('Failed to add repository. Please check the URL and try again.');
    } finally {
      setIsAdding(false);
    }
  };

  const pollForStatus = async (repoId: string) => {
    let attempts = 0;
    const maxAttempts = 120; // 10 minutes at 5 second intervals

    const poll = async () => {
      try {
        const response = await backendClient.get<Repository>(`/repositories/${repoId}`);
        const repo = response.data;

        setRepositories(prev =>
          prev.map(r => r.id === repoId ? repo : r)
        );

        if (selectedRepo?.id === repoId) {
          setSelectedRepo(repo);
        }

        // Continue polling if still processing
        if (repo.status === 'queued' || repo.status === 'processing') {
          attempts++;
          if (attempts < maxAttempts) {
            setTimeout(poll, 5000);
          }
        }
      } catch (error) {
        console.error('Failed to poll status:', error);
      }
    };

    poll();
  };

  const handleDeleteRepository = async (repoId: string) => {
    if (!confirm('Are you sure you want to delete this repository?')) return;

    try {
      await backendClient.delete(`/repositories/${repoId}`);
      setRepositories(prev => prev.filter(r => r.id !== repoId));
      if (selectedRepo?.id === repoId) {
        setSelectedRepo(null);
        setMessages([]);
      }
    } catch (error) {
      console.error('Failed to delete repository:', error);
      alert('Failed to delete repository.');
    }
  };

  const handleSendMessage = async () => {
    if (!inputValue.trim() || !selectedRepo || isLoading) return;

    const userMessage = inputValue.trim();
    setInputValue('');
    setMessages(prev => [...prev, { role: 'user', content: userMessage }]);
    setIsLoading(true);
    setCurrentTool(null);
    setToolHistory([]);

    try {
      // Build messages including current
      const allMessages = [...messages, { role: 'user' as const, content: userMessage }];

      // Use unified streaming endpoint
      const response = await fetch('/api/aiservice/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: allMessages.map(m => ({
            role: m.role,
            content: m.content,
          })),
          repository_id: selectedRepo.id,
          repo_name: selectedRepo.name,
          repo_url: selectedRepo.url,
          repo_description: selectedRepo.description,
        }),
      });

      if (!response.ok) {
        throw new Error(`Request failed: ${response.statusText}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error('No response body');

      const decoder = new TextDecoder();
      let buffer = '';
      let history: ToolStatus[] = [];
      let finalData: { message: string; sources: any[] } | null = null;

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

              if (event.type === 'tool_start') {
                const toolStatus: ToolStatus = {
                  tool: event.tool,
                  label: TOOL_LABELS[event.tool] || event.label || event.tool,
                  status: 'running',
                };
                history.push(toolStatus);
                setCurrentTool(toolStatus);
                setToolHistory([...history]);
              } else if (event.type === 'tool_end') {
                const updatedHistory = history.map((t) =>
                  t.tool === event.tool ? { ...t, status: 'complete' as const } : t
                );
                history = updatedHistory;
                setCurrentTool(null);
                setToolHistory([...updatedHistory]);
              } else if (event.type === 'complete') {
                finalData = event.data;
              } else if (event.type === 'error') {
                throw new Error(event.message);
              }
            } catch (e) {
              // Skip invalid JSON
            }
          }
        }
      }

      if (finalData) {
        setMessages(prev => [...prev, { role: 'assistant', content: finalData!.response || finalData!.message || '' }]);
      }
    } catch (error) {
      console.error('Chat error:', error);
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: 'Sorry, I encountered an error. Please try again.'
      }]);
    } finally {
      setIsLoading(false);
      setCurrentTool(null);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  return (
    <div style={{ height: '100%', display: 'flex', backgroundColor: '#1a1a1a' }}>
      {/* Sidebar - Repository List */}
      <div style={{
        width: '280px',
        borderRight: '1px solid #333',
        display: 'flex',
        flexDirection: 'column',
        backgroundColor: '#1f1f1f'
      }}>
        <div style={{
          padding: '16px',
          borderBottom: '1px solid #333',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center'
        }}>
          <h2 style={{ color: '#e5e5e5', fontSize: '16px', fontWeight: 500 }}>Repositories</h2>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              onClick={loadRepositories}
              disabled={isLoadingRepos}
              style={{
                padding: '6px 12px',
                backgroundColor: 'transparent',
                color: '#999',
                border: '1px solid #333',
                borderRadius: '6px',
                cursor: isLoadingRepos ? 'not-allowed' : 'pointer',
                fontSize: '13px'
              }}
            >
              {isLoadingRepos ? '...' : '↻'}
            </button>
            <button
              onClick={() => setShowAddForm(true)}
              style={{
                padding: '6px 12px',
                backgroundColor: '#d97757',
                color: 'white',
                border: 'none',
                borderRadius: '6px',
                cursor: 'pointer',
                fontSize: '13px'
              }}
            >
              + Add
            </button>
          </div>
        </div>

        <div style={{ flex: 1, overflow: 'auto', padding: '8px' }}>
          {isLoadingRepos ? (
            <div style={{ padding: '16px', color: '#666', textAlign: 'center' }}>
              Loading repositories...
            </div>
          ) : repositories.length === 0 ? (
            <div style={{ padding: '16px', color: '#666', textAlign: 'center' }}>
              No repositories added yet.
            </div>
          ) : (
            repositories.map(repo => (
              <div
                key={repo.id}
                onClick={() => {
                  setSelectedRepo(repo);
                  setMessages([]);
                  // Refresh if processing
                  if (repo.status === 'queued' || repo.status === 'processing') {
                    refreshRepository(repo.id);
                  }
                }}
                style={{
                  padding: '12px',
                  borderRadius: '8px',
                  cursor: 'pointer',
                  backgroundColor: selectedRepo?.id === repo.id ? '#2a2a2a' : 'transparent',
                  marginBottom: '4px',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'flex-start'
                }}
              >
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ color: '#e5e5e5', fontSize: '14px', fontWeight: 500, marginBottom: '4px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {repo.name}
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span style={{
                      color: getStatusColor(repo.status),
                      fontSize: '12px',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '4px'
                    }}>
                      {repo.status === 'processing' && (
                        <span style={{ animation: 'spin 1s linear infinite' }}>⏳</span>
                      )}
                      {getStatusLabel(repo.status)}
                    </span>
                  </div>
                  {repo.status === 'failed' && repo.errorMessage && (
                    <div style={{ color: '#ef4444', fontSize: '11px', marginTop: '4px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {repo.errorMessage}
                    </div>
                  )}
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleDeleteRepository(repo.id);
                  }}
                  style={{
                    padding: '4px 8px',
                    color: '#666',
                    backgroundColor: 'transparent',
                    border: 'none',
                    borderRadius: '4px',
                    cursor: 'pointer',
                    fontSize: '12px'
                  }}
                >
                  ×
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Main Content */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
        {/* Add Repository Form */}
        {showAddForm && (
          <div style={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: 'rgba(0,0,0,0.8)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000
          }}>
            <div style={{
              backgroundColor: '#2a2a2a',
              padding: '24px',
              borderRadius: '12px',
              width: '400px'
            }}>
              <h3 style={{ color: '#e5e5e5', marginBottom: '20px' }}>Add Repository</h3>

              <div style={{ marginBottom: '16px' }}>
                <label style={{ color: '#999', fontSize: '13px', display: 'block', marginBottom: '6px' }}>
                  Repository URL
                </label>
                <input
                  type="text"
                  value={repoUrl}
                  onChange={(e) => setRepoUrl(e.target.value)}
                  placeholder="https://github.com/owner/repo"
                  style={{
                    width: '100%',
                    padding: '10px 14px',
                    backgroundColor: '#1a1a1a',
                    border: '1px solid #333',
                    borderRadius: '8px',
                    color: '#e5e5e5',
                    fontSize: '14px'
                  }}
                />
              </div>

              <div style={{ marginBottom: '24px' }}>
                <label style={{ color: '#999', fontSize: '13px', display: 'block', marginBottom: '6px' }}>
                  Branch
                </label>
                <input
                  type="text"
                  value={branch}
                  onChange={(e) => setBranch(e.target.value)}
                  placeholder="main"
                  style={{
                    width: '100%',
                    padding: '10px 14px',
                    backgroundColor: '#1a1a1a',
                    border: '1px solid #333',
                    borderRadius: '8px',
                    color: '#e5e5e5',
                    fontSize: '14px'
                  }}
                />
              </div>

              <div style={{ display: 'flex', gap: '12px', justifyContent: 'flex-end' }}>
                <button
                  onClick={() => setShowAddForm(false)}
                  style={{
                    padding: '10px 20px',
                    backgroundColor: 'transparent',
                    color: '#999',
                    border: '1px solid #333',
                    borderRadius: '8px',
                    cursor: 'pointer'
                  }}
                >
                  Cancel
                </button>
                <button
                  onClick={handleAddRepository}
                  disabled={isAdding || !repoUrl.trim()}
                  style={{
                    padding: '10px 20px',
                    backgroundColor: isAdding ? '#666' : '#d97757',
                    color: 'white',
                    border: 'none',
                    borderRadius: '8px',
                    cursor: isAdding ? 'not-allowed' : 'pointer'
                  }}
                >
                  {isAdding ? 'Adding...' : 'Add Repository'}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Chat Interface */}
        {selectedRepo ? (
          <>
            {/* Header */}
            <div style={{
              padding: '16px 20px',
              borderBottom: '1px solid #333',
              display: 'flex',
              alignItems: 'center',
              gap: '12px'
            }}>
              <svg style={{ width: '20px', height: '20px', color: '#d97757' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>
              </svg>
              <div>
                <div style={{ color: '#e5e5e5', fontSize: '15px', fontWeight: 500 }}>{selectedRepo.name}</div>
                <div style={{ color: '#666', fontSize: '12px' }}>{selectedRepo.url}</div>
              </div>
            </div>

            {/* Messages */}
            <div style={{
              flex: 1,
              overflow: 'auto',
              padding: '20px',
              display: 'flex',
              flexDirection: 'column',
              gap: '16px'
            }}>
              {/* Show status message if not ready */}
              {selectedRepo.status !== 'ready' && (
                <div style={{
                  padding: '16px',
                  backgroundColor: selectedRepo.status === 'failed' ? 'rgba(239, 68, 68, 0.1)' : 'rgba(245, 158, 11, 0.1)',
                  borderRadius: '8px',
                  border: `1px solid ${selectedRepo.status === 'failed' ? '#ef4444' : '#f59e0b'}`,
                  marginBottom: '16px'
                }}>
                  <div style={{
                    color: selectedRepo.status === 'failed' ? '#ef4444' : '#f59e0b',
                    fontWeight: 500,
                    marginBottom: '4px'
                  }}>
                    {selectedRepo.status === 'queued' && 'Repository is queued for processing...'}
                    {selectedRepo.status === 'processing' && 'Repository is being processed...'}
                    {selectedRepo.status === 'failed' && 'Repository processing failed'}
                  </div>
                  {selectedRepo.status === 'failed' && selectedRepo.errorMessage && (
                    <div style={{ color: '#999', fontSize: '13px' }}>
                      {selectedRepo.errorMessage}
                    </div>
                  )}
                  {selectedRepo.status !== 'failed' && (
                    <div style={{ color: '#999', fontSize: '13px' }}>
                      Chat will be available once indexing is complete.
                    </div>
                  )}
                </div>
              )}
              {messages.length === 0 ? (
                <div style={{
                  flex: 1,
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                  color: '#666'
                }}>
                  <svg style={{ width: '48px', height: '48px', marginBottom: '16px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                    <path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>
                  </svg>
                  <div style={{ fontSize: '14px' }}>Ask questions about this codebase</div>
                  <div style={{ fontSize: '12px', marginTop: '8px', color: '#555' }}>
                    Try: "How does authentication work?" or "Explain the main entry point"
                  </div>
                </div>
              ) : (
                messages.map((message, index) => (
                  <div
                    key={index}
                    style={{
                      display: 'flex',
                      gap: '12px',
                      padding: '16px',
                      borderRadius: '12px',
                      backgroundColor: message.role === 'user' ? '#2a2a2a' : 'transparent'
                    }}
                  >
                    {message.role === 'assistant' && (
                      <div style={{
                        width: '28px',
                        height: '28px',
                        borderRadius: '50%',
                        backgroundColor: '#d97757',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        flexShrink: 0
                      }}>
                        <span style={{ color: 'white', fontSize: '12px' }}>AI</span>
                      </div>
                    )}
                    <div style={{
                      flex: 1,
                      color: '#e5e5e5',
                      fontSize: '14px',
                      lineHeight: '1.6'
                    }}>
                      {message.role === 'assistant' ? (
                        <div
                          className="markdown-content"
                          dangerouslySetInnerHTML={{
                            __html: marked(message.content) as string
                          }}
                        />
                      ) : (
                        message.content
                      )}
                    </div>
                  </div>
                ))
              )}
              {isLoading && (
                <div style={{ display: 'flex', gap: '12px', padding: '16px' }}>
                  <div style={{
                    width: '28px',
                    height: '28px',
                    borderRadius: '50%',
                    backgroundColor: '#d97757',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0
                  }}>
                    <span style={{ color: 'white', fontSize: '12px' }}>AI</span>
                  </div>
                  <div style={{ flex: 1 }}>
                    {currentTool || toolHistory.length > 0 ? (
                      <ToolStatusIndicator currentTool={currentTool} toolHistory={toolHistory} />
                    ) : (
                      <div style={{ color: '#666', fontSize: '14px' }}>Thinking...</div>
                    )}
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Input */}
            <div style={{ padding: '16px 20px', borderTop: '1px solid #333' }}>
              <div style={{
                display: 'flex',
                gap: '12px',
                backgroundColor: '#2a2a2a',
                borderRadius: '12px',
                padding: '12px 16px',
                alignItems: 'flex-end'
              }}>
                <textarea
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder={selectedRepo.status === 'ready' ? "Ask about the codebase..." : "Waiting for indexing to complete..."}
                  rows={1}
                  disabled={selectedRepo.status !== 'ready'}
                  style={{
                    flex: 1,
                    backgroundColor: 'transparent',
                    border: 'none',
                    outline: 'none',
                    color: selectedRepo.status === 'ready' ? '#e5e5e5' : '#666',
                    fontSize: '14px',
                    resize: 'none',
                    minHeight: '24px',
                    maxHeight: '150px',
                    cursor: selectedRepo.status === 'ready' ? 'text' : 'not-allowed'
                  }}
                />
                <button
                  onClick={handleSendMessage}
                  disabled={!inputValue.trim() || isLoading || selectedRepo.status !== 'ready'}
                  style={{
                    padding: '8px 16px',
                    backgroundColor: inputValue.trim() && !isLoading && selectedRepo.status === 'ready' ? '#d97757' : '#333',
                    color: inputValue.trim() && !isLoading && selectedRepo.status === 'ready' ? 'white' : '#666',
                    border: 'none',
                    borderRadius: '8px',
                    cursor: inputValue.trim() && !isLoading && selectedRepo.status === 'ready' ? 'pointer' : 'not-allowed',
                    fontSize: '14px'
                  }}
                >
                  Send
                </button>
              </div>
            </div>
          </>
        ) : (
          <div style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            color: '#666'
          }}>
            <svg style={{ width: '64px', height: '64px', marginBottom: '20px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>
            </svg>
            <div style={{ fontSize: '16px', marginBottom: '8px' }}>Select or add a repository</div>
            <div style={{ fontSize: '14px' }}>Chat with your code using semantic search and graph context</div>
          </div>
        )}
      </div>

      {/* Markdown styles for rich text rendering */}
      <style>{`
        .markdown-content h1 {
          font-size: 20px;
          font-weight: 600;
          color: #f5f5f5;
          margin: 16px 0 10px 0;
          padding-bottom: 6px;
          border-bottom: 1px solid #333;
        }
        .markdown-content h2 {
          font-size: 17px;
          font-weight: 600;
          color: #f5f5f5;
          margin: 14px 0 8px 0;
        }
        .markdown-content h3 {
          font-size: 15px;
          font-weight: 600;
          color: #e5e5e5;
          margin: 12px 0 6px 0;
        }
        .markdown-content h4 {
          font-size: 14px;
          font-weight: 600;
          color: #e5e5e5;
          margin: 10px 0 4px 0;
        }
        .markdown-content p {
          margin: 6px 0;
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
          margin: 8px 0;
          padding-left: 20px;
        }
        .markdown-content li {
          margin: 4px 0;
          line-height: 1.5;
        }
        .markdown-content code {
          background: #2a2a2a;
          padding: 2px 5px;
          border-radius: 4px;
          font-family: 'SF Mono', Monaco, 'Andale Mono', monospace;
          font-size: 12px;
          color: #f8f8f2;
        }
        .markdown-content pre {
          background: #2a2a2a;
          padding: 10px 14px;
          border-radius: 8px;
          overflow-x: auto;
          margin: 10px 0;
        }
        .markdown-content pre code {
          background: none;
          padding: 0;
        }
        .markdown-content blockquote {
          border-left: 3px solid #d97757;
          padding-left: 14px;
          margin: 10px 0;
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
          margin: 12px 0;
        }
      `}</style>
    </div>
  );
}