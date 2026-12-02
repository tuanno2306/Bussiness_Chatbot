import React, { useState, useEffect, useRef } from 'react';
import { 
  Bot, 
  Mail, 
  Lock, 
  Eye, 
  EyeOff, 
  ArrowRight, 
  ShieldCheck, 
  User as UserIcon,
  Phone,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  KeyRound,
  RotateCcw,
  ArrowLeft,
  MailCheck
} from 'lucide-react';
import { UserRole } from '../types';
import { apiUrl } from '../config/api';

const API_BASE_URL = apiUrl('/api/v1/auth');

function extractApiError(data: unknown, fallback: string): string {
  if (!data || typeof data !== 'object') return fallback;
  const detail = (data as { detail?: unknown }).detail;
  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object' && 'msg' in item && typeof item.msg === 'string') {
          return item.msg;
        }
        return null;
      })
      .filter((msg): msg is string => Boolean(msg));
    if (messages.length > 0) {
      return messages.join(' ');
    }
  }
  return fallback;
}

interface LoginPageProps {
  onLoginSuccess?: (
    role: UserRole,
    user?: { email: string; fullName: string },
    accessToken?: string,
    rememberMe?: boolean
  ) => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({ onLoginSuccess }) => {
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  
  // Login State
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);

  // Register State
  const [regFullName, setRegFullName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPhone, setRegPhone] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regConfirmPassword, setRegConfirmPassword] = useState('');
  const [agreeTerms, setAgreeTerms] = useState(true);

  // OTP Verification Multi-Step State
  const [regStep, setRegStep] = useState<'form' | 'otp'>('form');
  const [otpDigits, setOtpDigits] = useState<string[]>(['', '', '', '', '', '']);
  const [otpCooldown, setOtpCooldown] = useState<number>(0);
  const otpInputRefs = useRef<(HTMLInputElement | null)[]>([]);

  // Status & Feedback
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // OTP Cooldown Timer Effect
  useEffect(() => {
    let timer: ReturnType<typeof setInterval>;
    if (otpCooldown > 0) {
      timer = setInterval(() => {
        setOtpCooldown((prev) => prev - 1);
      }, 1000);
    }
    return () => clearInterval(timer);
  }, [otpCooldown]);

  const resetRegisterState = () => {
    setRegStep('form');
    setOtpDigits(['', '', '', '', '', '']);
    setErrorMessage(null);
    setSuccessMessage(null);
  };

  // =========================================================================
  // LOGIN SUBMIT HANDLER - TỰ ĐỘNG ĐIỀU HƯỚNG THEO ROLE CỦA TÀI KHOẢN
  // =========================================================================
  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setErrorMessage(null);

    const cleanInput = email.trim();

    try {
      const response = await fetch(`${API_BASE_URL}/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: cleanInput, password })
      });

      if (response.ok) {
        const data = await response.json();
        setIsLoading(false);
        const resolvedRole = (data.user?.role as UserRole) || 'customer';
        onLoginSuccess?.(
          resolvedRole,
          {
            email: data.user?.email || cleanInput,
            fullName:
              data.user?.full_name ||
              (resolvedRole === 'admin'
                ? 'System Administrator'
                : resolvedRole === 'agent'
                ? 'Nhân viên Tư vấn'
                : 'Khách hàng'),
          },
          data.access_token,
          rememberMe
        );
        return;
      } else {
        const errorData = await response.json().catch(() => ({}));
        setIsLoading(false);
        setErrorMessage(extractApiError(errorData, 'Email hoặc mật khẩu không chính xác.'));
        return;
      }
    } catch (err) {
      console.warn('Lỗi kết nối máy chủ backend:', err);
      setIsLoading(false);
      setErrorMessage('Không thể kết nối đến máy chủ backend (Port 8080). Vui lòng đảm bảo backend đang chạy.');
    }
  };

  // =========================================================================
  // STEP 1: GỬI MÃ OTP QUA EMAIL
  // =========================================================================
  const handleSendOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);

    const cleanFullName = regFullName.trim();
    const cleanEmail = regEmail.trim();

    // Form Client Validations
    if (!cleanFullName) {
      setErrorMessage('Vui lòng nhập họ và tên của bạn.');
      return;
    }
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setErrorMessage('Vui lòng nhập địa chỉ email hợp lệ.');
      return;
    }
    if (regPassword.length < 6) {
      setErrorMessage('Mật khẩu phải có tối thiểu 6 ký tự.');
      return;
    }
    if (regPassword !== regConfirmPassword) {
      setErrorMessage('Mật khẩu xác nhận không trùng khớp.');
      return;
    }
    if (!agreeTerms) {
      setErrorMessage('Vui lòng đồng ý với Điều khoản sử dụng và Chính sách bảo mật.');
      return;
    }

    setRegFullName(cleanFullName);
    setRegEmail(cleanEmail);
    setIsLoading(true);

    try {
      const response = await fetch(`${API_BASE_URL}/send-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: cleanEmail,
          full_name: cleanFullName
        })
      });

      const data = await response.json().catch(() => ({}));

      if (response.ok && data.success) {
        setIsLoading(false);
        setRegStep('otp');
        setOtpCooldown(data.cooldown_seconds || 60);
        setSuccessMessage(
          data.message ||
            `Mã xác thực OTP đã được gửi đến email ${cleanEmail}. Vui lòng kiểm tra hộp thư đến (hoặc mục Spam)!`
        );
        
        // Tự động focus vào ô nhập OTP đầu tiên
        setTimeout(() => {
          otpInputRefs.current[0]?.focus();
        }, 150);
        return;
      } else {
        setIsLoading(false);
        setErrorMessage(extractApiError(data, 'Không thể gửi mã xác thực OTP. Vui lòng kiểm tra lại email!'));
        return;
      }
    } catch (err) {
      console.warn('Lỗi kết nối máy chủ backend:', err);
      setIsLoading(false);
      setErrorMessage('Không thể kết nối đến máy chủ backend. Vui lòng thử lại sau ít phút.');
    }
  };

  // =========================================================================
  // XỬ LÝ NHẬP 6 Ô OTP TỰ ĐỘNG CHUYỂN FOCUS & PASTE
  // =========================================================================
  const handleOtpChange = (index: number, val: string) => {
    // Chỉ cho phép nhập chữ số
    if (!/^\d*$/.test(val)) return;

    const newOtp = [...otpDigits];

    // Trường hợp Paste chuỗi nhiều chữ số vào một ô
    if (val.length > 1) {
      const pastedDigits = val.slice(0, 6).split('');
      for (let i = 0; i < 6; i++) {
        newOtp[i] = pastedDigits[i] || '';
      }
      setOtpDigits(newOtp);
      const nextIdx = Math.min(pastedDigits.length, 5);
      otpInputRefs.current[nextIdx]?.focus();
      return;
    }

    newOtp[index] = val;
    setOtpDigits(newOtp);

    // Tự động nhảy sang ô tiếp theo
    if (val && index < 5) {
      otpInputRefs.current[index + 1]?.focus();
    }
  };

  const handleOtpKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace' && !otpDigits[index] && index > 0) {
      otpInputRefs.current[index - 1]?.focus();
    }
  };

  const handleOtpPaste = (e: React.ClipboardEvent<HTMLInputElement>) => {
    e.preventDefault();
    const pasteData = e.clipboardData.getData('text').trim();
    if (!/^\d+$/.test(pasteData)) return;

    const digits = pasteData.slice(0, 6).split('');
    const newOtp = [...otpDigits];
    digits.forEach((d, i) => {
      newOtp[i] = d;
    });
    setOtpDigits(newOtp);
    const nextIdx = Math.min(digits.length, 5);
    otpInputRefs.current[nextIdx]?.focus();
  };

  // =========================================================================
  // STEP 2: XÁC THỰC OTP VÀ TẠO TÀI KHOẢN
  // =========================================================================
  const handleVerifyAndRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    const fullOtp = otpDigits.join('');

    if (fullOtp.length !== 6) {
      setErrorMessage('Vui lòng nhập đầy đủ mã OTP gồm 6 chữ số.');
      return;
    }

    setIsLoading(true);
    setErrorMessage(null);

    try {
      const cleanEmail = regEmail.trim();
      const cleanFullName = regFullName.trim();
      const cleanPhone = regPhone.trim();
      const response = await fetch(`${API_BASE_URL}/verify-and-register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: cleanEmail,
          password: regPassword,
          full_name: cleanFullName,
          phone_number: cleanPhone || null,
          otp_code: fullOtp
        })
      });

      const data = await response.json().catch(() => ({}));

      if (response.ok && data.success) {
        setIsLoading(false);
        setSuccessMessage('Xác thực OTP thành công! Đang đăng nhập vào cổng khách hàng...');
        setTimeout(() => {
          onLoginSuccess?.(
            'customer',
            {
              email: data.user?.email || cleanEmail,
              fullName: data.user?.full_name || cleanFullName,
            },
            data.access_token,
            true
          );
        }, 800);
        return;
      } else {
        setIsLoading(false);
        setErrorMessage(extractApiError(data, 'Mã OTP không chính xác hoặc đã hết hạn.'));
        return;
      }
    } catch (err) {
      console.warn('Lỗi kết nối backend:', err);
      setIsLoading(false);
      setErrorMessage('Không thể kết nối đến máy chủ backend (Port 8080). Vui lòng đảm bảo backend đang chạy.');
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 font-sans flex flex-col justify-center items-center p-4 sm:p-6 relative overflow-hidden selection:bg-indigo-500 selection:text-white">
      
      {/* Soft Luminous Ambient Lights */}
      <div 
        className="absolute top-0 left-1/2 -translate-x-1/2 w-[900px] h-[400px] bg-gradient-to-b from-indigo-200/40 via-cyan-100/20 to-transparent blur-[140px] pointer-events-none"
        aria-hidden="true"
      />
      <div 
        className="absolute -bottom-24 -left-24 w-80 h-80 bg-purple-200/30 rounded-full blur-[120px] pointer-events-none" 
        aria-hidden="true"
      />

      {/* Main Form Card Container */}
      <div className="w-full max-w-[480px] relative z-10 my-8">
        
        {/* Brand Header */}
        <div className="flex flex-col items-center text-center mb-6">
          <div className="relative group mb-3">
            <div className="absolute -inset-1 bg-gradient-to-r from-indigo-500 to-cyan-500 rounded-2xl blur opacity-25 group-hover:opacity-40 transition duration-300"></div>
            <div className="relative w-12 h-12 rounded-2xl bg-white border border-slate-200/80 flex items-center justify-center shadow-md shadow-indigo-100">
              <Bot className="w-6 h-6 text-indigo-600" />
            </div>
          </div>
          
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 flex items-center gap-2">
            Nova AI Assistant <span className="text-[11px] px-2 py-0.5 rounded-full font-mono font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">NovaSport</span>
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Hệ Thống Trợ Lý AI Chăm Sóc Khách Hàng Doanh Nghiệp
          </p>
        </div>

        {/* Card Body */}
        <div className="bg-white border border-slate-200/90 rounded-3xl p-6 sm:p-8 shadow-xl shadow-slate-200/70 relative">
          
          {/* Subtle Top Accent Line */}
          <div className="absolute inset-x-8 top-0 h-[2px] bg-gradient-to-r from-transparent via-indigo-500 to-transparent"></div>

          {/* Top Auth Mode Tabs: Đăng nhập vs Đăng ký */}
          <div className="p-1 bg-slate-100 rounded-2xl flex items-center gap-1 mb-6 text-xs font-bold text-slate-600">
            <button
              type="button"
              onClick={() => { 
                setAuthMode('login'); 
                resetRegisterState(); 
              }}
              className={`flex-1 py-2 rounded-xl transition-all cursor-pointer text-center ${
                authMode === 'login'
                  ? 'bg-white text-indigo-600 shadow-sm font-extrabold'
                  : 'hover:text-slate-900'
              }`}
            >
              Đăng nhập
            </button>
            <button
              type="button"
              onClick={() => { 
                setAuthMode('register'); 
                resetRegisterState();
              }}
              className={`flex-1 py-2 rounded-xl transition-all cursor-pointer text-center flex items-center justify-center gap-1.5 ${
                authMode === 'register'
                  ? 'bg-white text-indigo-600 shadow-sm font-extrabold'
                  : 'hover:text-slate-900'
              }`}
            >
              <span>Đăng ký mới</span>
              <span className="w-1.5 h-1.5 rounded-full bg-indigo-600 animate-pulse"></span>
            </button>
          </div>

          {/* Feedback Alerts */}
          {errorMessage && (
            <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{errorMessage}</span>
            </div>
          )}

          {successMessage && (
            <div className="mb-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs flex items-center gap-2 font-medium">
              <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
              <span>{successMessage}</span>
            </div>
          )}

          {/* ================================================================= */}
          {/* VIEW 1: ĐĂNG NHẬP (LOGIN FORM) */}
          {/* ================================================================= */}
          {authMode === 'login' && (
            <div>
              <form onSubmit={handleLoginSubmit} className="space-y-4">
                <div>
                  <label htmlFor="loginEmail" className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1.5">
                    Email hoặc tài khoản đăng nhập
                  </label>
                  <div className="relative">
                    <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                      <Mail className="w-4 h-4" />
                    </div>
                    <input
                      id="loginEmail"
                      type="text"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="admin@enterprise.com hoặc email / tên tài khoản..."
                      className="w-full pl-10 pr-4 py-2.5 bg-slate-50/70 border border-slate-200 rounded-xl text-slate-900 placeholder:text-slate-400 text-xs sm:text-sm focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                    />
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label htmlFor="loginPassword" className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider">
                      Mật Khẩu
                    </label>
                    <a href="#forgot" className="text-xs font-semibold text-indigo-600 hover:text-indigo-700 transition-colors">
                      Quên?
                    </a>
                  </div>
                  <div className="relative">
                    <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                      <Lock className="w-4 h-4" />
                    </div>
                    <input
                      id="loginPassword"
                      type={showPassword ? 'text' : 'password'}
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      className="w-full pl-10 pr-11 py-2.5 bg-slate-50/70 border border-slate-200 rounded-xl text-slate-900 placeholder:text-slate-400 text-xs sm:text-sm focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute inset-y-0 right-0 pr-3.5 flex items-center text-slate-400 hover:text-slate-600 transition-colors cursor-pointer"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <div className="flex items-center justify-between pt-1">
                  <label className="flex items-center gap-2 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(e) => setRememberMe(e.target.checked)}
                      className="w-4 h-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500 cursor-pointer"
                    />
                    <span className="text-xs font-medium text-slate-600">Ghi nhớ phiên đăng nhập</span>
                  </label>
                  <span className="text-[11px] font-mono text-slate-500 flex items-center gap-1">
                    <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" /> SSL 256-bit
                  </span>
                </div>

                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full mt-2 py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 active:bg-indigo-800 text-white font-semibold text-xs sm:text-sm shadow-md shadow-indigo-500/25 hover:shadow-indigo-500/40 transition-all duration-150 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
                >
                  {isLoading ? (
                    <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  ) : (
                    <>
                      <span>Đăng Nhập Vào Hệ Thống</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </form>

              <div className="mt-5 text-center text-xs text-slate-500">
                Chưa có tài khoản?{' '}
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode('register');
                    resetRegisterState();
                  }}
                  className="font-bold text-indigo-600 hover:text-indigo-700 transition cursor-pointer"
                >
                  Đăng ký ngay miễn phí
                </button>
              </div>
            </div>
          )}

          {/* ================================================================= */}
          {/* VIEW 2: ĐĂNG KÝ TÀI KHOẢN MỚI QUA EMAIL OTP */}
          {/* ================================================================= */}
          {authMode === 'register' && (
            <div>

              {/* BƯỚC 1: ĐIỀN THÔNG TIN TÀI KHOẢN */}
              {regStep === 'form' && (
                <form onSubmit={handleSendOtp} className="space-y-3.5">
                  {/* Full Name */}
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                      Họ và tên *
                    </label>
                    <div className="relative">
                      <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                        <UserIcon className="w-4 h-4" />
                      </div>
                      <input
                        type="text"
                        required
                        value={regFullName}
                        onChange={(e) => setRegFullName(e.target.value)}
                        placeholder="Nguyễn Văn An"
                        className="w-full pl-10 pr-4 py-2 bg-slate-50/70 border border-slate-200 rounded-xl text-slate-900 placeholder:text-slate-400 text-xs sm:text-sm focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                      />
                    </div>
                  </div>

                  {/* Email */}
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                      Email đăng ký *
                    </label>
                    <div className="relative">
                      <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                        <Mail className="w-4 h-4" />
                      </div>
                      <input
                        type="email"
                        required
                        value={regEmail}
                        onChange={(e) => setRegEmail(e.target.value)}
                        placeholder="an.nguyen@example.com"
                        className="w-full pl-10 pr-4 py-2 bg-slate-50/70 border border-slate-200 rounded-xl text-slate-900 placeholder:text-slate-400 text-xs sm:text-sm focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                      />
                    </div>
                  </div>

                  {/* Phone */}
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                      Số điện thoại
                    </label>
                    <div className="relative">
                      <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                        <Phone className="w-4 h-4" />
                      </div>
                      <input
                        type="tel"
                        value={regPhone}
                        onChange={(e) => setRegPhone(e.target.value)}
                        placeholder="0912 345 678"
                        className="w-full pl-10 pr-4 py-2 bg-slate-50/70 border border-slate-200 rounded-xl text-slate-900 placeholder:text-slate-400 text-xs sm:text-sm focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                      />
                    </div>
                  </div>


                  {/* Password & Confirm Password */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                        Mật khẩu *
                      </label>
                      <input
                        type="password"
                        required
                        value={regPassword}
                        onChange={(e) => setRegPassword(e.target.value)}
                        placeholder="Tối thiểu 6 ký tự"
                        className="w-full px-3 py-2 bg-slate-50/70 border border-slate-200 rounded-xl text-slate-900 placeholder:text-slate-400 text-xs focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                        Nhập lại mật khẩu *
                      </label>
                      <input
                        type="password"
                        required
                        value={regConfirmPassword}
                        onChange={(e) => setRegConfirmPassword(e.target.value)}
                        placeholder="Khớp mật khẩu"
                        className="w-full px-3 py-2 bg-slate-50/70 border border-slate-200 rounded-xl text-slate-900 placeholder:text-slate-400 text-xs focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all"
                      />
                    </div>
                  </div>

                  {/* Terms Checkbox */}
                  <div className="pt-1">
                    <label className="flex items-start gap-2 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        required
                        checked={agreeTerms}
                        onChange={(e) => setAgreeTerms(e.target.checked)}
                        className="w-4 h-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500 mt-0.5 cursor-pointer"
                      />
                      <span className="text-xs text-slate-600 leading-tight">
                        Tôi đồng ý với <a href="#terms" className="text-indigo-600 font-semibold underline">Điều khoản sử dụng</a> và <a href="#privacy" className="text-indigo-600 font-semibold underline">Chính sách bảo mật</a>.
                      </span>
                    </label>
                  </div>

                  {/* Submit Button -> Gửi OTP */}
                  <button
                    type="submit"
                    disabled={isLoading}
                    className="w-full mt-3 py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 active:bg-indigo-800 text-white font-semibold text-xs sm:text-sm shadow-md shadow-indigo-500/25 hover:shadow-indigo-500/40 transition-all duration-150 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
                  >
                    {isLoading ? (
                      <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    ) : (
                      <>
                        <span>Gửi Mã Xác Nhận OTP Qua Email</span>
                        <ArrowRight className="w-4 h-4" />
                      </>
                    )}
                  </button>

                  <div className="mt-4 text-center text-xs text-slate-500">
                    Đã có tài khoản?{' '}
                    <button
                      type="button"
                      onClick={() => {
                        setAuthMode('login');
                        resetRegisterState();
                      }}
                      className="font-bold text-indigo-600 hover:text-indigo-700 transition cursor-pointer"
                    >
                      Đăng nhập tại đây
                    </button>
                  </div>
                </form>
              )}

              {/* BƯỚC 2: NHẬP MÃ OTP XÁC NHẬN */}
              {regStep === 'otp' && (
                <form onSubmit={handleVerifyAndRegister} className="space-y-5">
                  <div className="text-center pt-1">
                    <div className="w-12 h-12 bg-indigo-50 border border-indigo-200/80 rounded-2xl flex items-center justify-center mx-auto mb-3 text-indigo-600 shadow-sm shadow-indigo-100">
                      <MailCheck className="w-6 h-6" />
                    </div>
                    <h3 className="text-base font-bold text-slate-900">
                      Xác thực địa chỉ Email
                    </h3>
                    <p className="text-xs text-slate-500 mt-1 max-w-[320px] mx-auto leading-relaxed">
                      Mã xác nhận 6 chữ số đã được gửi tới địa chỉ email:
                    </p>
                    <div className="mt-1.5 inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-100 border border-slate-200/80 text-xs font-semibold text-slate-800">
                      <span>{regEmail}</span>
                      <button
                        type="button"
                        onClick={() => {
                          setRegStep('form');
                          setErrorMessage(null);
                        }}
                        className="text-[11px] text-indigo-600 hover:text-indigo-700 underline cursor-pointer ml-1"
                      >
                        Đổi
                      </button>
                    </div>
                  </div>

                  {/* 6-Digit OTP Inputs */}
                  <div>
                    <label className="block text-[11px] font-bold text-slate-600 uppercase tracking-wider text-center mb-2.5">
                      Nhập mã 6 chữ số
                    </label>
                    <div className="flex items-center justify-center gap-2 sm:gap-2.5" onPaste={handleOtpPaste}>
                      {otpDigits.map((digit, index) => (
                        <input
                          key={index}
                          ref={(el) => { otpInputRefs.current[index] = el; }}
                          type="text"
                          inputMode="numeric"
                          maxLength={1}
                          value={digit}
                          onChange={(e) => handleOtpChange(index, e.target.value)}
                          onKeyDown={(e) => handleOtpKeyDown(index, e)}
                          className="w-11 h-13 sm:w-12 sm:h-14 text-center font-mono text-xl sm:text-2xl font-bold rounded-xl border border-slate-200 bg-slate-50/80 text-slate-900 focus:bg-white focus:outline-none focus:border-indigo-600 focus:ring-4 focus:ring-indigo-500/15 transition-all shadow-xs"
                        />
                      ))}
                    </div>
                  </div>

                  {/* Cooldown & Resend OTP */}
                  <div className="flex items-center justify-center text-xs">
                    {otpCooldown > 0 ? (
                      <span className="text-slate-500 flex items-center gap-1.5 font-medium">
                        <RotateCcw className="w-3.5 h-3.5 animate-spin text-slate-400" />
                        Gửi lại mã sau <strong className="font-mono text-indigo-600 font-bold">{otpCooldown}s</strong>
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleSendOtp()}
                        className="font-bold text-indigo-600 hover:text-indigo-700 flex items-center gap-1.5 transition cursor-pointer"
                      >
                        <RotateCcw className="w-3.5 h-3.5" />
                        <span>Gửi lại mã OTP qua email</span>
                      </button>
                    )}
                  </div>

                  {/* Action Buttons */}
                  <div className="space-y-2 pt-1">
                    <button
                      type="submit"
                      disabled={isLoading}
                      className="w-full py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 active:bg-indigo-800 text-white font-semibold text-xs sm:text-sm shadow-md shadow-indigo-500/25 hover:shadow-indigo-500/40 transition-all duration-150 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
                    >
                      {isLoading ? (
                        <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                      ) : (
                        <>
                          <CheckCircle2 className="w-4 h-4" />
                          <span>Xác Nhận & Hoàn Tất Đăng Ký</span>
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setRegStep('form');
                        setErrorMessage(null);
                      }}
                      className="w-full py-2 px-3 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-600 text-xs font-semibold flex items-center justify-center gap-1.5 transition cursor-pointer"
                    >
                      <ArrowLeft className="w-3.5 h-3.5" />
                      <span>Quay lại sửa thông tin</span>
                    </button>
                  </div>
                </form>
              )}

            </div>
          )}

        </div>

        {/* Footer command prompt hint */}
        <div className="mt-5 flex items-center justify-center gap-2 text-[11px] text-slate-500 font-mono">
          <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-700 shadow-2xs">ESC</span>
          <span>để quay lại</span>
        </div>

      </div>
    </div>
  );
};
