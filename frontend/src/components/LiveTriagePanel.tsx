import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowUpRight,
  BellRing,
  CheckCircle2,
  MessageSquare,
  Package,
  RefreshCw,
  Send,
  ShieldAlert,
  UserCheck,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import { UserRole } from '../types';
import { authFetch, getAccessToken } from '../utils/authStorage';
import { apiUrl, wsUrl } from '../config/api';

interface ConversationRow {
  id: string;
  customer_email: string;
  customer_name: string;
  title: string;
  status: string;
  escalation_target?: string | null;
  escalation_reason?: string | null;
  escalated_by_name?: string | null;
  target_manager_email?: string | null;
  target_manager_name?: string | null;
  assigned_handler_name?: string | null;
  last_confidence: number;
  last_message?: string | null;
  bot_reply_preview?: string | null;
  message_count: number;
  updated_at: string;
}

interface ManagerOption {
  id: string;
  email: string;
  full_name?: string | null;
  is_active: boolean;
}

interface ChatMsg {
  id: string;
  sender: string;
  sender_name?: string | null;
  content: string;
  confidence?: number | null;
  is_unclear_flagged: boolean;
  created_at: string;
}

interface CustomerOrder {
  id: string;
  order_code: string;
  product_name: string;
  product_sku?: string;
  size?: string;
  quantity: number;
  total_amount: number;
  payment_method: string;
  status: string;
  created_at: string;
}

interface LiveTriagePanelProps {
  userRole: UserRole;
  currentUserName?: string;
  currentUserEmail?: string;
  refreshSignal?: number;
}

const formatHandlerName = (role: UserRole, rawName?: string): string => {
  const prefix = role === 'admin' ? 'QL' : 'CSKH';
  const fallback = role === 'admin' ? 'Quản lý' : 'Nhân viên Tư vấn';
  const clean = (rawName || fallback).trim();
  if (clean.startsWith('QL - ') || clean.startsWith('CSKH - ')) {
    return clean;
  }
  return `${prefix} - ${clean}`;
};

const API_BASE = apiUrl('/api/v1/admin/conversations');
const API_MANAGERS = apiUrl('/api/v1/admin/conversations/managers');

const formatVND = (val: number) =>
  new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(val || 0);

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  escalated_manager: {
    label: 'Chuyển Quản lý',
    cls: 'bg-rose-100 text-rose-800 border-rose-300',
  },
  escalated_staff: {
    label: 'Gửi Nhân viên',
    cls: 'bg-amber-100 text-amber-800 border-amber-300',
  },
  in_progress: {
    label: 'Đang hỗ trợ',
    cls: 'bg-indigo-100 text-indigo-800 border-indigo-200',
  },
  resolved: {
    label: 'Đã hoàn tất',
    cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  },
  bot_handling: {
    label: 'AI tự động',
    cls: 'bg-slate-100 text-slate-600 border-slate-200',
  },
};

const ORDER_STATUS_STYLE: Record<string, string> = {
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  refunded: 'bg-teal-50 text-teal-700 border-teal-200',
  returned: 'bg-amber-50 text-amber-800 border-amber-200',
  paid: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  shipping: 'bg-sky-50 text-sky-700 border-sky-200',
  cancelled: 'bg-slate-100 text-slate-600 border-slate-200',
};

