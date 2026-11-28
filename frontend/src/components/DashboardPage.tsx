import React, { useState, useEffect } from 'react';
import {
  Bot,
  Search,
  Command,
  Sliders,
  Bell,
  Cpu,
  Layers,
  Sparkles,
  TrendingUp,
  CheckCircle2,
  ShieldCheck,
  Zap,
  Globe,
  MessageSquare,
  AlertCircle,
  FileText,
  Database,
  ArrowUpRight,
  Send,
  UserCheck,
  LogOut,
  ExternalLink,
  ChevronDown,
  RefreshCw,
  UserPlus,
  Users,
  X,
  Lock,
  Unlock,
  Check
} from 'lucide-react';
import { ConversationItem, UserRole } from '../types';
import { PolicyManagerSection } from './PolicyManagerSection';
import { FinanceTransactionsSection } from './FinanceTransactionsSection';
import { LiveTriagePanel } from './LiveTriagePanel';
import { authFetch } from '../utils/authStorage';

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

const mockConversations: ConversationItem[] = [
  {
    id: 'conv-101',
    customerName: 'Nguyễn Văn An',
    channel: 'web',
    lastMessage: 'Chính sách đổi trả sản phẩm thời trang trong bao nhiêu ngày?',
    botReplyPreview: 'Đổi size miễn phí trong 7 ngày theo chính sách bảo hành 2026...',
    ragConfidence: 98,
    status: 'resolved',
    timestamp: '1 phút trước'
  },
  {
    id: 'conv-102',
    customerName: 'Trần Thị Hoa',
    channel: 'zalo',
    lastMessage: 'Tôi muốn đặt số lượng 5,000 chiếc áo in logo riêng để xuất khẩu',
    botReplyPreview: 'Yêu cầu báo giá sỉ vượt thẩm quyền, chuyển tiếp nhân viên...',
    ragConfidence: 52,
    status: 'needs_attention',
    timestamp: '3 phút trước',
    suggestedAction: 'Báo giá sỉ B2B'
  },
  {
    id: 'conv-103',
    customerName: 'Lê Minh Đức',
    channel: 'facebook',
    lastMessage: 'Đơn #DH-8821 của mình đã đến kho Hà Nội chưa shop?',
    botReplyPreview: 'Tool check_order_status(DH-8821): Đơn đang giao qua GHN...',
    ragConfidence: 100,
    status: 'resolved',
    timestamp: '6 phút trước'
  },
  {
    id: 'conv-104',
    customerName: 'Hoàng Hải Yến',
    channel: 'web',
    lastMessage: 'Shop có xuất hóa đơn GTGT điện tử ngay khi thanh toán không?',
    botReplyPreview: 'Có hỗ trợ xuất hóa đơn điện tử tự động qua email...',
    ragConfidence: 94,
    status: 'resolved',
    timestamp: '12 phút trước'
  }
];

