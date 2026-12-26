import React from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  Bell,
  BookOpen,
  Briefcase,
  Code2,
  Compass,
  CreditCard,
  FolderGit2,
  Globe,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Moon,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  User,
} from 'lucide-react';
import { useAuth } from '../hooks/useAuth';
import { OllieAssistantPanel, OllieAvatar, OllieGuidedTour } from '../components/ollie/OllieMascot';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/study-room', label: 'AI Study Room', icon: BookOpen },
  { to: '/codelab', label: 'CodeLab', icon: Code2 },
  { to: '/skill-mentor', label: 'AI Skill Mentor', icon: Compass },
  { to: '/project-evaluator', label: 'Project Evaluator', icon: FolderGit2 },
  { to: '/career-launchpad', label: 'Career Launchpad', icon: Briefcase },
  { to: '/portfolio', label: 'My Portfolio', icon: Globe },
  { to: '/analytics', label: 'Growth Analytics', icon: BarChart3 },
  { to: '/pricing', label: 'Plans & Pricing', icon: Sparkles },
  { to: '/subscription', label: 'Subscription', icon: CreditCard },
  { to: '/notifications', label: 'Notifications', icon: Bell },
  { to: '/settings', label: 'Settings', icon: Settings },
  { to: '/help', label: 'Help & Guide', icon: HelpCircle },
];

const MOBILE_TABS = [
  { to: '/dashboard', label: 'Home', icon: LayoutDashboard },
  { to: '/study-room', label: 'Study', icon: BookOpen },
  { to: '/codelab', label: 'Code', icon: Code2 },
  { to: '/career-launchpad', label: 'Career', icon: Briefcase },
  { to: '/settings', label: 'Profile', icon: User },
];

export function AppLayout() {
  const { profile, theme, toggleTheme, language, setLanguage, signOut, preferences, completeTour } = useAuth();
  const navigate = useNavigate();
  const [tourOpen, setTourOpen] = React.useState(false);

  React.useEffect(() => {
    const doneLocal = localStorage.getItem('ollie_tour_completed') === 'true';
    if (profile && !preferences.ollie_tour_completed && !doneLocal) {
      setTourOpen(true);
    }
  }, [profile, preferences.ollie_tour_completed]);

  const handleCloseTour = async () => {
    setTourOpen(false);
    await completeTour();
  };

  const handleSignOut = async () => {
    await signOut();
    navigate('/auth');
  };

  return (
    <div className="min-h-screen bg-[#F7F8FF] text-[#202044] dark:bg-[#0f102b] dark:text-[#eef0ff] flex">
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex md:w-64 md:flex-col bg-[#17164B] text-white shrink-0 border-r border-white/10 no-print">
        <Link to="/dashboard" className="flex items-center gap-3 px-5 py-5 border-b border-white/10">
          <OllieAvatar size={42} />
          <div>
            <p className="text-base font-extrabold tracking-tight leading-none">
              StudentOS <span className="text-[#25D8F2]">AI</span>
            </p>
            <p className="text-[11px] text-[#DCEBFF]/80 mt-1">Study Buddy: Ollie</p>
          </div>
        </Link>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? 'bg-[#6546D8] text-white shadow-sm'
                    : 'text-[#DCEBFF]/80 hover:bg-white/10 hover:text-white'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}

          {profile?.role === 'admin' && (
            <NavLink
              to="/admin"
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive ? 'bg-[#FFC247] text-[#17164B]' : 'text-[#FFC247] hover:bg-white/10'
                }`
              }
            >
              <ShieldCheck className="h-4 w-4 shrink-0" />
              <span>Admin Panel</span>
            </NavLink>
          )}
        </nav>

        <div className="p-4 border-t border-white/10 space-y-2">
          <div className="flex items-center gap-2.5 px-2">
            <div className="h-8 w-8 rounded-full bg-[#34218A] flex items-center justify-center text-xs font-bold text-[#FFC247]">
              {(profile?.full_name || 'S')[0].toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold truncate">{profile?.full_name || 'Student'}</p>
              <p className="text-[11px] text-[#DCEBFF]/60 truncate">{profile?.email || ''}</p>
            </div>
          </div>
          <button
            onClick={handleSignOut}
            className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-[#DCEBFF]/80 hover:bg-white/10 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[#e6e4fa] bg-white/90 px-4 sm:px-6 backdrop-blur dark:border-[#2b2d63] dark:bg-[#17183c]/90 no-print">
          <div className="flex items-center gap-2.5 md:hidden">
            <OllieAvatar size={34} />
            <span className="font-extrabold text-[#17164B] dark:text-white text-sm">
              StudentOS <span className="text-[#6546D8] dark:text-[#25D8F2]">AI</span>
            </span>
          </div>

          <div className="hidden md:flex items-center gap-2 text-xs text-[#74748F] dark:text-[#b4b8e6]">
            <span>Learn smarter. Practise better. Build your future.</span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setLanguage(language === 'en' ? 'ta' : 'en')}
              className="rounded-xl border border-[#e0dcff] px-2.5 py-1.5 text-xs font-semibold text-[#34218A] hover:bg-[#EAE6FF] dark:border-[#343875] dark:text-[#25D8F2]"
              title="Switch English / Tamil preference"
            >
              {language === 'en' ? 'EN / தமிழ்' : 'தமிழ் / EN'}
            </button>
            <button
              onClick={toggleTheme}
              aria-label="Toggle dark mode"
              className="rounded-xl border border-[#e0dcff] p-2 text-[#17164B] hover:bg-[#EAE6FF] dark:border-[#343875] dark:text-[#FFC247]"
            >
              {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>
            <Link
              to="/notifications"
              aria-label="Notifications"
              className="rounded-xl border border-[#e0dcff] p-2 text-[#17164B] hover:bg-[#EAE6FF] dark:border-[#343875] dark:text-white"
            >
              <Bell className="h-4 w-4" />
            </Link>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 pb-24 md:pb-8 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav className="fixed bottom-0 inset-x-0 z-30 flex md:hidden border-t border-[#e6e4fa] bg-white dark:border-[#2b2d63] dark:bg-[#17183c] no-print">
        {MOBILE_TABS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex-1 flex flex-col items-center justify-center py-2.5 text-[11px] font-medium ${
                isActive ? 'text-[#34218A] dark:text-[#25D8F2]' : 'text-[#74748F]'
              }`
            }
          >
            <Icon className="h-5 w-5 mb-0.5" />
            {label}
          </NavLink>
        ))}
      </nav>

      <OllieAssistantPanel />
      <OllieGuidedTour open={tourOpen} onClose={handleCloseTour} />
    </div>
  );
}
