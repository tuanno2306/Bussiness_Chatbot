export type UserRole = 'admin' | 'agent' | 'customer';

export interface User {
  id: string;
  email: string;
  fullName: string;
  role: UserRole;
  avatarUrl?: string;
  isActive: boolean;
}

export interface ConversationItem {
  id: string;
  customerName: string;
  channel: 'web' | 'zalo' | 'facebook';
  lastMessage: string;
  botReplyPreview?: string;
  ragConfidence: number; // 0 to 100
  status: 'resolved' | 'needs_attention' | 'in_progress';
  timestamp: string;
  suggestedAction?: string;
}

export interface SystemMetrics {
  totalChatsToday: number;
  totalChatsGrowth: string;
  resolutionRate: number;
  ragFaithfulness: number;
  avgLatencySeconds: number;
  activeChunksCount: number;
  totalDocsCount: number;
}
