import React from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from './hooks/useAuth';
import { AppLayout } from './layouts/AppLayout';
import { WelcomePage } from './pages/WelcomePage';
import { AuthPage } from './pages/AuthPage';
import { DashboardPage } from './pages/DashboardPage';
import { StudyRoomPage } from './modules/study-room/StudyRoomPage';
import { CodeLabPage } from './modules/codelab/CodeLabPage';
import { SkillMentorPage } from './modules/skill-mentor/SkillMentorPage';
import { ProjectEvaluatorPage } from './modules/project-evaluator/ProjectEvaluatorPage';
import { CareerLaunchpadPage } from './modules/career-launchpad/CareerLaunchpadPage';
import { PortfolioPage, PublicPortfolioPage } from './modules/portfolio/PortfolioPage';
import { AnalyticsPage } from './modules/analytics/AnalyticsPage';
import { PricingPage } from './pages/PricingPage';
import { SubscriptionPage } from './pages/SubscriptionPage';
import { AdminPage, HelpPage, NotificationsPage, SettingsPage } from './pages/SharedPages';

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { session, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F8FF] text-sm text-[#74748F]">
        Loading StudentOS AI...
      </div>
    );
  }
  if (!session) {
    return <Navigate to="/auth" replace />;
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<WelcomePage />} />
      <Route path="/auth" element={<AuthPage />} />
      <Route path="/p/:slug" element={<PublicPortfolioPage />} />
      <Route path="/plans" element={<div className="min-h-screen bg-[#F7F8FF] p-4 sm:p-8 max-w-6xl mx-auto"><PricingPage /></div>} />

      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/study-room" element={<StudyRoomPage />} />
        <Route path="/codelab" element={<CodeLabPage />} />
        <Route path="/skill-mentor" element={<SkillMentorPage />} />
        <Route path="/project-evaluator" element={<ProjectEvaluatorPage />} />
        <Route path="/career-launchpad" element={<CareerLaunchpadPage />} />
        <Route path="/portfolio" element={<PortfolioPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/subscription" element={<SubscriptionPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/help" element={<HelpPage />} />
        <Route path="/admin" element={<AdminPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
