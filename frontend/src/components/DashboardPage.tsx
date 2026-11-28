import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Bot,
  Search,
  Command,
  Sparkles,
  TrendingUp,
  CheckCircle2,
  ShieldCheck,
  MessageSquare,
  AlertCircle,
  FileText,
  ShoppingBag,
  Send,
  LogOut,
  RefreshCw,
  UserPlus,
  Users,
  X,
  Check,
} from 'lucide-react';
import { UserRole } from '../types';
import { PolicyManagerSection } from './PolicyManagerSection';
import { FinanceTransactionsSection } from './FinanceTransactionsSection';
import { LiveTriagePanel } from './LiveTriagePanel';
import { authFetch } from '../utils/authStorage';
import { apiUrl } from '../config/api';

interface DashboardPageProps {
  userRole?: UserRole;
  userName?: string;
  userEmail?: string;
  onLogout?: () => void;
}

interface StaffMember {
  id: string;
  email: string;
  fullName: string;
  phoneNumber?: string;
  isActive: boolean;
  createdAt?: string;
}

interface AnalyticsOverview {
  conversations_today: number;
  total_conversations: number;
  ai_resolved_count: number;
  ai_resolved_rate: number;
  helpful_count: number;
  unhelpful_count: number;
  feedback_count: number;
  satisfaction_rate: number | null;
  active_staff_count: number;
  total_staff_count: number;
  pending_escalations: number;
}

