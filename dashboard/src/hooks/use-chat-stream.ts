import { useState, useCallback } from 'react';
import type { ChatMessage, ChatMessageAPI } from '@/types';

// Tool display info matching backend
const TOOL_LABELS: Record<string, string> = {
  search_code: 'Searching code',
  get_file_content: 'Reading file',
  find_related: 'Finding related',
  web_search: 'Searching web',
  delegate_multiple: 'Delegating tasks',
  send_message: 'Sending message',
  read_messages: 'Reading messages',
  browser_navigate: 'Browsing web',
  browser_step: 'Taking action',
  browser_task: 'Researching',
};

// Tool icons
const TOOL_ICONS: Record<string, string> = {
  search_code: 'code',
  get_file_content: 'file',
  find_related: 'link',
  web_search: 'globe',
  delegate_multiple: 'users',
  send_message: 'message',
  read_messages: 'inbox',
  browser_navigate: 'chrome',
  browser_step: 'mouse-pointer',
  browser_task: 'search',
};

// Agent display info
const AGENT_LABELS: Record<string, string> = {
  coordinator: 'Thinking...',
  luffy: 'Thinking...',
  browser: 'Browser Agent',
  repo: 'Repo Agent',
  explore: 'Explore Agent',
  plan: 'Plan Agent',
  verify: 'Verify Agent',
  general: 'General Agent',
};

// Agent icons/colors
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

export interface ToolStatus {
  tool: string;
  label: string;
  icon?: string;
  status: 'running' | 'complete';
  duration_ms?: number;
}

export interface AgentStatus {
  agent: string;
  label: string;
  status: 'running' | 'complete';
  color?: string;
  task?: string;
  tools?: ToolStatus[];  // Tools executed by this agent
  currentTool?: ToolStatus | null;  // Currently running tool
}

interface UseChatStreamState {
  messages: ChatMessage[];
  isLoading: boolean;
  error: string | null;
  currentTool: ToolStatus | null;
  toolHistory: ToolStatus[];
  currentAgent: AgentStatus | null;
  agentHistory: AgentStatus[];
}

interface UseChatStreamReturn extends UseChatStreamState {
  sendMessage: (content: string, repositoryId?: string) => Promise<void>;
  clearMessages: () => void;
}

function generateId(): string {
  return `${Date.now()}-${Math.random().toString(36).substring(2, 9)}`;
}

