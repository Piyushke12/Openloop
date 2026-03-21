// API Configuration
export const API_BASE_URL = '/api';

// Routes
export const ROUTES = {
  HOME: '/',
  KNOWLEDGE_BASE: '/knowledge-base',
  REPOSITORIES: '/repositories',
  CHAT: '/chat',
} as const;

// Default values
export const DEFAULTS = {
  TOP_K: 5,
  CHUNK_SIZE: 512,
  CHUNK_OVERLAP: 50,
} as const;

// Sidebar navigation items
export const NAV_ITEMS = [
  { label: 'Knowledge Base', path: ROUTES.KNOWLEDGE_BASE, icon: 'book' },
  { label: 'Repositories', path: ROUTES.REPOSITORIES, icon: 'code' },
  { label: 'Chat', path: ROUTES.CHAT, icon: 'chat' },
] as const;
