import React from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { Bot, CalendarCheck, ListChecks, LineChart, UserCog, Mic, BarChart3, LogOut, Layers } from 'lucide-react';

const NAV = [
  { path: '/sidekick', label: 'Sidekick', icon: Bot },
  { path: '/plan', label: 'Plan', icon: CalendarCheck },
  { path: '/quizzes', label: 'Quizzes', icon: ListChecks },
  { path: '/rounds', label: 'Rounds', icon: Layers },
  { path: '/sessions', label: 'Progress', icon: LineChart },
  { path: '/profile', label: 'Memory', icon: UserCog },
  { path: '/dashboard', label: 'Interviews', icon: Mic },
  { path: '/analytics', label: 'Analytics', icon: BarChart3 },
];

export default function SidekickShell({ title, subtitle, children, actions }) {
  const navigate = useNavigate();
  const location = useLocation();
  const userName = localStorage.getItem('user_name') || 'Candidate';

  const logout = () => {
    localStorage.clear();
    navigate('/');
  };

  return (
    <div className="container" style={{ maxWidth: '1200px' }}>
      <header style={{ padding: '1.5rem 0', borderBottom: '1px solid var(--surface-border)' }}>
        <div className="flex justify-between items-center" style={{ flexWrap: 'wrap', gap: '1rem' }}>
          <div>
            <h1 className="text-gradient" style={{ margin: 0, fontSize: '1.9rem' }}>Career Connect</h1>
            <p style={{ color: 'var(--text-secondary)', margin: '0.2rem 0 0 0' }}>
              {title} · {userName}
            </p>
          </div>
          <div className="flex items-center" style={{ gap: '0.6rem', flexWrap: 'wrap' }}>
            {actions}
            <button
              onClick={logout}
              style={{ width: 'auto', background: '#334155', display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <LogOut size={16} /> Logout
            </button>
          </div>
        </div>

        <nav className="flex" style={{ gap: '0.4rem', marginTop: '1rem', flexWrap: 'wrap' }}>
          {NAV.map(({ path, label, icon: Icon }) => {
            const active = location.pathname === path;
            return (
              <button
                key={path}
                onClick={() => navigate(path)}
                style={{
                  width: 'auto',
                  padding: '0.45rem 0.9rem',
                  fontSize: '0.85rem',
                  background: active ? 'var(--primary)' : 'transparent',
                  border: '1px solid var(--surface-border)',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                }}
              >
                <Icon size={15} /> {label}
              </button>
            );
          })}
        </nav>
      </header>

      {subtitle && (
        <p style={{ color: 'var(--text-secondary)', marginTop: '1.25rem' }}>{subtitle}</p>
      )}

      <main style={{ paddingBottom: '3rem' }}>{children}</main>
    </div>
  );
}
