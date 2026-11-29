import React, { useState, useRef, useEffect } from 'react';
import { authFetch, getAccessToken } from '../utils/authStorage';
import { apiUrl, wsUrl } from '../config/api';
import {
  Bot,
  Send,
  Sparkles,
  Package,
  RotateCcw,
  CreditCard,
  UserCheck,
  LogOut,
  ThumbsUp,
  ThumbsDown,
  PhoneCall,
  History,
  Plus,
  AlertTriangle,
  ShieldAlert,
  Wifi,
  X,
  MessageSquare,
} from 'lucide-react';

interface CustomerPortalPageProps {
  customerName?: string;
  customerEmail?: string;
  onLogout?: () => void;
}

interface Message {
  id: string;
  dbId?: string;
  sender: 'bot' | 'user' | 'agent' | 'manager' | 'system';
  senderName?: string;
  text: string;
  timestamp: string;
  sources?: string[];
  isUnclearFlagged?: boolean;
  feedback?: 'helpful' | 'unhelpful' | null;
  orderInfo?: {
    code: string;
    status: string;
    carrier: string;
    estDelivery: string;
  };
}

interface ConversationSummary {
  id: string;
  title: string;
  status: string;
  escalation_target?: string | null;
  updated_at: string;
  message_count: number;
}

const API_CHAT_STREAM = apiUrl('/api/v1/chat/stream');
const API_CONVERSATIONS = apiUrl('/api/v1/conversations');

