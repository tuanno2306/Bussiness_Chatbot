import React, { useEffect, useState } from 'react';
import { LoginPage } from './components/LoginPage';
import { DashboardPage } from './components/DashboardPage';
import { CustomerPortalPage } from './components/CustomerPortalPage';
import { UserRole } from './types';
import {
  AuthUser,
  clearAuthSession,
  loadAuthSession,
  saveAuthSession,
  UNAUTHORIZED_EVENT,
} from './utils/authStorage';
import { apiUrl } from './config/api';

export type { AuthUser };

const API_AUTH_ME = apiUrl('/api/v1/auth/me');

export const App: React.FC = () => {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isRestoringSession, setIsRestoringSession] = useState(true);
  const [userRole, setUserRole] = useState<UserRole>('customer');
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    const handleUnauthorized = () => {
      clearAuthSession();
      setIsAuthenticated(false);
      setCurrentUser(null);
    };
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);

    const restoreSession = async () => {
      const stored = loadAuthSession();
      if (!stored) {
        setIsRestoringSession(false);
        return;
      }

      try {
        const res = await fetch(API_AUTH_ME, {
          headers: { Authorization: `Bearer ${stored.accessToken}` },
        });
        if (res.ok) {
          const userData = await res.json();
          const role = (userData.role as UserRole) || stored.role;
          setUserRole(role);
          setCurrentUser({
            email: userData.email || stored.user.email,
            fullName: userData.full_name || stored.user.fullName,
          });
          setIsAuthenticated(true);
        } else {
          clearAuthSession();
        }
      } catch {
        // Nếu server tạm gián đoạn, vẫn giữ trạng thái đăng xuất sạch hoặc không chấp nhận token chưa xác thực
        clearAuthSession();
      } finally {
        setIsRestoringSession(false);
      }
    };

    restoreSession();
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, []);

  const handleLoginSuccess = (
    role: UserRole,
    user?: AuthUser,
    accessToken?: string,
    rememberMe = true
  ) => {
    const resolvedUser: AuthUser = user || {
      email: role === 'customer' ? 'customer@example.com' : 'admin@enterprise.com',
      fullName: role === 'customer' ? 'Khách hàng' : 'System Administrator',
    };
    if (accessToken) {
      saveAuthSession({ accessToken, role, user: resolvedUser }, rememberMe);
    }
    setUserRole(role);
    setCurrentUser(resolvedUser);
    setIsAuthenticated(true);
  };

  const handleLogout = () => {
    clearAuthSession();
    setIsAuthenticated(false);
    setCurrentUser(null);
  };

  if (isRestoringSession) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <div className="flex items-center gap-2.5 text-xs font-semibold text-slate-600">
          <div className="w-5 h-5 rounded-full border-2 border-indigo-200 border-t-indigo-600 animate-spin" />
          <span>Đang khôi phục phiên đăng nhập...</span>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }

  // Khách hàng bình thường -> chuyển tới Cổng Trò Chuyện & Hỗ Trợ Khách Hàng
  if (userRole === 'customer') {
    return (
      <CustomerPortalPage
        customerName={currentUser?.fullName}
        customerEmail={currentUser?.email}
        onLogout={handleLogout}
      />
    );
  }

  // Quản trị viên (Admin) hoặc Nhân viên Tư vấn -> chuyển tới Dashboard Quản Trị
  return (
    <DashboardPage
      userRole={userRole}
      userName={currentUser?.fullName}
      userEmail={currentUser?.email}
      onLogout={handleLogout}
    />
  );
};

export default App;
