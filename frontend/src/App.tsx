import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppStore } from './store';
import { APP_BASE, IS_BILLING_TEST } from './deployment';
import { authAPI } from './api';
import './i18n';
import './styles/global.css';

import Sidebar from './components/Sidebar';
import BottomNav from './components/BottomNav';
import Dashboard from './pages/Dashboard';
import Practice from './pages/Practice';
import CheckoutReturn from './pages/CheckoutReturn';
import Mistakes from './pages/Mistakes';
import Topics from './pages/Topics';
import Goals from './pages/Goals';
import Settings from './pages/Settings';
import SkillProgress from './pages/SkillProgress';
import { Login, Register } from './pages/Auth';
import { ForgotPassword, ResetPassword } from './pages/PasswordReset';

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const token = useAppStore((state) => state.token);
  
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  
  return <>{children}</>;
}

function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="app-layout">
      <Sidebar />
      <main className="main-content">
        {children}
      </main>
      <BottomNav />
    </div>
  );
}

export default function App() {
  const { i18n } = useTranslation();
  const { theme, language, token } = useAppStore();

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  useEffect(() => {
    i18n.changeLanguage(language);
  }, [language, i18n]);

  useEffect(() => {
    if (!token || useAppStore.getState().user) return;
    const controller = new AbortController();
    let inFlight = false;
    const hydrate = async () => {
      const current = useAppStore.getState();
      if (inFlight || controller.signal.aborted || current.token !== token || current.user) return;
      inFlight = true;
      try {
        const { data } = await authAPI.me(token, controller.signal);
        if (!controller.signal.aborted && useAppStore.getState().token === token) {
          useAppStore.getState().setAuth(token, data);
        }
      } catch {
        // A current-token 401 ends the session in the API client. A temporary
        // failure leaves the token in place and can be retried on focus.
      } finally {
        inFlight = false;
      }
    };
    void hydrate();
    window.addEventListener('focus', hydrate);
    return () => {
      window.removeEventListener('focus', hydrate);
      controller.abort();
    };
  }, [token]);

  return (
    <BrowserRouter basename={APP_BASE}>
      {IS_BILLING_TEST && (
        <p role="status" style={{ textAlign: 'center', fontWeight: 'bold' }}>
          Stripe sandbox only. Use a synthetic sign-in and a test card. No real charges.
        </p>
      )}
      <Routes>
        <Route path="/checkout/return" element={<CheckoutReturn />} />
        <Route path="/checkout/cancel" element={<CheckoutReturn />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        
        <Route path="/" element={IS_BILLING_TEST ? <Navigate to="/practice" replace /> :
          <ProtectedRoute>
            <AppLayout>
              <Dashboard />
            </AppLayout>
          </ProtectedRoute>
        } />
        
        <Route path="/practice" element={
          <ProtectedRoute>
            <AppLayout>
              <Practice />
            </AppLayout>
          </ProtectedRoute>
        } />
        
        <Route path="/mistakes" element={
          <ProtectedRoute>
            <AppLayout>
              <Mistakes />
            </AppLayout>
          </ProtectedRoute>
        } />
        
        <Route path="/topics" element={
          <ProtectedRoute>
            <AppLayout>
              <Topics />
            </AppLayout>
          </ProtectedRoute>
        } />
        
        <Route path="/goals" element={
          <ProtectedRoute>
            <AppLayout>
              <Goals />
            </AppLayout>
          </ProtectedRoute>
        } />
        
        <Route path="/progress/:skill" element={
          <ProtectedRoute>
            <AppLayout>
              <SkillProgress />
            </AppLayout>
          </ProtectedRoute>
        } />

        <Route path="/settings" element={
          <ProtectedRoute>
            <AppLayout>
              <Settings />
            </AppLayout>
          </ProtectedRoute>
        } />
        
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