const CONV_STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  escalated_manager: { label: 'Đã báo Quản lý', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  escalated_staff: { label: 'Đã gửi Nhân viên', cls: 'bg-amber-50 text-amber-700 border-amber-200' },
  in_progress: { label: 'Đang được hỗ trợ', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  resolved: { label: 'Đã giải quyết', cls: 'bg-slate-100 text-slate-600 border-slate-200' },
  bot_handling: { label: 'AI hỗ trợ', cls: 'bg-indigo-50 text-indigo-700 border-indigo-200' },
};

export const CustomerPortalPage: React.FC<CustomerPortalPageProps> = ({
  customerName = 'Nguyễn Văn An',
  customerEmail = 'an.nguyen@example.com',
  onLogout,
}) => {
  const createWelcomeMsg = (): Message => ({
    id: 'welcome',
    sender: 'bot',
    senderName: 'Nova AI Assistant',
    text: `Dạ xin chào ${customerName}! Em là Nova AI Assistant – Trợ lý ảo CSKH 24/7 của NovaSport. Em có thể giải đáp các chính sách mua hàng, tư vấn chọn size thể thao, quy định đổi trả hoặc tra cứu đơn hàng của Quý khách ạ. Hôm nay em có thể hỗ trợ gì cho Quý khách ạ?`,
    timestamp: 'Vừa xong',
  });

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [activeConvStatus, setActiveConvStatus] = useState<string>('bot_handling');
  const [showMobileHistory, setShowMobileHistory] = useState(false);

  const [messages, setMessages] = useState<Message[]>([createWelcomeMsg()]);
  const [inputText, setInputText] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);

  // Escalation Modal state
  const [escalateModalOpen, setEscalateModalOpen] = useState(false);
  const [escalateTargetMsgId, setEscalateTargetMsgId] = useState<string | undefined>(undefined);
  const [escalateReason, setEscalateReason] = useState('');
  const [escalating, setEscalating] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const isStreamingRef = useRef(false);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isTyping]);

  const fetchConversations = async () => {
    if (!customerEmail) return;
    try {
      const res = await authFetch(`${API_CONVERSATIONS}?customer_email=${encodeURIComponent(customerEmail)}`);
      if (res.ok) {
        const data: ConversationSummary[] = await res.json();
        setConversations(data);
        if (activeConvId) {
          const found = data.find((c) => c.id === activeConvId);
          if (found) setActiveConvStatus(found.status);
        }
      }
    } catch (err) {
      console.warn('Không thể tải lịch sử trò chuyện:', err);
    }
  };

  const loadConversationMessages = async (convId: string, status?: string) => {
    if (!customerEmail) return;
    setActiveConvId(convId);
    if (status) setActiveConvStatus(status);
    setShowMobileHistory(false);
    try {
      const res = await authFetch(
        `${API_CONVERSATIONS}/${convId}/messages?customer_email=${encodeURIComponent(customerEmail)}`
      );
      if (res.ok) {
        const rows = await res.json();
        if (rows.length === 0) {
          setMessages([createWelcomeMsg()]);
          return;
        }
        setMessages(
          rows.map((r: any) => ({
            id: r.id,
            dbId: r.id,
            sender: r.sender,
            senderName: r.sender_name,
            text: r.content,
            isUnclearFlagged: r.is_unclear_flagged,
            feedback: r.feedback || null,
            timestamp: new Date(r.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          }))
        );
      }
    } catch (err) {
      console.warn('Không thể tải tin nhắn của phiên:', err);
    }
  };

  useEffect(() => {
    fetchConversations();
  }, [customerEmail]);

  // Kết nối WebSocket realtime theo phiên hội thoại đang mở
  useEffect(() => {
    if (!activeConvId) {
      setWsConnected(false);
      return;
    }

    const token = getAccessToken();
    if (!token) {
      setWsConnected(false);
      return;
    }

    let socket: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let closedByClient = false;
    let retryDelayMs = 1500;

    const connect = () => {
      if (closedByClient) return;
      const url = wsUrl(
        `/ws/conversations/${encodeURIComponent(activeConvId)}?token=${encodeURIComponent(token)}`
      );
      socket = new WebSocket(url);

      socket.onopen = () => {
        retryDelayMs = 1500;
        setWsConnected(true);
        pingTimer = window.setInterval(() => {
          if (socket && socket.readyState === WebSocket.OPEN) {
            socket.send('ping');
          }
        }, 25000);
      };

      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === 'connected' || payload.type === 'pong') return;

          if (payload.conversation) {
            const updatedConv = payload.conversation;
            if (updatedConv.status) {
              setActiveConvStatus(updatedConv.status);
            }
            setConversations((prev) => {
              const summary: ConversationSummary = {
                id: updatedConv.id,
                title: updatedConv.title,
                status: updatedConv.status,
                escalation_target: updatedConv.escalation_target,
                updated_at: updatedConv.updated_at,
                message_count: updatedConv.message_count,
              };
              return [summary, ...prev.filter((c) => c.id !== updatedConv.id)];
            });
          }

          const incoming = payload.message;
          if (!incoming || !incoming.id) return;

          // Tránh trùng lặp khi chính tab này đang nhận SSE stream bot/handoff
          if (isStreamingRef.current && (incoming.sender === 'bot' || incoming.sender === 'system')) {
            return;
          }

          setMessages((prev) => {
            if (prev.some((m) => m.dbId === incoming.id || m.id === incoming.id)) {
              return prev;
            }

            // Nếu là tin nhắn user optimistic vừa gửi từ tab hiện tại thì chỉ gắn dbId
            if (incoming.sender === 'user') {
              const optimisticIdx = [...prev]
                .reverse()
                .findIndex((m) => m.sender === 'user' && !m.dbId && m.text === incoming.content);
              if (optimisticIdx !== -1) {
                const realIdx = prev.length - 1 - optimisticIdx;
                return prev.map((m, idx) => (idx === realIdx ? { ...m, dbId: incoming.id } : m));
              }
            }

            const mapped: Message = {
              id: incoming.id,
              dbId: incoming.id,
              sender: incoming.sender,
              senderName: incoming.sender_name || undefined,
              text: incoming.content,
              isUnclearFlagged: Boolean(incoming.is_unclear_flagged),
              feedback: incoming.feedback || null,
              timestamp: new Date(incoming.created_at).toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit',
              }),
            };
            return [...prev, mapped];
          });
        } catch {
          // bỏ qua gói tin JSON lỗi
        }
      };

      socket.onerror = () => {
        socket?.close();
      };

      socket.onclose = () => {
        setWsConnected(false);
        if (pingTimer) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (closedByClient) return;
        reconnectTimer = window.setTimeout(() => {
          retryDelayMs = Math.min(retryDelayMs * 2, 10000);
          connect();
        }, retryDelayMs);
      };
    };

    connect();

    return () => {
      closedByClient = true;
      setWsConnected(false);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (pingTimer) window.clearInterval(pingTimer);
      socket?.close();
    };
  }, [activeConvId]);

  // Fallback polling chậm (30s) đề phòng mạng rớt gói WebSocket khi đang có CSKH/Quản lý hỗ trợ
  useEffect(() => {
    if (!activeConvId) return;
    if (!['escalated_staff', 'escalated_manager', 'in_progress'].includes(activeConvStatus)) return;
    const timer = setInterval(() => {
      loadConversationMessages(activeConvId);
      fetchConversations();
    }, 30000);
    return () => clearInterval(timer);
  }, [activeConvId, activeConvStatus]);

  const handleNewConversation = () => {
    setActiveConvId(null);
    setActiveConvStatus('bot_handling');
    setMessages([createWelcomeMsg()]);
    setShowMobileHistory(false);
  };

  const handleSend = async (textToSend?: string) => {
    const text = (textToSend || inputText).trim();
    if (!text) return;

    const userMsg: Message = {
      id: Date.now().toString(),
      sender: 'user',
      text,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    const currentHistory = [...messages, userMsg];
    setMessages((prev) => [...prev, userMsg]);
    if (!textToSend) setInputText('');
    setIsTyping(true);

    const botMsgId = (Date.now() + 1).toString();
    const initialBotMsg: Message = {
      id: botMsgId,
      sender: 'bot',
      senderName: 'Nova AI Assistant',
      text: '',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      sources: [],
    };

    setMessages((prev) => [...prev, initialBotMsg]);
    isStreamingRef.current = true;

    try {
      const response = await authFetch(API_CHAT_STREAM, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: text,
          history: currentHistory.slice(-6).map((m) => ({ sender: m.sender, text: m.text })),
          customer_email: customerEmail || undefined,
          customer_name: customerName || undefined,
          conversation_id: activeConvId || undefined,
        }),
      });

      if (!response.ok || !response.body) {
        throw new Error('Không thể kết nối API chat streaming');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let accumulatedText = '';
      let receivedFirstToken = false;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split('\n');

        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed.startsWith('data:')) continue;

          const jsonStr = trimmed.replace(/^data:\s*/, '').trim();
          if (!jsonStr) continue;

          try {
            const parsed = JSON.parse(jsonStr);
            if (parsed.type === 'token' && parsed.content) {
              if (!receivedFirstToken) {
                receivedFirstToken = true;
                setIsTyping(false);
              }
              accumulatedText += parsed.content;
              setMessages((prev) =>
                prev.map((m) => (m.id === botMsgId ? { ...m, text: accumulatedText } : m))
              );
            } else if (parsed.type === 'done') {
              if (parsed.conversation_id) {
                setActiveConvId(parsed.conversation_id);
              }
              if (parsed.message_id) {
                setMessages((prev) =>
                  prev.map((m) => (m.id === botMsgId ? { ...m, dbId: parsed.message_id } : m))
                );
              }
            }
          } catch {
            // bỏ qua chunk json chưa hoàn chỉnh
          }
        }
      }

      setIsTyping(false);
      isStreamingRef.current = false;
      await fetchConversations();
    } catch (err) {
      console.warn('Lỗi kết nối SSE backend:', err);
      setIsTyping(false);
      isStreamingRef.current = false;
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botMsgId
            ? {
                ...m,
                text: 'Dạ hệ thống đang tạm gián đoạn kết nối, Quý khách vui lòng thử lại hoặc liên hệ Hotline 1900 8866 ạ.',
              }
            : m
        )
      );
    }
  };

  const openEscalateModal = (msgDbId?: string) => {
    setEscalateTargetMsgId(msgDbId);
    setEscalateReason('');
    setEscalateModalOpen(true);
  };

  const handleMessageFeedback = async (msg: Message, value: 'helpful' | 'unhelpful') => {
    setMessages((prev) =>
      prev.map((m) =>
        m.id === msg.id
          ? {
              ...m,
              feedback: value,
              isUnclearFlagged: value === 'unhelpful' ? true : m.isUnclearFlagged,
            }
          : m
      )
    );

    if (activeConvId && msg.dbId) {
      try {
        await authFetch(`${API_CONVERSATIONS}/${activeConvId}/messages/${msg.dbId}/feedback`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ feedback: value }),
        });
      } catch (err) {
        console.warn('Không thể lưu đánh giá phản hồi:', err);
      }
    }

    if (value === 'unhelpful') {
      openEscalateModal(msg.dbId);
    }
  };

  const handleSubmitEscalation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!customerEmail) return;
    setEscalating(true);
    try {
      let targetConvId = activeConvId;
      if (!targetConvId) {
        const createRes = await authFetch(API_CONVERSATIONS, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            customer_email: customerEmail,
            customer_name: customerName,
            title: escalateReason.trim() || 'Yêu cầu hỗ trợ trực tiếp',
          }),
        });
        if (createRes.ok) {
          const created = await createRes.json();
          targetConvId = created.id;
          setActiveConvId(created.id);
        }
      }

      if (!targetConvId) throw new Error('Không thể khởi tạo phiên hỗ trợ');

      const res = await authFetch(`${API_CONVERSATIONS}/${targetConvId}/escalate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          customer_email: customerEmail,
          target: 'staff',
          reason: escalateReason.trim() || 'Câu trả lời của AI chưa rõ ràng, khách hàng cần nhân viên hỗ trợ trực tiếp.',
          message_id: escalateTargetMsgId || null,
        }),
      });

      if (res.ok) {
        const data = await res.json();
        setActiveConvStatus(data.conversation.status);
        setEscalateModalOpen(false);
        await loadConversationMessages(targetConvId, data.conversation.status);
        await fetchConversations();
      }
    } catch (err) {
      console.error('Lỗi gửi yêu cầu hỗ trợ:', err);
    } finally {
      setEscalating(false);
    }
  };

  const quickQuestions = [
    { icon: RotateCcw, label: 'Chính sách đổi trả 60 ngày của NovaSport' },
    { icon: Package, label: 'Kiểm tra tình trạng các đơn hàng của tôi' },
    { icon: CreditCard, label: 'Đơn bao nhiêu thì được miễn phí ship?' },
    { icon: PhoneCall, label: 'Tôi muốn gặp nhân viên tư vấn trực tiếp' },
  ];

  const activeBadge = CONV_STATUS_BADGE[activeConvStatus] || CONV_STATUS_BADGE.bot_handling;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 flex flex-col font-sans selection:bg-indigo-500 selection:text-white">
      {/* Top Header */}
      <header className="h-16 bg-white border-b border-slate-200/90 px-4 sm:px-8 flex items-center justify-between sticky top-0 z-30 shadow-xs">
        <div className="flex items-center gap-3">
          <button
            onClick={() => setShowMobileHistory((v) => !v)}
            className="lg:hidden p-2 rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-100 cursor-pointer"
            title="Lịch sử trò chuyện"
          >
            <History className="w-4 h-4" />
          </button>

          <div
            className={`w-9 h-9 rounded-xl bg-gradient-to-tr from-indigo-600 to-indigo-700 flex items-center justify-center text-white shadow-sm shadow-indigo-500/20 ${
              isTyping ? 'ring-2 ring-indigo-300' : ''
            }`}
          >
            <Bot className={`w-5 h-5 ${isTyping ? 'animate-spin' : ''}`} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-extrabold text-sm sm:text-base text-slate-900 tracking-tight">Nova AI Assistant</span>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                NovaSport 24/7
              </span>
            </div>
            <p className="text-[11px] text-slate-500 hidden sm:block">Trợ Lý CSKH &amp; Tư Vấn Thời Trang Thể Thao</p>
          </div>
        </div>

        {/* Right Info & Logout */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-indigo-100 text-indigo-700 font-bold flex items-center justify-center text-xs shadow-2xs">
            {customerName ? customerName.slice(0, 2).toUpperCase() : 'KH'}
          </div>
          <div className="text-right hidden sm:block">
            <span className="block text-xs font-bold text-slate-900">{customerName}</span>
            <span className="block text-[10px] text-emerald-600 font-semibold flex items-center gap-1 justify-end">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span> Khách hàng thành viên
            </span>
          </div>

          <button
            onClick={onLogout}
            className="px-3 py-1.5 rounded-xl border border-slate-200 hover:bg-slate-100 text-slate-600 text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Đăng xuất</span>
          </button>
        </div>
      </header>

      {/* Main Content Area with Chat History Sidebar */}
      <div className="flex-1 max-w-6xl w-full mx-auto p-4 sm:p-6 flex gap-5">
        {/* Left Sidebar: Chat History */}
        <aside
          className={`${
            showMobileHistory ? 'fixed inset-y-16 left-0 z-40 w-72 p-4 bg-white shadow-2xl border-r border-slate-200' : 'hidden'
          } lg:flex lg:w-72 lg:shrink-0 flex-col bg-white border border-slate-200/90 rounded-2xl p-4 shadow-xs h-[calc(100vh-8rem)] sticky top-20`}
        >
          <div className="flex items-center justify-between pb-3 border-b border-slate-100">
            <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
              <History className="w-4 h-4 text-indigo-600" />
              <span>Lịch Sử Trò Chuyện</span>
            </div>
            <button
              onClick={handleNewConversation}
              className="px-2.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-[11px] font-bold flex items-center gap-1 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Mới</span>
            </button>
          </div>

          <div className="flex-1 overflow-y-auto mt-3 space-y-2 pr-1">
            {conversations.length === 0 ? (
              <div className="text-center py-8 text-xs text-slate-400">
                Chưa có cuộc trò chuyện nào được lưu. Hãy gửi câu hỏi đầu tiên của bạn!
              </div>
            ) : (
              conversations.map((conv) => {
                const isActive = activeConvId === conv.id;
                const badge = CONV_STATUS_BADGE[conv.status] || CONV_STATUS_BADGE.bot_handling;
                return (
                  <button
                    key={conv.id}
                    onClick={() => loadConversationMessages(conv.id, conv.status)}
                    className={`w-full text-left p-2.5 rounded-xl border transition cursor-pointer ${
                      isActive
                        ? 'bg-indigo-50/80 border-indigo-300 shadow-2xs'
                        : 'bg-slate-50/60 hover:bg-slate-100/70 border-slate-200/70'
                    }`}
                  >
                    <div className="flex items-start gap-2">
                      <MessageSquare
                        className={`w-3.5 h-3.5 mt-0.5 shrink-0 ${isActive ? 'text-indigo-600' : 'text-slate-400'}`}
                      />
                      <span className="text-xs font-semibold text-slate-800 line-clamp-2">{conv.title}</span>
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-1">
                      <span className={`px-1.5 py-0.5 rounded-full text-[9px] font-bold border ${badge.cls}`}>
                        {badge.label}
                      </span>
                      <span className="text-[10px] text-slate-400 font-mono">
                        {new Date(conv.updated_at).toLocaleDateString('vi-VN')}
                      </span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* Right Main Chat Column */}
        <main className="flex-1 min-w-0 flex flex-col justify-between">
          {/* Top Bar: Quick Questions + Status + Direct Escalate */}
          <div className="mb-4">
            <div className="flex items-center justify-between gap-2 mb-2 flex-wrap">
              <div className="flex items-center gap-2">
                <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
                <span className="text-xs font-bold text-slate-600 uppercase tracking-wider">Câu hỏi thường gặp:</span>
                {activeConvId && (
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${activeBadge.cls}`}>
                    {activeBadge.label}
                  </span>
                )}
                {activeConvId && wsConnected && (
                  <span
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200"
                    title="Đang kết nối WebSocket thời gian thực"
                  >
                    <Wifi className="w-3 h-3" />
                    <span>Trực tiếp</span>
                  </span>
                )}
              </div>

              <button
                onClick={() => openEscalateModal()}
                className="px-3 py-1.5 rounded-xl bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold flex items-center gap-1.5 transition cursor-pointer"
              >
                <AlertTriangle className="w-3.5 h-3.5" />
                <span>Gặp Nhân viên Tư vấn</span>
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {quickQuestions.map((q, idx) => {
                const Icon = q.icon;
                return (
                  <button
                    key={idx}
                    onClick={() => handleSend(q.label)}
                    className="p-2.5 rounded-xl bg-white hover:bg-indigo-50/60 border border-slate-200/90 hover:border-indigo-300 text-left text-xs font-medium text-slate-700 flex items-center gap-2.5 transition shadow-2xs cursor-pointer group"
                  >
                    <div className="w-7 h-7 rounded-lg bg-indigo-50 text-indigo-600 group-hover:bg-indigo-600 group-hover:text-white flex items-center justify-center shrink-0 transition-colors">
                      <Icon className="w-3.5 h-3.5" />
                    </div>
                    <span className="truncate">{q.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Chat Message Container */}
          <div className="flex-1 bg-white border border-slate-200/90 rounded-3xl p-4 sm:p-6 shadow-sm overflow-y-auto space-y-5 min-h-[380px] max-h-[calc(100vh-20rem)]">
            {messages
              .filter((m) => m.sender === 'user' || m.text || m.orderInfo)
              .map((m) => {
                if (m.sender === 'system') {
                  return (
                    <div key={m.id} className="flex justify-center">
                      <div className="px-3.5 py-1.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[11px] font-medium text-center">
                        {m.text}
                      </div>
                    </div>
                  );
                }

                const isHumanSupport = m.sender === 'agent' || m.sender === 'manager';
                const isUser = m.sender === 'user';

                return (
                  <div
                    key={m.id}
                    className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}
                  >
                    <div
                      className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 font-bold text-xs shadow-2xs ${
                        isUser
                          ? 'bg-indigo-600 text-white'
                          : m.sender === 'manager'
                          ? 'bg-rose-100 text-rose-700 border border-rose-200'
                          : m.sender === 'agent'
                          ? 'bg-emerald-100 text-emerald-700 border border-emerald-200'
                          : 'bg-indigo-100 text-indigo-600'
                      }`}
                    >
                      {isUser ? (
                        customerName.slice(0, 2).toUpperCase()
                      ) : isHumanSupport ? (
                        <UserCheck className="w-4 h-4" />
                      ) : (
                        <Bot className="w-4 h-4" />
                      )}
                    </div>

                    <div className={`space-y-1.5 max-w-[85%] sm:max-w-[75%] ${isUser ? 'items-end' : 'items-start'}`}>
                      <div
                        className={`p-3.5 sm:p-4 rounded-2xl text-xs sm:text-sm leading-relaxed shadow-xs ${
                          isUser
                            ? 'bg-indigo-600 text-white rounded-tr-none'
                            : m.sender === 'manager'
                            ? 'bg-rose-50/80 border border-rose-200 text-slate-800 rounded-tl-none'
                            : isHumanSupport
                            ? 'bg-emerald-50/80 border border-emerald-200 text-slate-800 rounded-tl-none'
                            : 'bg-slate-50 border border-slate-200/80 text-slate-800 rounded-tl-none'
                        }`}
                      >
                        {isHumanSupport && (
                          <div
                            className={`text-[11px] font-bold tracking-tight mb-1 ${
                              m.sender === 'manager' ? 'text-rose-700' : 'text-emerald-700'
                            }`}
                          >
                            {m.senderName ||
                              (m.sender === 'manager' ? 'QL - Quản lý' : 'CSKH - Nhân viên Tư vấn')}
                          </div>
                        )}
                        <p className="whitespace-pre-wrap">{m.text}</p>

                        {!isUser && m.text && (
                          <div className="mt-1.5 text-[10px] text-slate-400 text-right font-mono">
                            {m.timestamp}
                          </div>
                        )}
                      </div>

                      {/* Feedback & Escalate Action Row under Bot messages */}
                      {m.sender === 'bot' && m.text && (
                        <div className="flex items-center gap-2 flex-wrap pl-1 text-[11px] text-slate-400">
                          <span>Câu trả lời hữu ích?</span>
                          <button
                            onClick={() => handleMessageFeedback(m, 'helpful')}
                            title="Hữu ích"
                            className={`p-1 rounded transition cursor-pointer flex items-center gap-1 ${
                              m.feedback === 'helpful'
                                ? 'text-emerald-600 bg-emerald-50 font-semibold px-1.5'
                                : 'hover:text-emerald-600'
                            }`}
                          >
                            <ThumbsUp className="w-3 h-3" />
                            {m.feedback === 'helpful' && <span>Hữu ích</span>}
                          </button>
                          <button
                            onClick={() => handleMessageFeedback(m, 'unhelpful')}
                            className={`p-1 rounded transition cursor-pointer ${
                              m.feedback === 'unhelpful'
                                ? 'text-rose-600 bg-rose-50'
                                : 'hover:text-rose-600'
                            }`}
                            title="Báo chưa hài lòng"
                          >
                            <ThumbsDown className="w-3 h-3" />
                          </button>
                          <span className="text-slate-300">•</span>
                          <button
                            onClick={() => openEscalateModal(m.dbId)}
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg border text-[11px] font-semibold transition cursor-pointer ${
                              m.isUnclearFlagged
                                ? 'bg-amber-50 text-amber-700 border-amber-200'
                                : 'bg-white hover:bg-amber-50 text-slate-600 hover:text-amber-800 border-slate-200 hover:border-amber-300'
                            }`}
                          >
                            <AlertTriangle className="w-3 h-3 text-amber-500" />
                            <span>
                              {m.isUnclearFlagged ? 'Đã chuyển Nhân viên hỗ trợ' : 'Chưa rõ? Gửi lên Nhân viên hỗ trợ'}
                            </span>
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}

            {/* Spinning Company Logo Reasoning Indicator */}
            {isTyping && (
              <div className="flex gap-3 items-center">
                <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-indigo-600 to-indigo-700 text-white flex items-center justify-center shrink-0 shadow-sm shadow-indigo-500/25">
                  <Bot className="w-4 h-4 animate-spin" />
                </div>
                <div className="bg-slate-50 border border-slate-200/80 px-4 py-2.5 rounded-2xl rounded-tl-none flex items-center gap-2.5">
                  <div className="w-5 h-5 rounded-full border-2 border-indigo-200 border-t-indigo-600 animate-spin shrink-0" />
                  <span className="text-[11px] text-slate-600 font-medium">Nova AI đang suy luận câu hỏi của Quý khách...</span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Bottom Input Box */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="mt-4"
          >
            <div className="bg-white border border-slate-200/90 rounded-2xl p-2 sm:p-2.5 shadow-sm flex items-center gap-2 focus-within:border-indigo-500 focus-within:ring-2 focus-within:ring-indigo-500/20 transition-all">
              <input
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="Nhập câu hỏi của bạn (ví dụ: đổi trả hàng, kiểm tra đơn #DH-...)..."
                className="flex-1 px-3 py-2 text-xs sm:text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none bg-transparent"
              />
              <button
                type="submit"
                disabled={!inputText.trim()}
                className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white rounded-xl text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer shadow-xs"
              >
                <span>Gửi</span>
                <Send className="w-3.5 h-3.5" />
              </button>
            </div>
            <p className="text-[11px] text-center text-slate-400 mt-2">
              Hệ thống hỗ trợ tự động 24/7 • Hotline tiếp nhận khẩn cấp:{' '}
              <span className="font-bold text-slate-600">1900 8866</span> (NovaSport)
            </p>
          </form>
        </main>
      </div>

      {/* Escalate to Staff / Manager Modal */}
      {escalateModalOpen && (
        <div className="fixed inset-0 bg-slate-900/45 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-md w-full p-6">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center">
                  <ShieldAlert className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-extrabold text-slate-900 text-sm">Gửi Yêu Cầu Hỗ Trợ Tới Nhân Viên</h3>
                  <p className="text-[11px] text-slate-500">Chuyển trực tiếp vấn đề của Quý khách cho chuyên viên CSKH</p>
                </div>
              </div>
              <button
                onClick={() => setEscalateModalOpen(false)}
                className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSubmitEscalation} className="mt-4 space-y-4">
              <div className="p-3 rounded-xl bg-amber-50/80 border border-amber-200 text-xs text-amber-900">
                <div className="font-bold">Bộ phận tiếp nhận: Đội ngũ Nhân viên Tư vấn CSKH</div>
                <div className="text-[11px] text-amber-700 mt-0.5">
                  Nhân viên sẽ kiểm tra đơn hàng và phản hồi trực tiếp cho Quý khách ngay trong khung chat này.
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">
                  Mô tả vấn đề Quý khách đang gặp (tùy chọn)
                </label>
                <textarea
                  value={escalateReason}
                  onChange={(e) => setEscalateReason(e.target.value)}
                  rows={3}
                  placeholder="Ví dụ: AI trả lời chưa rõ về điều kiện hoàn tiền cho đơn hàng của tôi..."
                  className="w-full p-3 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500/25 focus:border-indigo-400"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEscalateModalOpen(false)}
                  className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={escalating}
                  className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-bold cursor-pointer"
                >
                  {escalating ? 'Đang gửi...' : 'Gửi Yêu Cầu Ngay'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
