import { useState, useCallback } from 'react';
import type { ChatMessage, ChatMessageAPI } from '@/types';

// Tool display info matching backend
const TOOL_LABELS: Record<string, string> = {
  search_code: 'Searching code',
  get_file_content: 'Reading file',
  find_related: 'Finding related',
  web_search: 'Searching web',
};

export interface ToolStatus {
  tool: string;
  label: string;
  status: 'running' | 'complete';
}

interface UseChatStreamState {
  messages: ChatMessage[];
  isLoading: boolean;
  error: string | null;
  currentTool: ToolStatus | null;
  toolHistory: ToolStatus[];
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
    }));

    try {
      const messageHistory: ChatMessageAPI[] = currentMessages.map((msg) => ({
        role: msg.role,
        content: msg.content,
      }));

      // Add current message to history
      messageHistory.push({ role: 'user', content });

      // Use unified streaming endpoint
      const response = await fetch('/api/aiservice/chat/stream', {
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
                toolHistory.push(toolStatus);

                setState((prev) => ({
                  ...prev,
                  currentTool: toolStatus,
                  toolHistory: [...toolHistory],
                }));
              } else if (event.type === 'tool_end') {
                setState((prev) => {
                  const updatedHistory = prev.toolHistory.map((t) =>
                    t.tool === event.tool ? { ...t, status: 'complete' as const } : t
                  );
                  return {
                    ...prev,
                    currentTool: null,
                    toolHistory: updatedHistory,
                  };
                });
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
      }));
    }
  }, [state.messages]);

  const clearMessages = useCallback(() => {
    setState({ messages: [], isLoading: false, error: null, currentTool: null, toolHistory: [] });
  }, []);

  return {
    ...state,
    sendMessage,
    clearMessages,
  };
}
