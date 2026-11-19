import React, { useState, useRef, useEffect } from 'react';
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
  Paperclip,
  Clock,
  CheckCircle2,
  PhoneCall,
  Search
} from 'lucide-react';

interface CustomerPortalPageProps {
  customerName?: string;
  customerEmail?: string;
  onLogout?: () => void;
}

interface Message {
  id: string;
  sender: 'bot' | 'user';
  text: string;
  timestamp: string;
  sources?: string[];
  orderInfo?: {
    code: string;
    status: string;
    carrier: string;
    estDelivery: string;
  };
}

export const CustomerPortalPage: React.FC<CustomerPortalPageProps> = ({ 
  customerName = 'Nguyễn Văn An',
  customerEmail = 'an.nguyen@example.com',
  onLogout 
}) => {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: '1',
      sender: 'bot',
      text: `Dạ xin chào ${customerName}! Em là Nova AI Assistant – Trợ lý ảo CSKH 24/7 của NovaSport. Em có thể giải đáp các chính sách mua hàng, tư vấn chọn size thể thao, quy định đổi trả hoặc tra cứu lộ trình đơn hàng giúp Quý khách ạ. Hôm nay em có thể hỗ trợ gì cho Quý khách ạ?`,
      timestamp: 'Vừa xong',
      sources: ['01_gioi_thieu_thuong_hieu.md']
    }
  ]);
  const [inputText, setInputText] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isTyping]);

  const handleSend = async (textToSend?: string) => {
    const text = (textToSend || inputText).trim();
    if (!text) return;

    const userMsg: Message = {
      id: Date.now().toString(),
      sender: 'user',
      text: text,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };

    const currentHistory = [...messages, userMsg];
    setMessages(prev => [...prev, userMsg]);
    if (!textToSend) setInputText('');
    setIsTyping(true);

    const botMsgId = (Date.now() + 1).toString();
    const initialBotMsg: Message = {
      id: botMsgId,
      sender: 'bot',
      text: '',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      sources: []
    };

    setMessages(prev => [...prev, initialBotMsg]);

    try {
      const response = await fetch('http://localhost:8080/api/v1/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: text,
          history: currentHistory.slice(-6).map(m => ({ sender: m.sender, text: m.text }))
        })
      });

      if (!response.ok || !response.body) {
        throw new Error('Không thể kết nối API chat streaming');
      }

      setIsTyping(false);
      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let accumulatedText = '';
      let detectedSources: string[] = [];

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
              accumulatedText += parsed.content;
              setMessages(prev =>
                prev.map(m =>
                  m.id === botMsgId ? { ...m, text: accumulatedText } : m
                )
              );
            } else if (parsed.type === 'done') {
              if (parsed.sources && parsed.sources.length > 0) {
                detectedSources = parsed.sources;
                setMessages(prev =>
                  prev.map(m =>
                    m.id === botMsgId ? { ...m, sources: detectedSources } : m
                  )
                );
              }
            }
          } catch {
            // bỏ qua chunk json chưa hoàn chỉnh
          }
        }
      }

      // Xử lý widget phụ nếu câu hỏi liên quan đến mã vận đơn cụ thể
      if (text.includes('8821')) {
        setMessages(prev =>
          prev.map(m =>
            m.id === botMsgId
              ? {
                  ...m,
                  orderInfo: {
                    code: 'DH-8821',
                    status: 'Đang giao hàng',
                    carrier: 'Giao Hàng Nhanh (GHN)',
                    estDelivery: 'Dự kiến: Hôm nay (Theo hẹn)'
                  }
                }
              : m
          )
        );
      }
    } catch (err) {
      console.warn('Lỗi kết nối SSE backend, sử dụng phản hồi dự phòng:', err);
      setIsTyping(false);
      setMessages(prev =>
        prev.map(m =>
          m.id === botMsgId
            ? {
                ...m,
                text: 'Dạ theo chính sách của NovaSport, Quý khách được hỗ trợ đổi size miễn phí 2 chiều tận nhà trong vòng 60 ngày hoặc hoàn tiền trong 30 ngày nếu chưa ưng ý ạ. (Hotline hỗ trợ: 1900 8866)',
                sources: ['02_chinh_sach_doi_tra_hoan_tien.md']
              }
            : m
        )
      );
    }
  };

  const quickQuestions = [
    { icon: RotateCcw, label: 'Chính sách đổi trả 60 ngày của NovaSport' },
    { icon: Package, label: 'Tra cứu tình trạng đơn hàng #DH-8821' },
    { icon: CreditCard, label: 'Đơn bao nhiêu thì được miễn phí ship?' },
    { icon: PhoneCall, label: 'Tôi muốn gặp nhân viên tư vấn trực tiếp' }
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 flex flex-col font-sans selection:bg-indigo-500 selection:text-white">
      
      {/* Top Header */}
      <header className="h-16 bg-white border-b border-slate-200/90 px-4 sm:px-8 flex items-center justify-between sticky top-0 z-30 shadow-xs">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-indigo-600 to-indigo-700 flex items-center justify-center text-white shadow-sm shadow-indigo-500/20">
            <Bot className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-extrabold text-sm sm:text-base text-slate-900 tracking-tight">Nova AI Assistant</span>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                NovaSport 24/7
              </span>
            </div>
            <p className="text-[11px] text-slate-500 hidden sm:block">Trợ Lý CSKH & Tư Vấn Thời Trang Thể Thao</p>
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

      {/* Main Content Area */}
      <main className="flex-1 max-w-4xl w-full mx-auto p-4 sm:p-6 flex flex-col justify-between">
        
        {/* Quick Suggestion Pills */}
        <div className="mb-4">
          <div className="flex items-center gap-2 mb-2">
            <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
            <span className="text-xs font-bold text-slate-600 uppercase tracking-wider">Câu hỏi thường gặp:</span>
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

        {/* Messages Stream Container */}
        <div className="flex-1 bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-6 shadow-sm overflow-y-auto min-h-[380px] max-h-[520px] space-y-4">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`flex gap-3 ${m.sender === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              {m.sender === 'bot' && (
                <div className="w-8 h-8 rounded-xl bg-indigo-100 text-indigo-600 flex items-center justify-center shrink-0 mt-0.5 shadow-2xs">
                  <Bot className="w-4 h-4" />
                </div>
              )}

              <div className="space-y-1.5 max-w-[85%] sm:max-w-[75%]">
                <div
                  className={`p-3.5 sm:p-4 rounded-2xl text-xs sm:text-sm leading-relaxed shadow-xs ${
                    m.sender === 'user'
                      ? 'bg-indigo-600 text-white rounded-tr-none'
                      : 'bg-slate-50 border border-slate-200/80 text-slate-800 rounded-tl-none'
                  }`}
                >
                  <p className="whitespace-pre-wrap">{m.text}</p>

                  {/* Order tracking widget if available */}
                  {m.orderInfo && (
                    <div className="mt-3 p-3 bg-white rounded-xl border border-slate-200 text-slate-800 space-y-1.5 text-xs shadow-2xs">
                      <div className="flex items-center justify-between pb-1.5 border-b border-slate-100">
                        <span className="font-bold text-indigo-700">Mã đơn: #{m.orderInfo.code}</span>
                        <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-bold text-[10px]">
                          {m.orderInfo.status}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-slate-600 text-[11px]">
                        <span>Đơn vị giao hàng:</span>
                        <span className="font-semibold text-slate-900">{m.orderInfo.carrier}</span>
                      </div>
                      <div className="flex items-center justify-between text-slate-600 text-[11px]">
                        <span>Thời gian:</span>
                        <span className="font-semibold text-slate-900">{m.orderInfo.estDelivery}</span>
                      </div>
                    </div>
                  )}

                  {/* Sources tag for bot messages */}
                  {m.sources && m.sources.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-slate-200/70 text-[10px] text-slate-500 flex items-center justify-between">
                      <span className="flex items-center gap-1 font-mono">
                        <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                        Trích dẫn: {m.sources.join(', ')}
                      </span>
                      <span className="text-slate-400 font-mono">{m.timestamp}</span>
                    </div>
                  )}
                </div>

                {/* Feedback rating for bot message */}
                {m.sender === 'bot' && (
                  <div className="flex items-center gap-2 pl-1 text-[11px] text-slate-400">
                    <span>Câu trả lời hữu ích?</span>
                    <button 
                      onClick={() => alert('Cảm ơn Quý khách đã đánh giá tích cực!')}
                      className="hover:text-emerald-600 p-1 rounded transition cursor-pointer"
                    >
                      <ThumbsUp className="w-3 h-3" />
                    </button>
                    <button 
                      onClick={() => alert('Dạ xin lỗi Quý khách. Em đã ghi nhận để cải thiện ạ!')}
                      className="hover:text-rose-600 p-1 rounded transition cursor-pointer"
                    >
                      <ThumbsDown className="w-3 h-3" />
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}

          {/* Typing Indicator */}
          {isTyping && (
            <div className="flex gap-3 items-center">
              <div className="w-8 h-8 rounded-xl bg-indigo-100 text-indigo-600 flex items-center justify-center shrink-0">
                <Bot className="w-4 h-4" />
              </div>
              <div className="bg-slate-50 border border-slate-200/80 px-4 py-2.5 rounded-2xl rounded-tl-none flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-bounce"></span>
                <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-bounce [animation-delay:0.2s]"></span>
                <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-bounce [animation-delay:0.4s]"></span>
                <span className="text-[11px] text-slate-500 font-medium ml-1">Trợ lý AI đang tra cứu câu trả lời...</span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Bottom Input Box */}
        <form onSubmit={(e) => { e.preventDefault(); handleSend(); }} className="mt-4">
          <div className="bg-white border border-slate-200/90 rounded-2xl p-2 sm:p-2.5 shadow-sm flex items-center gap-2 focus-within:border-indigo-500 focus-within:ring-2 focus-within:ring-indigo-500/20 transition-all">
            <input
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder="Nhập câu hỏi của bạn (ví dụ: đổi trả hàng, mã đơn #DH-8821...)"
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
            Hệ thống hỗ trợ tự động 24/7 • Hotline tiếp nhận khẩn cấp: <span className="font-bold text-slate-600">1900 8866</span> (NovaSport)
          </p>
        </form>

      </main>

    </div>
  );
};