export const LiveTriagePanel: React.FC<LiveTriagePanelProps> = ({
  userRole,
  currentUserName,
  currentUserEmail,
  refreshSignal = 0,
}) => {
  const displayHandlerName = formatHandlerName(userRole, currentUserName);
  const [conversations, setConversations] = useState<ConversationRow[]>([]);
  const [activeFilter, setActiveFilter] = useState<'all' | 'needs_attention' | 'escalated_manager' | 'resolved'>(
    userRole === 'agent' ? 'needs_attention' : 'all'
  );
  const [loading, setLoading] = useState(false);

  const [selectedConv, setSelectedConv] = useState<ConversationRow | null>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [customerOrders, setCustomerOrders] = useState<CustomerOrder[]>([]);
  const [replyText, setReplyText] = useState('');
  const [sendingReply, setSendingReply] = useState(false);
  const [updatingOrder, setUpdatingOrder] = useState<string | null>(null);

  // Staff -> Manager escalation modal state
  const [managers, setManagers] = useState<ManagerOption[]>([]);
  const [escalateModalConv, setEscalateModalConv] = useState<ConversationRow | null>(null);
  const [selectedManagerEmail, setSelectedManagerEmail] = useState('');
  const [escalateReasonInput, setEscalateReasonInput] = useState('');
  const [escalatingToManager, setEscalatingToManager] = useState(false);
  const [escalateError, setEscalateError] = useState<string | null>(null);
  const [transferNotice, setTransferNotice] = useState<string | null>(null);

  // WebSocket realtime state
  const [wsStatus, setWsStatus] = useState<'connected' | 'reconnecting' | 'offline'>('offline');
  const [realtimeAlert, setRealtimeAlert] = useState<{
    title: string;
    detail: string;
    conversation?: ConversationRow;
  } | null>(null);

  const selectedConvRef = useRef<ConversationRow | null>(null);
  const activeFilterRef = useRef(activeFilter);
  selectedConvRef.current = selectedConv;
  activeFilterRef.current = activeFilter;

  const fetchManagers = async () => {
    try {
      const res = await authFetch(API_MANAGERS);
      if (!res.ok) return;
      const list: ManagerOption[] = await res.json();
      const activeList = list.filter((m) => m.is_active);
      setManagers(activeList);
      if (activeList.length > 0 && !selectedManagerEmail) {
        setSelectedManagerEmail(activeList[0].email);
      }
    } catch (err) {
      console.error('Lỗi tải danh sách Quản lý:', err);
    }
  };

  const fetchConversations = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        filter: activeFilter,
        role: userRole,
      });
      if (userRole === 'admin' && currentUserEmail) {
        params.set('manager_email', currentUserEmail);
      }
      const res = await authFetch(`${API_BASE}?${params.toString()}`);
      if (res.ok) {
        setConversations(await res.json());
      }
    } catch (err) {
      console.error('Lỗi tải danh sách hội thoại HITL:', err);
    } finally {
      setLoading(false);
    }
  };

  const fetchConversationDetails = async (convId: string) => {
    try {
      const [msgRes, ordRes] = await Promise.all([
        authFetch(`${API_BASE}/${convId}/messages`),
        authFetch(`${API_BASE}/${convId}/orders`),
      ]);
      if (msgRes.ok) setMessages(await msgRes.json());
      if (ordRes.ok) setCustomerOrders(await ordRes.json());
    } catch (err) {
      console.error('Lỗi tải chi tiết hội thoại:', err);
    }
  };

  useEffect(() => {
    fetchConversations();
    // Fallback polling chậm (30s) vì đã có WebSocket realtime đẩy trực tiếp
    const timer = setInterval(fetchConversations, 30000);
    return () => clearInterval(timer);
  }, [activeFilter, userRole, currentUserEmail]);

  // Kết nối WebSocket Realtime cho bảng điều phối CSKH / Quản lý
  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      setWsStatus('offline');
      return;
    }

    let socket: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let closedByClient = false;
    let retryDelayMs = 1500;

    const matchesCurrentFilter = (conv: ConversationRow): boolean => {
      const f = activeFilterRef.current;
      if (userRole === 'admin') {
        if (f === 'escalated_manager') {
          return conv.status === 'escalated_manager' || conv.status === 'in_progress';
        }
        if (f === 'resolved') return conv.status === 'resolved';
        return true;
      }
      if (f === 'needs_attention') {
        return ['escalated_staff', 'escalated_manager', 'in_progress'].includes(conv.status);
      }
      if (f === 'escalated_manager') {
        return conv.escalation_target === 'manager' || conv.status === 'escalated_manager';
      }
      if (f === 'resolved') return conv.status === 'resolved';
      return true;
    };

    const upsertConversation = (conv: ConversationRow) => {
      setConversations((prev) => {
        const filtered = prev.filter((item) => item.id !== conv.id);
        if (!matchesCurrentFilter(conv)) {
          return filtered;
        }
        return [conv, ...filtered];
      });
    };

    const connect = () => {
      if (closedByClient) return;
      const url = wsUrl(`/ws/admin/triage?token=${encodeURIComponent(token)}`);
      socket = new WebSocket(url);

      socket.onopen = () => {
        retryDelayMs = 1500;
        setWsStatus('connected');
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

          const conv: ConversationRow | undefined = payload.conversation;
          const msg: ChatMsg | undefined = payload.message;

          if (conv) {
            upsertConversation(conv);
          }

          if (payload.type === 'conversation_escalated_manager' && conv) {
            setRealtimeAlert({
              title:
                userRole === 'admin'
                  ? `Yêu cầu mới từ ${payload.escalated_by_name || 'Nhân viên CSKH'} chuyển lên cho bạn`
                  : `${payload.escalated_by_name || 'CSKH'} đã chuyển ca lên ${payload.target_manager_name || 'Quản lý'}`,
              detail: `${conv.customer_name}: ${payload.escalation_reason || conv.title}`,
              conversation: conv,
            });
          } else if (payload.type === 'conversation_escalated_staff' && conv && userRole === 'agent') {
            setRealtimeAlert({
              title: `Yêu cầu hỗ trợ trực tiếp mới từ ${conv.customer_name}`,
              detail: conv.escalation_reason || conv.title,
              conversation: conv,
            });
          }

          if (selectedConvRef.current && payload.conversation_id === selectedConvRef.current.id) {
            if (conv) {
              setSelectedConv(conv);
            }
            if (msg) {
              setMessages((prev) =>
                prev.some((existing) => existing.id === msg.id) ? prev : [...prev, msg]
              );
            }
            if (payload.type === 'order_updated' && payload.order) {
              const updatedOrder: CustomerOrder = payload.order;
              setCustomerOrders((prev) =>
                prev.map((o) => (o.order_code === updatedOrder.order_code ? updatedOrder : o))
              );
            }
          }
        } catch {
          // bỏ qua gói tin JSON lỗi
        }
      };

      socket.onerror = () => {
        socket?.close();
      };

      socket.onclose = () => {
        if (pingTimer) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (closedByClient) return;
        setWsStatus('reconnecting');
        reconnectTimer = window.setTimeout(() => {
          retryDelayMs = Math.min(retryDelayMs * 2, 10000);
          connect();
        }, retryDelayMs);
      };
    };

    connect();

    return () => {
      closedByClient = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (pingTimer) window.clearInterval(pingTimer);
      socket?.close();
    };
  }, [userRole, currentUserEmail]);

  useEffect(() => {
    if (userRole === 'agent') {
      fetchManagers();
    }
  }, [userRole]);

  useEffect(() => {
    if (refreshSignal > 0) {
      fetchConversations();
    }
  }, [refreshSignal]);

  useEffect(() => {
    if (!selectedConv) return;
    fetchConversationDetails(selectedConv.id);
    // Fallback polling chậm (30s) vì tin nhắn mới đã được đẩy qua WebSocket realtime
    const timer = setInterval(() => fetchConversationDetails(selectedConv.id), 30000);
    return () => clearInterval(timer);
  }, [selectedConv?.id]);

  const handleOpenConversation = async (conv: ConversationRow) => {
    setSelectedConv(conv);
    await fetchConversationDetails(conv.id);
  };

  const handleTakeover = async (conv: ConversationRow) => {
    const res = await authFetch(`${API_BASE}/${conv.id}/takeover`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ handler_name: displayHandlerName }),
    });
    if (res.ok) {
      const data = await res.json();
      setSelectedConv(data.conversation);
      await fetchConversationDetails(conv.id);
      await fetchConversations();
    }
  };

  const handleOpenEscalateModal = async (conv: ConversationRow) => {
    setEscalateError(null);
    setEscalateReasonInput(
      conv.escalation_reason || 'Cần Quản lý hỗ trợ xử lý khiếu nại / phê duyệt ngoại lệ.'
    );
    setEscalateModalConv(conv);
    if (managers.length === 0) {
      await fetchManagers();
    }
  };

  const handleSubmitEscalateToManager = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!escalateModalConv) return;
    if (!escalateReasonInput.trim()) {
      setEscalateError('Vui lòng nhập lý do chuyển lên Quản lý.');
      return;
    }

    setEscalatingToManager(true);
    setEscalateError(null);
    try {
      const res = await authFetch(`${API_BASE}/${escalateModalConv.id}/escalate-manager`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          reason: escalateReasonInput.trim(),
          staff_name: displayHandlerName,
          staff_email: currentUserEmail || null,
          manager_email: selectedManagerEmail || null,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || 'Không thể chuyển yêu cầu lên Quản lý.');
      }

      if (selectedConv?.id === escalateModalConv.id) {
        setSelectedConv(data.conversation);
        await fetchConversationDetails(escalateModalConv.id);
      }
      setTransferNotice(data.message || 'Đã chuyển tiếp yêu cầu lên Quản lý!');
      setEscalateModalConv(null);
      await fetchConversations();
    } catch (err: any) {
      setEscalateError(err.message || 'Lỗi kết nối khi chuyển lên Quản lý.');
    } finally {
      setEscalatingToManager(false);
    }
  };

  const handleUpdateOrderStatus = async (orderCode: string, newStatus: string) => {
    if (!selectedConv) return;
    setUpdatingOrder(orderCode);
    try {
      const res = await authFetch(`${API_BASE}/${selectedConv.id}/orders/${encodeURIComponent(orderCode)}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          status: newStatus,
          note: newStatus === 'refunded' ? 'Đã xử lý hoàn tiền về tài khoản khách hàng' : '',
        }),
      });
      if (res.ok) {
        await fetchConversationDetails(selectedConv.id);
      }
    } finally {
      setUpdatingOrder(null);
    }
  };

  const handleInsertOrderToReply = (o: CustomerOrder) => {
    const statusText =
      o.status === 'refunded'
        ? 'đã được hoàn tiền thành công'
        : o.status === 'returned'
        ? 'đã tiếp nhận hoàn trả (tiền sẽ được hoàn về tài khoản trong 24-48h làm việc)'
        : `hiện có trạng thái "${o.status}"`;
    setReplyText(
      `Chào Anh/Chị ${selectedConv?.customer_name || ''}, em đã kiểm tra đơn #${o.order_code} (${o.product_name} - ${formatVND(
        o.total_amount
      )}): đơn ${statusText} ạ. Anh/Chị kiểm tra lại giúp em nhé!`
    );
  };

  const handleSendReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedConv || !replyText.trim()) return;
    setSendingReply(true);
    try {
      const res = await authFetch(`${API_BASE}/${selectedConv.id}/reply`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sender_role: userRole === 'admin' ? 'manager' : 'agent',
          sender_name: displayHandlerName,
          content: replyText.trim(),
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setReplyText('');
        setSelectedConv(data.conversation);
        await fetchConversationDetails(selectedConv.id);
        await fetchConversations();
      }
    } finally {
      setSendingReply(false);
    }
  };

  const handleResolve = async () => {
    if (!selectedConv) return;
    const res = await authFetch(`${API_BASE}/${selectedConv.id}/resolve`, { method: 'POST' });
    if (res.ok) {
      const data = await res.json();
      setSelectedConv(data.conversation);
      await fetchConversationDetails(selectedConv.id);
      await fetchConversations();
    }
  };

  const pendingCount = conversations.filter((c) =>
    userRole === 'admin'
      ? c.status === 'escalated_manager'
      : c.status === 'escalated_staff' || c.status === 'escalated_manager'
  ).length;

  return (
    <div className="lg:col-span-7 bg-white border border-slate-200/90 rounded-2xl p-5 sm:p-6 shadow-sm flex flex-col justify-between">
      <div>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-sm font-bold tracking-tight text-slate-900 flex items-center gap-2 flex-wrap">
              <span>
                {userRole === 'admin'
                  ? 'Yêu Cầu Nhân Viên Chuyển Lên Quản Lý'
                  : 'Hội Thoại Trực Tiếp & Xử Lý Yêu Cầu (HITL)'}
              </span>
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                  wsStatus === 'connected'
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : 'bg-amber-50 text-amber-700 border-amber-200'
                }`}
                title={wsStatus === 'connected' ? 'Kết nối WebSocket trực tiếp' : 'Đang tự động kết nối lại WebSocket'}
              >
                {wsStatus === 'connected' ? (
                  <Wifi className="w-3 h-3" />
                ) : (
                  <WifiOff className="w-3 h-3" />
                )}
                <span>{wsStatus === 'connected' ? 'Realtime Live' : 'Đang kết nối lại...'}</span>
              </span>
              {pendingCount > 0 && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 border border-amber-300">
                  {pendingCount} yêu cầu đang chờ
                </span>
              )}
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              {userRole === 'admin'
                ? 'Chỉ hiển thị các đoạn chat do nhân viên CSKH chuyển cấp lên cho bạn xử lý.'
                : 'Xem yêu cầu khách gửi, kiểm tra đơn hàng thực tế và chuyển tiếp ca khó lên Quản lý.'}
            </p>
          </div>

          <div className="flex items-center gap-1.5 p-1 bg-slate-100 rounded-xl text-xs self-start sm:self-auto flex-wrap">
            {userRole === 'admin' ? (
              <>
                <button
                  onClick={() => setActiveFilter('all')}
                  className={`px-2.5 py-1 rounded-lg transition cursor-pointer ${
                    activeFilter === 'all' ? 'bg-white text-slate-900 font-bold shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Tất cả được chuyển
                </button>
                <button
                  onClick={() => setActiveFilter('escalated_manager')}
                  className={`px-2.5 py-1 rounded-lg transition flex items-center gap-1 cursor-pointer ${
                    activeFilter === 'escalated_manager' ? 'bg-rose-100 text-rose-800 font-bold' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <span>Chờ / Đang xử lý</span>
                </button>
                <button
                  onClick={() => setActiveFilter('resolved')}
                  className={`px-2.5 py-1 rounded-lg transition cursor-pointer ${
                    activeFilter === 'resolved' ? 'bg-emerald-100 text-emerald-800 font-bold' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Đã hoàn tất
                </button>
              </>
            ) : (
              <>
                <button
                  onClick={() => setActiveFilter('all')}
                  className={`px-2.5 py-1 rounded-lg transition cursor-pointer ${
                    activeFilter === 'all' ? 'bg-white text-slate-900 font-bold shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Tất cả
                </button>
                <button
                  onClick={() => setActiveFilter('needs_attention')}
                  className={`px-2.5 py-1 rounded-lg transition flex items-center gap-1 cursor-pointer ${
                    activeFilter === 'needs_attention' ? 'bg-amber-100 text-amber-800 font-bold' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <span>Cần hỗ trợ</span>
                </button>
                <button
                  onClick={() => setActiveFilter('escalated_manager')}
                  className={`px-2.5 py-1 rounded-lg transition flex items-center gap-1 cursor-pointer ${
                    activeFilter === 'escalated_manager' ? 'bg-rose-100 text-rose-800 font-bold' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <span>Đã chuyển Quản lý</span>
                </button>
              </>
            )}
          </div>
        </div>

        {realtimeAlert && (
          <div className="mb-3 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-900 text-xs flex items-center justify-between gap-3 shadow-xs">
            <div className="flex items-start gap-2 min-w-0">
              <BellRing className="w-4 h-4 shrink-0 text-rose-600 mt-0.5 animate-bounce" />
              <div className="min-w-0">
                <p className="font-bold text-rose-800 truncate">{realtimeAlert.title}</p>
                <p className="text-[11px] text-rose-700 truncate">{realtimeAlert.detail}</p>
              </div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {realtimeAlert.conversation && (
                <button
                  type="button"
                  onClick={() => {
                    const target = realtimeAlert.conversation!;
                    setRealtimeAlert(null);
                    handleOpenConversation(target);
                  }}
                  className="px-2.5 py-1 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-bold cursor-pointer"
                >
                  Mở ngay
                </button>
              )}
              <button
                type="button"
                onClick={() => setRealtimeAlert(null)}
                className="p-1 text-rose-500 hover:text-rose-800 cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}

        {transferNotice && (
          <div className="mb-3 p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-medium flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
              <span>{transferNotice}</span>
            </span>
            <button
              type="button"
              onClick={() => setTransferNotice(null)}
              className="text-emerald-600 hover:text-emerald-800 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
          {conversations.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
              {userRole === 'admin'
                ? 'Chưa có đoạn hội thoại nào được nhân viên chuyển lên cho bạn.'
                : 'Không có yêu cầu nào trong bộ lọc này.'}
            </div>
          ) : (
            conversations.map((c) => {
              const badge = STATUS_BADGE[c.status] || STATUS_BADGE.bot_handling;
              const isEscalated = c.status === 'escalated_staff' || c.status === 'escalated_manager';
              const canStaffTransfer =
                userRole === 'agent' && c.status !== 'escalated_manager' && c.status !== 'resolved';
              const confPct = Math.round((c.last_confidence || 0) * 100);
              return (
                <div
                  key={c.id}
                  className={`p-3.5 rounded-xl border transition-all duration-150 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                    c.status === 'escalated_manager'
                      ? 'bg-rose-50/70 border-rose-200 hover:border-rose-300'
                      : c.status === 'escalated_staff'
                      ? 'bg-amber-50/70 border-amber-200 hover:border-amber-300'
                      : 'bg-slate-50/60 border-slate-200/80 hover:bg-slate-50 hover:border-slate-300'
                  }`}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-bold text-slate-900 truncate">{c.customer_name}</span>
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${badge.cls}`}>
                        {badge.label}
                      </span>
                      <span className="text-[10px] text-slate-400 font-mono">
                        {new Date(c.updated_at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </div>
                    <p className="text-xs text-slate-800 font-medium truncate">
                      {c.last_message || c.title}
                    </p>
                    {(c.escalated_by_name || c.target_manager_name) && (
                      <p className="text-[11px] text-indigo-700 font-semibold truncate">
                        Chuyển bởi: {c.escalated_by_name || 'Nhân viên CSKH'} → {c.target_manager_name || 'Quản lý'}
                      </p>
                    )}
                    {c.escalation_reason && (isEscalated || c.status === 'in_progress') && (
                      <p className="text-[11px] text-rose-700 font-medium truncate flex items-center gap-1">
                        <AlertTriangle className="w-3 h-3 shrink-0" />
                        <span>Vấn đề: {c.escalation_reason}</span>
                      </p>
                    )}
                    {!c.escalation_reason && c.bot_reply_preview && (
                      <p className="text-[11px] text-slate-500 truncate">Bot: {c.bot_reply_preview}</p>
                    )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0 flex-wrap">
                    <div className="text-right">
                      <span className="block font-mono text-xs font-bold text-slate-700">{confPct}% tin cậy</span>
                      <span className="text-[10px] text-slate-400">{c.message_count} tin nhắn</span>
                    </div>

                    {canStaffTransfer && (
                      <button
                        type="button"
                        onClick={() => handleOpenEscalateModal(c)}
                        className="px-2.5 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-bold flex items-center gap-1 transition cursor-pointer"
                      >
                        <ArrowUpRight className="w-3.5 h-3.5" />
                        <span>Chuyển Quản lý</span>
                      </button>
                    )}

                    <button
                      onClick={() => handleOpenConversation(c)}
                      className={`px-2.5 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1 transition shadow-xs cursor-pointer ${
                        isEscalated
                          ? 'bg-amber-500 hover:bg-amber-600 text-white'
                          : 'bg-white hover:bg-indigo-50 text-indigo-700 border border-indigo-200'
                      }`}
                    >
                      <UserCheck className="w-3.5 h-3.5" />
                      <span>{isEscalated ? 'Xử Lý Ngay' : 'Xem Chat'}</span>
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-400 font-mono">
        <span className="flex items-center gap-1.5">
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
          <span>Tự động cập nhật yêu cầu mới</span>
        </span>
        <span>{conversations.length} phiên hội thoại</span>
      </div>

      {/* Modal Xử lý Yêu cầu & Tra cứu Đơn hàng Khách hàng */}
      {selectedConv && (
        <div className="fixed inset-0 bg-slate-900/45 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-5xl w-full flex flex-col max-h-[88vh] overflow-hidden">
            {/* Modal Header */}
            <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <MessageSquare className="w-4 h-4 text-indigo-600 shrink-0" />
                  <h3 className="font-extrabold text-slate-900 text-sm truncate">
                    {selectedConv.customer_name} ({selectedConv.customer_email})
                  </h3>
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                      (STATUS_BADGE[selectedConv.status] || STATUS_BADGE.bot_handling).cls
                    }`}
                  >
                    {(STATUS_BADGE[selectedConv.status] || STATUS_BADGE.bot_handling).label}
                  </span>
                </div>
                {(selectedConv.escalated_by_name || selectedConv.target_manager_name) && (
                  <p className="text-xs text-indigo-700 mt-1 font-semibold">
                    Chuyển tiếp: {selectedConv.escalated_by_name || 'Nhân viên CSKH'} →{' '}
                    {selectedConv.target_manager_name || 'Quản lý'}
                    {selectedConv.target_manager_email ? ` (${selectedConv.target_manager_email})` : ''}
                  </p>
                )}
                {selectedConv.escalation_reason && (
                  <p className="text-xs text-rose-700 mt-1 flex items-center gap-1 font-medium">
                    <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                    <span>Vấn đề khách báo: {selectedConv.escalation_reason}</span>
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2 flex-wrap shrink-0">
                {selectedConv.status !== 'in_progress' && selectedConv.status !== 'resolved' && (
                  <button
                    onClick={() => handleTakeover(selectedConv)}
                    className="px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold cursor-pointer"
                  >
                    Nhận Tiếp Quản
                  </button>
                )}
                {userRole === 'agent' && selectedConv.status !== 'escalated_manager' && selectedConv.status !== 'resolved' && (
                  <button
                    onClick={() => handleOpenEscalateModal(selectedConv)}
                    className="px-3 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-bold flex items-center gap-1 cursor-pointer"
                  >
                    <ArrowUpRight className="w-3.5 h-3.5" />
                    <span>Chuyển Quản lý</span>
                  </button>
                )}
                {selectedConv.status !== 'resolved' && (
                  <button
                    onClick={handleResolve}
                    className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center gap-1 cursor-pointer"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Hoàn tất</span>
                  </button>
                )}
                <button
                  onClick={() => setSelectedConv(null)}
                  className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* Modal Body: Left Chat History + Right Customer Orders Lookup */}
            <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 overflow-hidden">
              {/* Left: Messages + Reply */}
              <div className="lg:col-span-7 flex flex-col border-b lg:border-b-0 lg:border-r border-slate-100 overflow-hidden">
                <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-3 bg-slate-50/50">
                  {messages.map((m) => (
                    <div
                      key={m.id}
                      className={`flex flex-col ${
                        m.sender === 'system'
                          ? 'items-center'
                          : m.sender === 'user'
                          ? 'items-start'
                          : 'items-end'
                      }`}
                    >
                      {m.sender === 'system' ? (
                        <span className="text-[11px] px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-center">
                          {m.content}
                        </span>
                      ) : (
                        <div
                          className={`max-w-[85%] p-3 rounded-2xl text-xs leading-relaxed ${
                            m.sender === 'user'
                              ? 'bg-white border border-slate-200 text-slate-900'
                              : m.sender === 'agent' || m.sender === 'manager'
                              ? 'bg-emerald-600 text-white'
                              : m.is_unclear_flagged
                              ? 'bg-rose-50 border-2 border-rose-300 text-slate-800'
                              : 'bg-indigo-600 text-white'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2 mb-1 text-[10px] opacity-80 font-bold">
                            <span>
                              {m.sender === 'user'
                                ? selectedConv.customer_name
                                : m.sender_name || (m.sender === 'bot' ? 'Nova AI' : 'Hỗ trợ')}
                            </span>
                            {m.is_unclear_flagged && (
                              <span className="px-1.5 py-0.5 rounded bg-rose-600 text-white">
                                Khách báo chưa rõ
                              </span>
                            )}
                          </div>
                          <p className="whitespace-pre-wrap">{m.content}</p>
                        </div>
                      )}
                    </div>
                  ))}
                </div>

                {/* Quick Reply Chips + Input */}
                <div className="p-3 sm:p-4 border-t border-slate-100 bg-white space-y-2">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-[10px] font-bold text-slate-400 uppercase">Mẫu nhanh:</span>
                    <button
                      type="button"
                      onClick={() =>
                        setReplyText(
                          'Chào Anh/Chị, em đã kiểm tra và xác nhận hoàn tiền về tài khoản cho đơn hàng này. Tiền sẽ về tài khoản trong 24-48h làm việc ạ!'
                        )
                      }
                      className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 text-[10px] font-semibold text-slate-700 cursor-pointer"
                    >
                      Xác nhận hoàn tiền 24-48h
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setReplyText(
                          'Chào Anh/Chị, NovaSport hỗ trợ đổi size tận nhà miễn phí 2 chiều trong 60 ngày. Anh/Chị cho em xin size muốn đổi ạ!'
                        )
                      }
                      className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 text-[10px] font-semibold text-slate-700 cursor-pointer"
                    >
                      Hỗ trợ đổi size miễn phí
                    </button>
                  </div>

                  <form onSubmit={handleSendReply} className="space-y-2">
                    <textarea
                      rows={3}
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                          e.preventDefault();
                          handleSendReply(e);
                        }
                      }}
                      placeholder={`Nhập phản hồi với tư cách ${displayHandlerName}... (Nhấn Enter để xuống dòng)`}
                      className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs leading-relaxed focus:outline-none focus:ring-2 focus:ring-indigo-500/25 focus:border-indigo-400 resize-y"
                    />
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] text-slate-400">
                        Enter để xuống dòng • Ctrl+Enter để gửi nhanh
                      </span>
                      <button
                        type="submit"
                        disabled={sendingReply || !replyText.trim()}
                        className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white text-xs font-bold flex items-center gap-1.5 cursor-pointer"
                      >
                        <Send className="w-3.5 h-3.5" />
                        <span>Gửi trả lời</span>
                      </button>
                    </div>
                  </form>
                </div>
              </div>

              {/* Right: Customer Orders Lookup & Action */}
              <div className="lg:col-span-5 p-4 bg-white overflow-y-auto space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                    <Package className="w-4 h-4 text-indigo-600" />
                    <span>Đơn Hàng Của Khách ({customerOrders.length})</span>
                  </h4>
                  <span className="text-[10px] text-slate-400 font-mono">Lịch sử đơn hàng</span>
                </div>

                {customerOrders.length === 0 ? (
                  <div className="p-4 rounded-xl bg-slate-50 border border-dashed border-slate-200 text-xs text-slate-400 text-center">
                    Khách hàng này chưa có giao dịch nào gắn với email {selectedConv.customer_email}.
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {customerOrders.map((o) => {
                      const isMentioned =
                        selectedConv.escalation_reason?.toUpperCase().includes(o.order_code) ||
                        messages.some((m) => m.content.toUpperCase().includes(o.order_code));
                      return (
                        <div
                          key={o.id}
                          className={`p-3 rounded-xl border text-xs space-y-2 ${
                            isMentioned
                              ? 'bg-amber-50/60 border-amber-300 shadow-2xs'
                              : 'bg-slate-50/70 border-slate-200/80'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-bold text-indigo-700">#{o.order_code}</span>
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-bold border uppercase ${
                                ORDER_STATUS_STYLE[o.status] || 'bg-slate-100 text-slate-700 border-slate-200'
                              }`}
                            >
                              {o.status}
                            </span>
                          </div>

                          <div>
                            <div className="font-semibold text-slate-900">{o.product_name}</div>
                            <div className="text-[11px] text-slate-500 font-mono mt-0.5">
                              Size {o.size || '-'} • SL: {o.quantity} • {formatVND(o.total_amount)} ({o.payment_method})
                            </div>
                          </div>

                          <div className="flex items-center gap-1.5 flex-wrap pt-1 border-t border-slate-200/70">
                            {o.status === 'returned' && (
                              <button
                                type="button"
                                disabled={updatingOrder === o.order_code}
                                onClick={() => handleUpdateOrderStatus(o.order_code, 'refunded')}
                                className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-bold cursor-pointer disabled:opacity-50"
                              >
                                {updatingOrder === o.order_code ? 'Đang cập nhật...' : 'Xác nhận đã hoàn tiền'}
                              </button>
                            )}
                            <select
                              value={o.status}
                              disabled={updatingOrder === o.order_code}
                              onChange={(e) => handleUpdateOrderStatus(o.order_code, e.target.value)}
                              className="px-2 py-1 rounded-lg border border-slate-200 bg-white text-[11px] font-medium text-slate-700"
                            >
                              <option value="pending">pending</option>
                              <option value="paid">paid</option>
                              <option value="shipping">shipping</option>
                              <option value="completed">completed</option>
                              <option value="returned">returned</option>
                              <option value="refunded">refunded</option>
                              <option value="cancelled">cancelled</option>
                            </select>
                            <button
                              type="button"
                              onClick={() => handleInsertOrderToReply(o)}
                              className="px-2 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-[11px] font-semibold cursor-pointer"
                            >
                              Chèn vào trả lời
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Modal Chuyển tiếp hội thoại lên cấp Quản lý */}
      {escalateModalConv && (
        <div className="fixed inset-0 bg-slate-900/55 backdrop-blur-xs flex items-center justify-center p-4 z-[60]">
          <div className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-md w-full p-6">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl bg-rose-50 text-rose-600 flex items-center justify-center">
                  <ArrowUpRight className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-extrabold text-slate-900 text-sm">Chuyển Yêu Cầu Lên Quản Lý</h3>
                  <p className="text-[11px] text-slate-500">
                    Khách hàng: {escalateModalConv.customer_name} ({escalateModalConv.customer_email})
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setEscalateModalConv(null)}
                className="p-1.5 text-slate-400 hover:text-slate-600 rounded-xl cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSubmitEscalateToManager} className="mt-4 space-y-3.5">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">
                  Chọn Quản lý tiếp nhận *
                </label>
                {managers.length === 0 ? (
                  <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-800">
                    Không tìm thấy tài khoản Quản lý trực tuyến, hệ thống sẽ chuyển mặc định cho Quản lý chính.
                  </div>
                ) : (
                  <select
                    value={selectedManagerEmail}
                    onChange={(e) => setSelectedManagerEmail(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white text-xs text-slate-800 font-medium focus:outline-none focus:ring-2 focus:ring-rose-500/25 focus:border-rose-400"
                  >
                    {managers.map((m) => (
                      <option key={m.id} value={m.email}>
                        {m.full_name || m.email} ({m.email})
                      </option>
                    ))}
                  </select>
                )}
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">
                  Lý do / Ghi chú bàn giao cho Quản lý *
                </label>
                <textarea
                  rows={3}
                  required
                  value={escalateReasonInput}
                  onChange={(e) => setEscalateReasonInput(e.target.value)}
                  placeholder="Ví dụ: Khách yêu cầu hoàn tiền đơn hàng quá hạn, cần Quản lý phê duyệt..."
                  className="w-full p-3 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-rose-500/25 focus:border-rose-400"
                />
                <div className="flex items-center gap-1.5 flex-wrap mt-2">
                  {[
                    'Cần Quản lý phê duyệt hoàn tiền',
                    'Khách khiếu nại vượt thẩm quyền CSKH',
                    'Yêu cầu báo giá / chính sách đặc biệt',
                  ].map((preset) => (
                    <button
                      key={preset}
                      type="button"
                      onClick={() => setEscalateReasonInput(preset)}
                      className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-rose-50 hover:text-rose-700 text-[10px] font-semibold text-slate-600 cursor-pointer transition"
                    >
                      {preset}
                    </button>
                  ))}
                </div>
              </div>

              {escalateError && (
                <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">
                  {escalateError}
                </div>
              )}

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEscalateModalConv(null)}
                  className="px-3.5 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={escalatingToManager}
                  className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 disabled:opacity-50 text-white text-xs font-bold flex items-center gap-1.5 cursor-pointer"
                >
                  <ArrowUpRight className="w-3.5 h-3.5" />
                  <span>{escalatingToManager ? 'Đang chuyển...' : 'Xác Nhận Chuyển Quản Lý'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
