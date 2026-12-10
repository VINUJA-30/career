import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import { 
  BarChart3, 
  History, 
  FileText, 
  Zap, 
  TrendingUp, 
  AlertCircle,
  LogOut,
  ChevronRight,
  Globe,
  Sparkles
} from 'lucide-react';
import { useTranslation } from '../context/LanguageContext';

export default function Dashboard() {
  const navigate = useNavigate();
  const { lang, t, changeLanguage } = useTranslation();
  const userName = localStorage.getItem('user_name') || 'Candidate';
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchStats = async () => {
      try {
        const res = await apiClient.get('/api/analytics/summary');
        setStats(res.data);
      } catch (err) {
        console.error(err);
      }
      setLoading(false);
    };
    fetchStats();
  }, []);

  const handleLogout = () => {
    localStorage.clear();
    navigate('/');
  };

  return (
    <div className="container" style={{ maxWidth: '1200px' }}>
      <header className="flex justify-between items-center mb-4" style={{ padding: '1.5rem 0', borderBottom: '1px solid var(--surface-border)' }}>
        <div>
          <h1 className="text-gradient" style={{ margin: 0, fontSize: '2rem' }}>Career Connect</h1>
          <p style={{ color: 'var(--text-secondary)', margin: '0.2rem 0 0 0' }}>{t('welcome_back')}, {userName}</p>
        </div>
        <div className="flex gap-4 items-center">
          {/* Language Selector */}
          <div className="flex items-center gap-2 mr-4" style={{ background: 'var(--surface)', padding: '0.4rem 0.8rem', borderRadius: '8px', border: '1px solid var(--surface-border)' }}>
            <Globe size={16} />
            <select 
              value={lang} 
              onChange={(e) => changeLanguage(e.target.value)}
              style={{ background: 'transparent', border: 'none', color: 'var(--text-primary)', fontSize: '0.85rem', padding: '0', cursor: 'pointer' }}
            >
              <option value="en">English</option>
              <option value="hi">हिन्दी (Hindi)</option>
            </select>
          </div>

          <button onClick={() => navigate('/sidekick')} style={{ width: 'auto', background: 'var(--primary)', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Sparkles size={18} /> Sidekick
          </button>
          <button onClick={() => navigate('/analytics')} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <BarChart3 size={18} /> {t('analytics')}
          </button>
          <button onClick={() => navigate('/history')} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <History size={18} /> {t('history')}
          </button>
          <button onClick={handleLogout} style={{ width: 'auto', background: '#334155', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <LogOut size={18} /> {t('logout')}
          </button>
        </div>
      </header>

      {/* Stats Summary Section */}
      <div className="grid grid-cols-3 mt-4" style={{ gap: '1.5rem' }}>
        <div className="glass-card" style={{ padding: '1.5rem', borderLeft: '4px solid #3b82f6' }}>
          <div className="flex items-center gap-4 text-blue-400 mb-2">
            <BarChart3 size={20} />
            <span style={{ fontWeight: 600, textTransform: 'uppercase', fontSize: '0.8rem', letterSpacing: '1px' }}>{t('total_interviews')}</span>
          </div>
          <h2 style={{ margin: 0, fontSize: '2.5rem' }}>{stats?.total_interviews || 0}</h2>
        </div>

        <div className="glass-card" style={{ padding: '1.5rem', borderLeft: '4px solid #10b981' }}>
          <div className="flex items-center gap-4 text-green-400 mb-2">
            <TrendingUp size={20} />
            <span style={{ fontWeight: 600, textTransform: 'uppercase', fontSize: '0.8rem', letterSpacing: '1px' }}>{t('avg_score')}</span>
          </div>
          <h2 style={{ margin: 0, fontSize: '2.5rem' }}>{stats?.latest_score ? (stats.latest_score).toFixed(1) : '0.0'}<small style={{ fontSize: '1rem', color: 'var(--text-secondary)' }}>/10</small></h2>
        </div>

        <div className="glass-card" style={{ padding: '1.5rem', borderLeft: '4px solid #f59e0b' }}>
          <div className="flex items-center gap-4 text-yellow-400 mb-2">
            <AlertCircle size={20} />
            <span style={{ fontWeight: 600, textTransform: 'uppercase', fontSize: '0.8rem', letterSpacing: '1px' }}>{t('weak_areas')}</span>
          </div>
          <div className="flex" style={{ flexWrap: 'wrap', gap: '0.5rem', marginTop: '0.5rem' }}>
            {stats?.weak_areas?.length > 0 ? stats.weak_areas.slice(0, 3).map(area => (
              <span key={area} style={{ background: 'rgba(239, 68, 68, 0.1)', color: '#f87171', padding: '0.2rem 0.6rem', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 500 }}>
                {area}
              </span>
            )) : <span style={{ color: 'var(--text-secondary)', fontStyle: 'italic' }}>{t('no_data')}</span>}
          </div>
        </div>
      </div>

      {/* Sidekick entry point */}
      <div className="glass-card" style={{ marginTop: '2rem', padding: '1.5rem', borderLeft: '4px solid var(--primary)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '1.5rem', flexWrap: 'wrap' }}>
        <div style={{ maxWidth: '640px' }}>
          <h2 style={{ margin: '0 0 0.4rem 0', fontSize: '1.3rem', display: 'flex', alignItems: 'center', gap: '10px' }}>
            <Sparkles size={20} /> AI Sidekick
          </h2>
          <p style={{ color: 'var(--text-secondary)', margin: 0, lineHeight: 1.6, fontSize: '0.95rem' }}>
            Tell the Sidekick your goal and it asks what it needs, builds a personalised plan, runs adaptive quizzes,
            remembers your weak topics and adjusts the next activity from your real results.
          </p>
        </div>
        <div className="flex" style={{ gap: '0.6rem', flexWrap: 'wrap' }}>
          <button onClick={() => navigate('/sidekick')} style={{ width: 'auto' }}>Open chat</button>
          <button onClick={() => navigate('/quizzes')} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>Quizzes</button>
          <button onClick={() => navigate('/plan')} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>My plan</button>
        </div>
      </div>

      {/* Mode Selection */}
      <div style={{ marginTop: '4rem' }}>
        <h2 style={{ fontSize: '1.5rem', marginBottom: '2rem', display: 'flex', alignItems: 'center', gap: '12px' }}>
          {t('start_simulation')}
        </h2>
        <div className="grid grid-cols-2" style={{ gap: '2rem' }}>
          
          <div className="glass-card" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem', transition: 'all 0.3s ease' }}>
            <div style={{ background: 'rgba(79, 70, 229, 0.1)', color: 'var(--primary)', width: '48px', height: '48px', borderRadius: '12px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <FileText size={24} />
            </div>
            <div>
              <h3 style={{ margin: '0 0 0.5rem 0', fontSize: '1.3rem' }}>{t('resume_mode')}</h3>
              <p style={{ color: 'var(--text-secondary)', lineHeight: '1.6', fontSize: '0.95rem' }}>
                {t('resume_desc')}
              </p>
            </div>
            <button 
              className="flex items-center justify-between" 
              onClick={() => navigate('/interview/setup?mode=resume')}
              style={{ width: '100%', padding: '1rem 1.5rem' }}
            >
              {t('start_personalized')} <ChevronRight size={18} />
            </button>
          </div>

          <div className="glass-card" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem', transition: 'all 0.3s ease' }}>
            <div style={{ background: 'rgba(16, 185, 129, 0.1)', color: 'var(--secondary)', width: '48px', height: '48px', borderRadius: '12px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Zap size={24} />
            </div>
            <div>
              <h3 style={{ margin: '0 0 0.5rem 0', fontSize: '1.3rem' }}>{t('general_mode')}</h3>
              <p style={{ color: 'var(--text-secondary)', lineHeight: '1.6', fontSize: '0.95rem' }}>
                {t('general_desc')}
              </p>
            </div>
            <button 
              className="flex items-center justify-between" 
              onClick={() => navigate('/interview/setup?mode=general')}
              style={{ width: '100%', background: 'var(--secondary)', padding: '1rem 1.5rem', borderColor: 'transparent' }}
            >
              {t('configure_general')} <ChevronRight size={18} />
            </button>
          </div>

        </div>
      </div>
    </div>
  );
}