export function useChatStream(): UseChatStreamReturn {
  const [state, setState] = useState<UseChatStreamState>({
    messages: [],
    isLoading: false,
    error: null,
    currentTool: null,
    toolHistory: [],
    currentAgent: null,
    agentHistory: [],
  });

  const sendMessage = useCallback(async (content: string, repositoryId?: string) => {
    if (!content.trim()) return;

    const userMessage: ChatMessage = {
      id: generateId(),
      role: 'user',
      content: content.trim(),
      timestamp: new Date(),
    };

    const currentMessages = state.messages;

    setState((prev) => ({
      ...prev,
      messages: [...prev.messages, userMessage],
      isLoading: true,
      error: null,
      currentTool: null,
      toolHistory: [],
      currentAgent: null,
      agentHistory: [],
    }));

    try {
      const messageHistory: ChatMessageAPI[] = currentMessages.map((msg) => ({
        role: msg.role,
        content: msg.content,
      }));

      // Add current message to history
      messageHistory.push({ role: 'user', content });

      // Use backend chat streaming endpoint
      const response = await fetch('/api/chats/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: messageHistory,
          repository_id: repositoryId,
        }),
      });

      if (!response.ok) {
        throw new Error(`Request failed: ${response.statusText}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error('No response body');

      const decoder = new TextDecoder();
      let buffer = '';
      let toolHistory: ToolStatus[] = [];
      let agentHistory: AgentStatus[] = [];
      let finalData: { message: string; response: string; sources: any[] } | null = null;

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

              // Handle agent events
              if (event.type === 'agent_start') {
                const agentStatus: AgentStatus = {
                  agent: event.agent_name,
                  label: AGENT_LABELS[event.agent_name] || event.agent_name,
                  status: 'running',
                  color: AGENT_COLORS[event.agent_name] || '#888',
                  task: event.task,
                };
                agentHistory = [...agentHistory, agentStatus];

                setState((prev) => ({
                  ...prev,
                  currentAgent: agentStatus,
                  agentHistory: [...agentHistory],
                }));
              } else if (event.type === 'agent_end') {
                agentHistory = agentHistory.map((a) =>
                  a.agent === event.agent_name && a.status === 'running'
                    ? { ...a, status: 'complete' as const, currentTool: null }
                    : a
                );

                setState((prev) => {
                  const updatedHistory = prev.agentHistory.map((a) =>
                    a.agent === event.agent_name && a.status === 'running'
                      ? { ...a, status: 'complete' as const, currentTool: null }
                      : a
                  );
                  // Keep current agent if there are still running agents
                  const stillRunning = updatedHistory.find(a => a.status === 'running');
                  return {
                    ...prev,
                    currentAgent: stillRunning || null,
                    agentHistory: updatedHistory,
                  };
                });
              } else if (event.type === 'handoff') {
                // Handoff event - agent switching
                const fromAgent = event.from_agent;
                const toAgent = event.to_agent;
                console.log(`Handoff: ${fromAgent} -> ${toAgent}`);
              } else if (event.type === 'tool_execution') {
                // Tool execution event (running, completed, or failed)
                // Find which agent is running this tool
                const agentName = event.agent_name;

                if (event.status === 'running') {
                  const toolStatus: ToolStatus = {
                    tool: event.tool,
                    label: TOOL_LABELS[event.tool] || event.tool,
                    icon: TOOL_ICONS[event.tool] || 'default',
                    status: 'running',
                  };

                  // Update tool history (for backward compatibility)
                  toolHistory = [...toolHistory, toolStatus];

                  // Update agent with this tool
                  agentHistory = agentHistory.map((a) =>
                    a.agent === agentName
                      ? {
                          ...a,
                          tools: [...(a.tools || []), toolStatus],
                          currentTool: toolStatus,
                        }
                      : a
                  );

                  setState((prev) => ({
                    ...prev,
                    currentTool: toolStatus,
                    toolHistory: [...toolHistory],
                    currentAgent: agentHistory.find(a => a.agent === agentName) || null,
                    agentHistory: [...agentHistory],
                  }));
                } else {
                  // completed or failed - mark tool as complete
                  toolHistory = toolHistory.map((t) =>
                    t.tool === event.tool && t.status === 'running'
                      ? { ...t, status: 'complete' as const, duration_ms: event.duration_ms }
                      : t
                  );

                  // Update agent's tool as complete
                  agentHistory = agentHistory.map((a) => {
                    if (a.agent === agentName) {
                      const updatedTools = (a.tools || []).map((t) =>
                        t.tool === event.tool && t.status === 'running'
                          ? { ...t, status: 'complete' as const, duration_ms: event.duration_ms }
                          : t
                      );
                      return {
                        ...a,
                        tools: updatedTools,
                        currentTool: a.currentTool?.tool === event.tool ? null : a.currentTool,
                      };
                    }
                    return a;
                  });

                  setState((prev) => ({
                    ...prev,
                    currentTool: null,
                    toolHistory: [...toolHistory],
                    agentHistory: [...agentHistory],
                  }));
                }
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

      // Add final message
      if (finalData) {
        const assistantMessage: ChatMessage = {
          id: generateId(),
          role: 'assistant',
          content: finalData.response || finalData.message || '',
          timestamp: new Date(),
          sources: finalData.sources,
        };

        setState((prev) => ({
          ...prev,
          messages: [...prev.messages, assistantMessage],
          isLoading: false,
          currentTool: null,
          currentAgent: null,
        }));
      }
    } catch (error) {
      const errorMessage: ChatMessage = {
        id: generateId(),
        role: 'assistant',
        content: 'Sorry, I encountered an error. Please try again.',
        timestamp: new Date(),
      };

      setState((prev) => ({
        ...prev,
        messages: [...prev.messages, errorMessage],
        isLoading: false,
        error: error instanceof Error ? error.message : 'Chat failed',
        currentTool: null,
        currentAgent: null,
      }));
    }
  }, [state.messages]);

  const clearMessages = useCallback(() => {
    setState({ messages: [], isLoading: false, error: null, currentTool: null, toolHistory: [], currentAgent: null, agentHistory: [] });
  }, []);

  return {
    ...state,
    sendMessage,
    clearMessages,
  };
}