export const DashboardPage: React.FC<DashboardPageProps> = ({ 
  userRole = 'admin',
  userName,
  userEmail,
  onLogout 
}) => {
  const [conversations, setConversations] = useState<ConversationItem[]>(mockConversations);
  const [activeFilter, setActiveFilter] = useState<'all' | 'needs_attention'>('all');
  
  // Interactive mini test chat state
  const [testInput, setTestInput] = useState('');
  const [testMessages, setTestMessages] = useState<Array<{ role: 'user' | 'assistant'; text: string }>>([
    {
      role: 'assistant',
      text: 'Xin chào! Em là Trợ lý CSKH nội bộ. Anh/Chị có thể tra cứu nhanh chính sách đổi trả, vận chuyển hoặc kiểm tra thông tin sản phẩm tại đây ạ.'
    }
  ]);
  const [isTyping, setIsTyping] = useState(false);

  // Staff Management State (Exclusively for Sếp/Admin)
  const [staffList, setStaffList] = useState<StaffMember[]>([
    {
      id: 'staff-1',
      fullName: 'Trần Thị Tư Vấn',
      email: 'tuvan01@enterprise.com',
      phoneNumber: '0988 776 655',
      isActive: true,
      createdAt: 'Hôm nay'
    }
  ]);
  const [isStaffModalOpen, setIsStaffModalOpen] = useState(false);
  const [newStaffName, setNewStaffName] = useState('');
  const [newStaffEmail, setNewStaffEmail] = useState('');
  const [newStaffPassword, setNewStaffPassword] = useState('Password@123');
  const [newStaffPhone, setNewStaffPhone] = useState('');
  const [staffActionLoading, setStaffActionLoading] = useState(false);
  const [staffAlert, setStaffAlert] = useState<{ type: 'success' | 'error'; msg: string } | null>(null);

  // Fetch staff list from backend if user is admin
  useEffect(() => {
    if (userRole === 'admin') {
      authFetch('http://localhost:8080/api/v1/admin/staff')
        .then(res => (res.ok ? res.json() : []))
        .then(data => {
          if (Array.isArray(data) && data.length > 0) {
            setStaffList(data.map((u: any) => ({
              id: u.id,
              fullName: u.full_name || 'Nhân viên Tư vấn',
              email: u.email,
              phoneNumber: u.phone_number || 'N/A',
              isActive: u.is_active,
              createdAt: new Date(u.created_at).toLocaleDateString('vi-VN')
            })));
          }
        })
        .catch(err => console.log('Demo mode for staff list:', err));
    }
  }, [userRole]);

  const handleTakeover = (id: string, name: string) => {
    setConversations(prev => 
      prev.map(c => c.id === id ? { ...c, status: 'in_progress' } : c)
    );
    alert(`⚡ Bạn đã tiếp quản phiên chat của ${name}. Bot đã chuyển quyền điều khiển cho bạn.`);
  };

  const handleSendTest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!testInput.trim()) return;

    const userMsg = testInput.trim();
    setTestMessages(prev => [...prev, { role: 'user', text: userMsg }]);
    setTestInput('');
    setIsTyping(true);

    try {
      const res = await authFetch('http://localhost:8080/api/v1/chat/stream', {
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
      let sources: string[] = [];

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
            if (parsed.type === 'done' && parsed.sources) sources = parsed.sources;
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
      const res = await authFetch('http://localhost:8080/api/v1/admin/staff', {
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
        setTimeout(() => {
          setIsStaffModalOpen(false);
          setStaffAlert(null);
        }, 1200);
      } else {
        const err = await res.json().catch(() => ({}));
        setStaffAlert({ type: 'error', msg: err.detail || 'Lỗi khi cấp tài khoản.' });
      }
    } catch {
      // Offline fallback demo
      setStaffList(prev => [
        {
          id: Date.now().toString(),
          fullName: newStaffName,
          email: newStaffEmail,
          phoneNumber: newStaffPhone || 'N/A',
          isActive: true,
          createdAt: 'Vừa xong'
        },
        ...prev
      ]);
      setStaffAlert({ type: 'success', msg: `Cấp tài khoản thành công cho ${newStaffName} (Demo)!` });
      setTimeout(() => {
        setIsStaffModalOpen(false);
        setStaffAlert(null);
      }, 1000);
    } finally {
      setStaffActionLoading(false);
    }
  };

  const handleToggleStaffStatus = async (id: string, currentStatus: boolean, name: string) => {
    try {
      await authFetch(`http://localhost:8080/api/v1/admin/staff/${id}/toggle-status`, {
        method: 'PATCH'
      });
    } catch (e) {
      console.log('Demo toggle status:', e);
    }
    setStaffList(prev => prev.map(s => s.id === id ? { ...s, isActive: !currentStatus } : s));
  };

  const filteredConversations = conversations.filter(c => {
    if (activeFilter === 'needs_attention') return c.status === 'needs_attention';
    return true;
  });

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
        <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-100/90 border border-slate-200 text-xs text-slate-500 w-72 lg:w-96 cursor-pointer hover:bg-slate-100 hover:border-slate-300 transition">
          <Search className="w-3.5 h-3.5 text-slate-400" />
          <span className="flex-1 truncate">Tìm kiếm tri thức, đơn hàng, khách...</span>
          <div className="flex items-center gap-1 font-mono text-[10px] bg-white px-1.5 py-0.5 rounded border border-slate-200 text-slate-600 shadow-2xs">
            <Command className="w-3 h-3" />
            <span>K</span>
          </div>
        </div>

        {/* Right: Engine Status & User Profile */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            <span className="hidden sm:inline">Online (99.98%)</span>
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

            <button className="px-3 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 flex items-center gap-1.5 transition cursor-pointer shadow-xs">
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Đồng bộ Live</span>
            </button>
          </div>
        </div>

        {/* =================================================================== */}
        {/* BENTO ROW 1: 4 TELEMETRY KPI METRICS */}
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
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-slate-900">1,428</span>
              <span className="inline-flex items-center text-xs font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                <TrendingUp className="w-3 h-3 mr-1" /> +14.2%
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-2">Tổng số phiên tương tác 24h</p>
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
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-slate-900">88.5%</span>
              <span className="inline-flex items-center text-xs font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                Mục tiêu 85%
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-2">1,264 phiên xử lý không cần người</p>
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
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-slate-900">97.2%</span>
              <span className="inline-flex items-center text-xs font-mono font-bold text-cyan-700 bg-cyan-50 px-2 py-0.5 rounded-full border border-cyan-200">
                Đánh giá tốt
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-2">Phản hồi tích cực từ khách hàng</p>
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
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-slate-900">{staffList.length}</span>
              <span className="inline-flex items-center text-xs font-mono font-bold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded-full border border-indigo-200">
                Đang trực ca
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-2">Tài khoản nhân viên hoạt động</p>
          </div>

        </div>

        {/* =================================================================== */}
        {/* BENTO ROW 2: LIVE CONVERSATION STREAM & KNOWLEDGE INGESTION */}
        {/* =================================================================== */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          
          {/* Left: Live Conversation Triage (Real PostgreSQL + HITL) */}
          <LiveTriagePanel
            userRole={userRole}
            currentUserName={userName}
            currentUserEmail={userEmail}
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
          <div className="bg-white border border-slate-200/90 rounded-2xl p-5 sm:p-6 shadow-sm">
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
                          onClick={() => handleToggleStaffStatus(s.id, s.isActive, s.fullName)}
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
        {userRole === 'admin' && <PolicyManagerSection />}

        {/* =================================================================== */}
        {/* BENTO ROW 5: PAYROLL & DEMO TRANSACTIONS (ADMIN ONLY) */}
        {/* =================================================================== */}
        {userRole === 'admin' && <FinanceTransactionsSection />}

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

    </div>
  );
};