interface SearchResultsPayload {
  query: string;
  conversations: Array<{
    id: string;
    customer_name: string;
    customer_email: string;
    title: string;
    status: string;
  }>;
  people: Array<{
    id: string;
    name: string;
    email: string;
    role: string;
  }>;
  transactions: Array<{
    id: string;
    order_code: string;
    customer_name: string;
    product_name: string;
    total_amount: number;
    status: string;
  }>;
  policies: Array<{
    filename: string;
    title: string;
    category: string;
    chunk_count: number;
  }>;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  userRole = 'admin',
  userName,
  userEmail,
  onLogout,
}) => {
  // Interactive mini test chat state
  const [testInput, setTestInput] = useState('');
  const [testMessages, setTestMessages] = useState<Array<{ role: 'user' | 'assistant'; text: string }>>([
    {
      role: 'assistant',
      text: 'Xin chào! Em là Trợ lý CSKH nội bộ. Anh/Chị có thể tra cứu nhanh chính sách đổi trả, vận chuyển hoặc kiểm tra thông tin sản phẩm tại đây ạ.'
    }
  ]);
  const [isTyping, setIsTyping] = useState(false);

  // Real Telemetry Overview + Sync state
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [syncing, setSyncing] = useState(false);

  // Ctrl+K Quick Search Palette
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [quickQuery, setQuickQuery] = useState('');
  const [searchingGlobal, setSearchingGlobal] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchResultsPayload | null>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  // Staff Management State (Exclusively for Sếp/Admin)
  const [staffList, setStaffList] = useState<StaffMember[]>([]);
  const [isStaffModalOpen, setIsStaffModalOpen] = useState(false);
  const [newStaffName, setNewStaffName] = useState('');
  const [newStaffEmail, setNewStaffEmail] = useState('');
  const [newStaffPassword, setNewStaffPassword] = useState('Password@123');
  const [newStaffPhone, setNewStaffPhone] = useState('');
  const [staffActionLoading, setStaffActionLoading] = useState(false);
  const [staffAlert, setStaffAlert] = useState<{ type: 'success' | 'error'; msg: string } | null>(null);

  const fetchOverview = useCallback(async () => {
    try {
      const res = await authFetch(apiUrl('/api/v1/admin/analytics/overview'));
      if (res.ok) {
        setOverview(await res.json());
      }
    } catch (err) {
      console.error('Lỗi tải thống kê tổng quan:', err);
    }
  }, []);

  const fetchStaffList = useCallback(async () => {
    if (userRole !== 'admin') return;
    try {
      const res = await authFetch(apiUrl('/api/v1/admin/staff'));
      if (!res.ok) return;
      const data = await res.json();
      if (Array.isArray(data)) {
        setStaffList(
          data.map((u: any) => ({
            id: u.id,
            fullName: u.full_name || 'Nhân viên Tư vấn',
            email: u.email,
            phoneNumber: u.phone_number || 'N/A',
            isActive: u.is_active,
            createdAt: new Date(u.created_at).toLocaleDateString('vi-VN'),
          }))
        );
      }
    } catch (err) {
      console.error('Lỗi tải danh sách nhân viên:', err);
    }
  }, [userRole]);

  useEffect(() => {
    fetchOverview();
    fetchStaffList();
  }, [fetchOverview, fetchStaffList]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsSearchOpen((prev) => !prev);
      } else if (e.key === 'Escape') {
        setIsSearchOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    if (isSearchOpen) {
      setTimeout(() => searchInputRef.current?.focus(), 50);
    } else {
      setQuickQuery('');
      setSearchResults(null);
    }
  }, [isSearchOpen]);

  useEffect(() => {
    if (!isSearchOpen) return;
    const trimmed = quickQuery.trim();
    if (!trimmed) {
      setSearchResults(null);
      return;
    }

    const timer = setTimeout(async () => {
      setSearchingGlobal(true);
      try {
        const res = await authFetch(apiUrl(`/api/v1/admin/search?q=${encodeURIComponent(trimmed)}`));
        if (res.ok) {
          setSearchResults(await res.json());
        }
      } catch (err) {
        console.error('Lỗi tìm kiếm nhanh:', err);
      } finally {
        setSearchingGlobal(false);
      }
    }, 200);
    return () => clearTimeout(timer);
  }, [quickQuery, isSearchOpen]);

  const handleLiveSync = async () => {
    setSyncing(true);
    try {
      await Promise.all([fetchOverview(), fetchStaffList()]);
      setRefreshSignal((n) => n + 1);
    } finally {
      setSyncing(false);
    }
  };

  const jumpToSection = (sectionId: string) => {
    setIsSearchOpen(false);
    setTimeout(() => {
      document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
  };

  const handleSendTest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!testInput.trim()) return;

    const userMsg = testInput.trim();
    setTestMessages(prev => [...prev, { role: 'user', text: userMsg }]);
    setTestInput('');
    setIsTyping(true);

    try {
      const res = await authFetch(apiUrl('/api/v1/chat/stream'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: userMsg,
          customer_email: 'admin-sandbox@novasport.vn',
          customer_name: 'Nội bộ CSKH',
        }),
      });
      if (!res.ok || !res.body) throw new Error('Lỗi kết nối RAG API');

      const reader = res.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let replyText = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        const lines = decoder.decode(value, { stream: true }).split('\n');
        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed.startsWith('data:')) continue;
          try {
            const parsed = JSON.parse(trimmed.replace(/^data:\s*/, ''));
            if (parsed.type === 'token' && parsed.content) replyText += parsed.content;
          } catch {
            // skip partial chunk
          }
        }
      }

      setTestMessages(prev => [
        ...prev,
        { role: 'assistant', text: replyText || 'Không có phản hồi.' },
      ]);
    } catch {
      setTestMessages(prev => [
        ...prev,
        { role: 'assistant', text: 'Không thể kết nối máy chủ hỗ trợ.' },
      ]);
    } finally {
      setIsTyping(false);
    }
  };

  const handleCreateStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    setStaffActionLoading(true);
    setStaffAlert(null);

    try {
      const res = await authFetch(apiUrl('/api/v1/admin/staff'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          full_name: newStaffName,
          email: newStaffEmail,
          password: newStaffPassword,
          phone_number: newStaffPhone || null
        })
      });

      if (res.ok) {
        const data = await res.json();
        setStaffList(prev => [
          {
            id: data.user.id,
            fullName: data.user.full_name,
            email: data.user.email,
            phoneNumber: data.user.phone_number || 'N/A',
            isActive: true,
            createdAt: 'Vừa xong'
          },
          ...prev
        ]);
        setStaffAlert({ type: 'success', msg: `Cấp tài khoản thành công cho ${newStaffName}!` });
        setNewStaffName('');
        setNewStaffEmail('');
        setNewStaffPhone('');
        fetchOverview();
        setTimeout(() => {
          setIsStaffModalOpen(false);
          setStaffAlert(null);
        }, 1200);
      } else {
        const err = await res.json().catch(() => ({}));
        setStaffAlert({ type: 'error', msg: err.detail || 'Lỗi khi cấp tài khoản.' });
      }
    } catch {
      setStaffAlert({ type: 'error', msg: 'Không thể kết nối máy chủ để cấp tài khoản.' });
    } finally {
      setStaffActionLoading(false);
    }
  };

  const handleToggleStaffStatus = async (id: string, currentStatus: boolean) => {
    try {
      const res = await authFetch(apiUrl(`/api/v1/admin/staff/${id}/toggle-status`), {
        method: 'PATCH',
      });
      if (res.ok) {
        setStaffList(prev => prev.map(s => s.id === id ? { ...s, isActive: !currentStatus } : s));
        fetchOverview();
      }
    } catch (e) {
      console.error('Lỗi cập nhật trạng thái nhân viên:', e);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 font-sans selection:bg-indigo-500 selection:text-white">
      
      {/* ===================================================================== */}
      {/* TOP NAVIGATION BAR */}
      {/* ===================================================================== */}
      <header className="h-14 border-b border-slate-200/90 bg-white/95 backdrop-blur-md px-4 sm:px-6 flex items-center justify-between sticky top-0 z-40 shadow-xs">
        
        {/* Left: Brand & Workspace */}
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-indigo-600 to-indigo-700 flex items-center justify-center text-white shadow-sm shadow-indigo-500/30">
              <Bot className="w-4 h-4" />
            </div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-sm tracking-tight text-slate-900">Nova AI Assistant</span>
              <span className="text-slate-300">/</span>
              <span className="text-xs font-mono font-medium text-slate-500">NovaSport CSKH</span>
            </div>
          </div>
        </div>

        {/* Center: Command Trigger */}
        <button
          type="button"
          onClick={() => setIsSearchOpen(true)}
          className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-100/90 border border-slate-200 text-xs text-slate-500 w-72 lg:w-96 cursor-pointer hover:bg-slate-100 hover:border-slate-300 transition text-left"
        >
          <Search className="w-3.5 h-3.5 text-slate-400" />
          <span className="flex-1 truncate">Tìm kiếm tri thức, đơn hàng, khách...</span>
          <div className="flex items-center gap-1 font-mono text-[10px] bg-white px-1.5 py-0.5 rounded border border-slate-200 text-slate-600 shadow-2xs">
            <Command className="w-3 h-3" />
            <span>K</span>
          </div>
        </button>

        {/* Right: Engine Status & User Profile */}
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setIsSearchOpen(true)}
            className="sm:hidden p-1.5 rounded-lg bg-slate-100 text-slate-600 hover:bg-slate-200 cursor-pointer"
            title="Tìm kiếm nhanh"
          >
            <Search className="w-4 h-4" />
          </button>

          <div className="flex items-center gap-2 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            <span className="hidden sm:inline">Live DB</span>
          </div>

          <div className="h-4 w-[1px] bg-slate-200 hidden sm:block" />

          {/* User Role Badge & Logout */}
          <div className="flex items-center gap-2.5">
            <div className="hidden md:block text-right">
              <span className="block text-xs font-bold text-slate-800">
                {userRole === 'admin' ? `QL - ${userName || 'Quản lý'}` : `CSKH - ${userName || 'Nhân viên Tư vấn'}`}
              </span>
            </div>
            <div className="w-7 h-7 rounded-lg bg-indigo-50 border border-indigo-200 flex items-center justify-center font-mono text-xs font-bold text-indigo-700" title={userName || (userRole === 'admin' ? 'Quản lý' : 'Nhân viên Tư vấn')}>
              {userRole === 'admin' ? 'QL' : 'CS'}
            </div>
            <button 
              onClick={onLogout}
              title="Đăng xuất"
              className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      {/* ===================================================================== */}
      {/* MAIN BENTO GRID DASHBOARD */}
      {/* ===================================================================== */}
      <main className="max-w-7xl mx-auto p-4 sm:p-6 lg:p-8 space-y-6">
        
        {/* Section Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight text-slate-900">
                Bảng Điều Hành Trung Tâm
              </h1>
              {userRole === 'admin' && (
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-indigo-100 text-indigo-700 uppercase tracking-wider">
                  Quyền Sếp (Admin)
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Theo dõi hội thoại khách hàng, tiếp nhận xử lý yêu cầu và vận hành đội ngũ CSKH.
            </p>
          </div>

          <div className="flex items-center gap-2">
            {/* Nút Cấp tài khoản cho Sếp */}
            {userRole === 'admin' && (
              <button
                onClick={() => { setIsStaffModalOpen(true); setStaffAlert(null); }}
                className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm shadow-indigo-500/25 flex items-center gap-1.5 transition cursor-pointer"
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>+ Cấp Tài Khoản Tư Vấn</span>
              </button>
            )}

            <button
              type="button"
              onClick={handleLiveSync}
              disabled={syncing}
              className="px-3 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 flex items-center gap-1.5 transition cursor-pointer shadow-xs disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
              <span>{syncing ? 'Đang đồng bộ...' : 'Đồng bộ Live'}</span>
            </button>
          </div>
        </div>

        {/* =================================================================== */}
        {/* BENTO ROW 1: 4 REAL TELEMETRY KPI METRICS */}
        {/* =================================================================== */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          
          {/* Metric 1 */}
          <div className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-sm hover:shadow-md transition-all duration-200">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Hội thoại hôm nay</span>
              <div className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center">
                <MessageSquare className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-4 flex items-baseline justify-between">
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-slate-900">
                {overview ? overview.conversations_today : '—'}
              </span>
              <span className="inline-flex items-center text-xs font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                <TrendingUp className="w-3 h-3 mr-1" /> {overview ? `${overview.total_conversations} tổng` : '...'}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-2">Phiên có tương tác trong ngày</p>
          </div>

          {/* Metric 2 */}
          <div className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-sm hover:shadow-md transition-all duration-200">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Tỷ lệ tự giải quyết</span>
              <div className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
                <CheckCircle2 className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-4 flex items-baseline justify-between">
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-slate-900">
                {overview ? `${overview.ai_resolved_rate}%` : '—'}
              </span>
              <span className="inline-flex items-center text-xs font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                {overview ? `${overview.pending_escalations} ca chờ` : '...'}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-2">
              {overview ? `${overview.ai_resolved_count} phiên xử lý không cần người` : 'Đang tính từ dữ liệu thật'}
            </p>
          </div>

          {/* Metric 3 */}
          <div className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-sm hover:shadow-md transition-all duration-200">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Mức độ hài lòng</span>
              <div className="w-8 h-8 rounded-lg bg-cyan-50 text-cyan-600 flex items-center justify-center">
                <ShieldCheck className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-4 flex items-baseline justify-between">
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-slate-900">
                {overview
                  ? overview.satisfaction_rate !== null
                    ? `${overview.satisfaction_rate}%`
                    : 'Chưa có'
                  : '—'}
              </span>
              <span className="inline-flex items-center text-xs font-mono font-bold text-cyan-700 bg-cyan-50 px-2 py-0.5 rounded-full border border-cyan-200">
                {overview ? `${overview.feedback_count} đánh giá` : '...'}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-2">
              {overview && overview.feedback_count > 0
                ? `${overview.helpful_count} hài lòng • ${overview.unhelpful_count} chưa rõ`
                : 'Khách hàng chưa gửi đánh giá'}
            </p>
          </div>

          {/* Metric 4 */}
          <div className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-sm hover:shadow-md transition-all duration-200">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Nhân sự Tư vấn</span>
              <div className="w-8 h-8 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center">
                <Users className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-4 flex items-baseline justify-between">
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-slate-900">
                {overview ? overview.active_staff_count : staffList.filter(s => s.isActive).length}
              </span>
              <span className="inline-flex items-center text-xs font-mono font-bold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded-full border border-indigo-200">
                {overview ? `${overview.total_staff_count} nhân viên` : 'Đang trực ca'}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-2">Tài khoản nhân viên đang hoạt động</p>
          </div>

        </div>

        {/* =================================================================== */}
        {/* BENTO ROW 2: LIVE CONVERSATION STREAM & KNOWLEDGE INGESTION */}
        {/* =================================================================== */}
        <div id="section-triage" className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          
          {/* Left: Live Conversation Triage (Real PostgreSQL + HITL) */}
          <LiveTriagePanel
            userRole={userRole}
            currentUserName={userName}
            currentUserEmail={userEmail}
            refreshSignal={refreshSignal}
          />

          {/* Right: Internal Quick CSKH Lookup Console */}
          <div className="lg:col-span-5 space-y-6">
            <div className="bg-white border border-slate-200/90 rounded-2xl p-5 sm:p-6 shadow-sm flex flex-col justify-between h-full min-h-[460px]">
              <div className="flex-1 flex flex-col min-h-0">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
                    <span>Tra Cứu Nhanh Chính Sách CSKH</span>
                  </h3>
                  <span className="text-[10px] font-mono text-slate-400">Hỗ trợ nội bộ</span>
                </div>

                {/* Messages Box */}
                <div className="flex-1 overflow-y-auto space-y-2.5 pr-1 text-xs">
                  {testMessages.map((m, idx) => (
                    <div 
                      key={idx} 
                      className={`p-2.5 rounded-xl border ${
                        m.role === 'user' 
                          ? 'bg-indigo-600 text-white border-transparent ml-4' 
                          : 'bg-slate-100 border-slate-200/80 text-slate-800 mr-2'
                      }`}
                    >
                      <p className="leading-relaxed whitespace-pre-wrap">{m.text}</p>
                    </div>
                  ))}
                  {isTyping && (
                    <div className="text-[10px] text-indigo-600 font-mono animate-pulse">
                      Đang tra cứu thông tin...
                    </div>
                  )}
                </div>
              </div>

              {/* Input */}
              <form onSubmit={handleSendTest} className="mt-3 flex items-center gap-2">
                <input
                  type="text"
                  value={testInput}
                  onChange={(e) => setTestInput(e.target.value)}
                  placeholder="Hỏi nhanh chính sách đổi trả, vận chuyển, size..."
                  className="flex-1 px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-indigo-500 transition"
                />
                <button
                  type="submit"
                  className="p-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl transition cursor-pointer shadow-xs"
                >
                  <Send className="w-3.5 h-3.5" />
                </button>
              </form>
            </div>
          </div>

        </div>

        {/* =================================================================== */}
        {/* BENTO ROW 3: STAFF MANAGEMENT SECTION (EXCLUSIVELY FOR SẾP / ADMIN) */}
        {/* =================================================================== */}
        {userRole === 'admin' && (
          <div id="section-staff" className="bg-white border border-slate-200/90 rounded-2xl p-5 sm:p-6 shadow-sm">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-100">
              <div>
                <div className="flex items-center gap-2">
                  <div className="w-7 h-7 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center">
                    <Users className="w-4 h-4" />
                  </div>
                  <h2 className="text-sm font-bold text-slate-900 tracking-tight">
                    Quản Lý Đội Ngũ Nhân Viên Tư Vấn (Quyền Sếp)
                  </h2>
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Chỉ Sếp (Admin) mới có quyền cấp tài khoản hoặc khóa quyền truy cập của Nhân viên Tư vấn.
                </p>
              </div>

              <button
                onClick={() => { setIsStaffModalOpen(true); setStaffAlert(null); }}
                className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm shadow-indigo-500/25 flex items-center gap-1.5 transition cursor-pointer self-start sm:self-auto"
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>+ Cấp Tài Khoản Mới</span>
              </button>
            </div>

            {/* Staff Table */}
            <div className="overflow-x-auto mt-4">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider font-bold border-b border-slate-100">
                  <tr>
                    <th className="py-2.5 px-4">Nhân viên</th>
                    <th className="py-2.5 px-4">Email Công Vụ</th>
                    <th className="py-2.5 px-4">Số điện thoại</th>
                    <th className="py-2.5 px-4">Trạng thái</th>
                    <th className="py-2.5 px-4 text-right">Thao tác Sếp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {staffList.map((s) => (
                    <tr key={s.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2.5">
                          <div className="w-7 h-7 rounded-lg bg-indigo-100 text-indigo-700 font-bold flex items-center justify-center text-xs">
                            {s.fullName.slice(0, 2).toUpperCase()}
                          </div>
                          <div>
                            <span className="block font-bold text-slate-900">{s.fullName}</span>
                            <span className="text-[10px] text-slate-400">Tham gia: {s.createdAt || 'Gần đây'}</span>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-4 font-mono text-slate-600">{s.email}</td>
                      <td className="py-3 px-4 font-mono text-slate-600">{s.phoneNumber || 'N/A'}</td>
                      <td className="py-3 px-4">
                        {s.isActive ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span> Đang trực ca
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200">
                            <span className="w-1.5 h-1.5 rounded-full bg-rose-500"></span> Đã khóa tài khoản
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-right">
                        <button
                          onClick={() => handleToggleStaffStatus(s.id, s.isActive)}
                          className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition cursor-pointer border ${
                            s.isActive
                              ? 'bg-slate-50 hover:bg-rose-50 text-slate-600 hover:text-rose-700 border-slate-200 hover:border-rose-200'
                              : 'bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border-emerald-200'
                          }`}
                        >
                          {s.isActive ? 'Khóa tài khoản' : 'Mở khóa lại'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* =================================================================== */}
        {/* BENTO ROW 4: POLICY & KNOWLEDGE BASE MANAGEMENT (ADMIN ONLY) */}
        {/* =================================================================== */}
        {userRole === 'admin' && (
          <div id="section-policies">
            <PolicyManagerSection refreshSignal={refreshSignal} />
          </div>
        )}

        {/* =================================================================== */}
        {/* BENTO ROW 5: PAYROLL & TRANSACTIONS (ADMIN ONLY) */}
        {/* =================================================================== */}
        {userRole === 'admin' && (
          <div id="section-transactions">
            <FinanceTransactionsSection refreshSignal={refreshSignal} />
          </div>
        )}

      </main>

      {/* ===================================================================== */}
      {/* MODAL: SẾP CẤP TÀI KHOẢN CHO NHÂN VIÊN TƯ VẤN */}
      {/* ===================================================================== */}
      {isStaffModalOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50 animate-in fade-in duration-200">
          <div className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-md w-full p-6 sm:p-7 relative">
            
            {/* Modal Header */}
            <div className="flex items-center justify-between pb-4 border-b border-slate-100 mb-5">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shadow-xs">
                  <UserPlus className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-extrabold text-slate-900 text-sm sm:text-base">Cấp Tài Khoản Tư Vấn Viên</h3>
                  <p className="text-[11px] text-slate-500">Tạo thông tin đăng nhập cho nhân viên trực ca</p>
                </div>
              </div>

              <button
                onClick={() => setIsStaffModalOpen(false)}
                className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-xl transition cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Feedback Alert */}
            {staffAlert && (
              <div className={`mb-4 p-3 rounded-xl text-xs flex items-center gap-2 ${
                staffAlert.type === 'success'
                  ? 'bg-emerald-50 border border-emerald-200 text-emerald-700 font-medium'
                  : 'bg-rose-50 border border-rose-200 text-rose-700'
              }`}>
                {staffAlert.type === 'success' ? <Check className="w-4 h-4 shrink-0 text-emerald-600" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
                <span>{staffAlert.msg}</span>
              </div>
            )}

            {/* Modal Form */}
            <form onSubmit={handleCreateStaff} className="space-y-3.5">
              <div>
                <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                  Họ và tên nhân viên *
                </label>
                <input
                  type="text"
                  required
                  value={newStaffName}
                  onChange={(e) => setNewStaffName(e.target.value)}
                  placeholder="Ví dụ: Trần Thị Mai"
                  className="w-full px-3.5 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs sm:text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                  Email công vụ *
                </label>
                <input
                  type="email"
                  required
                  value={newStaffEmail}
                  onChange={(e) => setNewStaffEmail(e.target.value)}
                  placeholder="mai.tran@enterprise.com"
                  className="w-full px-3.5 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs sm:text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                    Mật khẩu khởi tạo *
                  </label>
                  <input
                    type="password"
                    required
                    value={newStaffPassword}
                    onChange={(e) => setNewStaffPassword(e.target.value)}
                    placeholder="Tối thiểu 6 ký tự"
                    className="w-full px-3.5 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                    Số điện thoại
                  </label>
                  <input
                    type="tel"
                    value={newStaffPhone}
                    onChange={(e) => setNewStaffPhone(e.target.value)}
                    placeholder="0988 123 456"
                    className="w-full px-3.5 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                  />
                </div>
              </div>

              <div className="pt-2 flex items-center justify-end gap-2.5">
                <button
                  type="button"
                  onClick={() => setIsStaffModalOpen(false)}
                  className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition cursor-pointer"
                >
                  Hủy bỏ
                </button>
                <button
                  type="submit"
                  disabled={staffActionLoading}
                  className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm shadow-indigo-500/25 transition cursor-pointer disabled:opacity-50 flex items-center gap-1.5"
                >
                  {staffActionLoading ? (
                    <div className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  ) : (
                    <>
                      <span>Xác Nhận Cấp Tài Khoản</span>
                      <Check className="w-3.5 h-3.5" />
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ===================================================================== */}
      {/* MODAL: COMMAND PALETTE TÌM KIẾM NHANH (CTRL+K / CMD+K) */}
      {/* ===================================================================== */}
      {isSearchOpen && (
        <div
          className="fixed inset-0 bg-slate-900/45 backdrop-blur-xs flex items-start justify-center p-4 pt-16 z-50"
          onClick={() => setIsSearchOpen(false)}
        >
          <div
            className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-2xl w-full overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 px-4 py-3 border-b border-slate-100">
              <Search className="w-4 h-4 text-slate-400 shrink-0" />
              <input
                ref={searchInputRef}
                type="text"
                value={quickQuery}
                onChange={(e) => setQuickQuery(e.target.value)}
                placeholder="Tìm mã đơn (#DH-...), tên/email khách, nhân viên, file policy..."
                className="flex-1 text-xs sm:text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
              />
              {searchingGlobal && (
                <RefreshCw className="w-3.5 h-3.5 text-indigo-500 animate-spin shrink-0" />
              )}
              <button
                type="button"
                onClick={() => setIsSearchOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-600 rounded-lg cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="max-h-[60vh] overflow-y-auto p-3 space-y-3 text-xs">
              {!quickQuery.trim() ? (
                <div className="p-6 text-center text-slate-400">
                  Nhập từ khóa để tìm nhanh hội thoại, khách hàng, nhân viên, đơn hàng hoặc chính sách.
                </div>
              ) : searchResults ? (
                (() => {
                  const hasAny =
                    searchResults.conversations.length > 0 ||
                    searchResults.people.length > 0 ||
                    searchResults.transactions.length > 0 ||
                    searchResults.policies.length > 0;
                  if (!hasAny) {
                    return (
                      <div className="p-6 text-center text-slate-400">
                        Không tìm thấy kết quả nào khớp với &ldquo;{searchResults.query}&rdquo;.
                      </div>
                    );
                  }
                  return (
                    <>
                      {searchResults.conversations.length > 0 && (
                        <div>
                          <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                            Hội thoại ({searchResults.conversations.length})
                          </div>
                          {searchResults.conversations.map((c) => (
                            <button
                              key={c.id}
                              type="button"
                              onClick={() => jumpToSection('section-triage')}
                              className="w-full text-left px-3 py-2 rounded-xl hover:bg-indigo-50 flex items-center justify-between gap-2 cursor-pointer"
                            >
                              <div className="min-w-0">
                                <div className="font-bold text-slate-800 truncate">{c.customer_name} • {c.title}</div>
                                <div className="text-[11px] font-mono text-slate-400 truncate">{c.customer_email}</div>
                              </div>
                              <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 shrink-0">
                                {c.status}
                              </span>
                            </button>
                          ))}
                        </div>
                      )}

                      {searchResults.transactions.length > 0 && (
                        <div>
                          <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                            Đơn hàng / Giao dịch ({searchResults.transactions.length})
                          </div>
                          {searchResults.transactions.map((tx) => (
                            <button
                              key={tx.id}
                              type="button"
                              onClick={() => jumpToSection('section-transactions')}
                              className="w-full text-left px-3 py-2 rounded-xl hover:bg-indigo-50 flex items-center justify-between gap-2 cursor-pointer"
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <ShoppingBag className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
                                <div className="min-w-0">
                                  <div className="font-bold text-slate-800 truncate">
                                    #{tx.order_code} — {tx.product_name}
                                  </div>
                                  <div className="text-[11px] text-slate-500 truncate">{tx.customer_name}</div>
                                </div>
                              </div>
                              <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 shrink-0">
                                {tx.status}
                              </span>
                            </button>
                          ))}
                        </div>
                      )}

                      {searchResults.policies.length > 0 && (
                        <div>
                          <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                            Chính sách &amp; Tri thức ({searchResults.policies.length})
                          </div>
                          {searchResults.policies.map((p) => (
                            <button
                              key={p.filename}
                              type="button"
                              onClick={() => jumpToSection('section-policies')}
                              className="w-full text-left px-3 py-2 rounded-xl hover:bg-indigo-50 flex items-center justify-between gap-2 cursor-pointer"
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <FileText className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                                <div className="min-w-0">
                                  <div className="font-bold text-slate-800 truncate">{p.title}</div>
                                  <div className="text-[11px] font-mono text-slate-400 truncate">{p.filename}</div>
                                </div>
                              </div>
                              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 shrink-0">
                                {p.chunk_count} chunks
                              </span>
                            </button>
                          ))}
                        </div>
                      )}

                      {searchResults.people.length > 0 && (
                        <div>
                          <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                            Khách hàng &amp; Nhân sự ({searchResults.people.length})
                          </div>
                          {searchResults.people.map((person) => (
                            <button
                              key={person.id}
                              type="button"
                              onClick={() =>
                                jumpToSection(person.role === 'agent' ? 'section-staff' : 'section-triage')
                              }
                              className="w-full text-left px-3 py-2 rounded-xl hover:bg-indigo-50 flex items-center justify-between gap-2 cursor-pointer"
                            >
                              <div className="min-w-0">
                                <div className="font-bold text-slate-800 truncate">{person.name}</div>
                                <div className="text-[11px] font-mono text-slate-400 truncate">{person.email}</div>
                              </div>
                              <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 shrink-0">
                                {person.role === 'agent' ? 'Nhân viên' : 'Khách hàng'}
                              </span>
                            </button>
                          ))}
                        </div>
                      )}
                    </>
                  );
                })()
              ) : null}
            </div>
          </div>
        </div>
      )}

    </div>
  );
};
