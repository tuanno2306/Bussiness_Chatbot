import React, { useState } from 'react';
import { LoginPage } from './components/LoginPage';
import { DashboardPage } from './components/DashboardPage';
import { CustomerPortalPage } from './components/CustomerPortalPage';
import { UserRole } from './types';

export interface AuthUser {
  email: string;
  fullName: string;
}

export const App: React.FC = () => {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [userRole, setUserRole] = useState<UserRole>('admin');
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);

  const handleLoginSuccess = (role: UserRole, user?: AuthUser) => {
    setUserRole(role);
    setCurrentUser(user || {
      email: role === 'customer' ? 'customer@example.com' : 'admin@enterprise.com',
      fullName: role === 'customer' ? 'Nguyễn Văn An' : 'System Administrator'
    });
    setIsAuthenticated(true);
  };

  const handleLogout = () => {
    setIsAuthenticated(false);
    setCurrentUser(null);
  };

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
