import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { CheckCircle2, Circle, Clock, RefreshCw, AlertCircle } from 'lucide-react';

const STATUS_LABEL = {
  pending: 'To do',
  in_progress: 'In progress',
  completed: 'Completed',
  skipped: 'Skipped',
};

export default function PrepPlan() {
  const navigate = useNavigate();
  const [plan, setPlan] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [missing, setMissing] = useState([]);

  const load = async () => {
    try {
      const res = await apiClient.get('/api/sidekick/plan');
      setPlan(res.data.plan || null);
    } catch (err) {
      setError('Could not load your plan.');
    }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const generate = async () => {
    setBusy(true);
    setError('');
    setMissing([]);
    try {
      const res = await apiClient.post('/api/sidekick/plan', {});
      setPlan(res.data.plan || null);
    } catch (err) {
      const data = err.response?.data || {};
      setError(data.error || 'Could not build a plan yet.');
      setMissing(data.missing || []);
    }
    setBusy(false);
  };

  const setStatus = async (task, status) => {
    try {
      const res = await apiClient.patch(`/api/sidekick/plan/tasks/${task.id}`, { status });
      setPlan(res.data.plan || res.data);
    } catch (err) {
      setError('Could not update that task.');
    }
  };

  const tasks = plan?.tasks || [];
  const done = tasks.filter((t) => t.status === 'completed').length;
  const pct = tasks.length ? Math.round((done / tasks.length) * 100) : 0;

  return (
    <SidekickShell
      title="Preparation plan"
      subtitle="Built from your stored goal, level, time budget and weak areas. Adjust it as you go."
      actions={
        <button
          onClick={generate}
          disabled={busy}
          style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', display: 'flex', alignItems: 'center', gap: '6px' }}
        >
          <RefreshCw size={16} /> {plan ? 'Rebuild plan' : 'Create plan'}
        </button>
      }
    >
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {missing.length > 0 && (
        <p style={{ color: 'var(--text-secondary)' }}>
          The Sidekick needs: {missing.join(', ')}. <button onClick={() => navigate('/sidekick')} style={{ width: 'auto', display: 'inline', padding: '0 0.4rem', background: 'transparent', color: 'var(--primary)' }}>Answer in chat</button>
        </p>
      )}

      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading your plan…</p>}

      {!loading && !plan && (
        <div className="glass-card" style={{ marginTop: '1rem' }}>
          <h3 style={{ marginTop: 0 }}>No plan yet</h3>
          <p style={{ color: 'var(--text-secondary)' }}>
            Tell the Sidekick your goal in chat first — it asks what it needs, then builds a day-by-day plan.
          </p>
          <button onClick={() => navigate('/sidekick')}>Talk to the Sidekick</button>
        </div>
      )}

      {plan && (
        <>
          <div className="glass-card" style={{ marginTop: '1rem', padding: '1.25rem' }}>
            <div className="flex justify-between items-center" style={{ gap: '1rem', flexWrap: 'wrap' }}>
              <div>
                <h3 style={{ margin: 0 }}>{plan.title || 'Your preparation plan'}</h3>
                <p style={{ color: 'var(--text-secondary)', margin: '0.3rem 0 0 0', fontSize: '0.85rem' }}>
                  {plan.goal || 'Goal not set'} · {tasks.length} tasks · {plan.reason ? `built ${plan.reason.replace(/_/g, ' ')}` : 'adaptive'}
                </p>
              </div>
              <div style={{ minWidth: 180 }}>
                <div className="flex justify-between" style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                  <span>{done}/{tasks.length} done</span><span>{pct}%</span>
                </div>
                <div style={{ height: 8, background: 'rgba(255,255,255,0.1)', borderRadius: 999, marginTop: 6 }}>
                  <div style={{ width: `${pct}%`, height: '100%', background: 'var(--secondary)', borderRadius: 999 }} />
                </div>
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', marginTop: '1rem' }}>
            {tasks.map((task) => (
              <div
                key={task.id}
                className="glass-card"
                style={{ padding: '1rem 1.25rem', display: 'flex', gap: '0.9rem', alignItems: 'flex-start' }}
              >
                <button
                  onClick={() => setStatus(task, task.status === 'completed' ? 'pending' : 'completed')}
                  style={{ width: 'auto', background: 'transparent', border: 'none', padding: 0, color: task.status === 'completed' ? 'var(--secondary)' : 'var(--text-secondary)' }}
                  aria-label={`Toggle ${task.title}`}
                >
                  {task.status === 'completed' ? <CheckCircle2 size={20} /> : <Circle size={20} />}
                </button>
                <div style={{ flex: 1 }}>
                  <div className="flex justify-between items-center" style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
                    <strong style={{ fontSize: '0.95rem' }}>
                      Day {task.day_number ?? '—'} · {task.title}
                    </strong>
                    <span style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 4 }}>
                      <Clock size={12} /> {task.estimated_minutes || 30} min · {STATUS_LABEL[task.status] || task.status}
                    </span>
                  </div>
                  {task.description && (
                    <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', margin: '0.35rem 0' }}>{task.description}</p>
                  )}
                  <div className="flex" style={{ gap: '0.4rem', flexWrap: 'wrap', marginTop: '0.35rem' }}>
                    {(task.topics || []).map((t) => (
                      <span key={t} style={{ fontSize: '0.7rem', padding: '0.15rem 0.5rem', borderRadius: 999, background: 'rgba(79,70,229,0.18)' }}>{t}</span>
                    ))}
                  </div>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem', minWidth: 120 }}>
                  {task.activity_type === 'quiz' && (
                    <button
                      onClick={() => navigate(`/quizzes?subject=${encodeURIComponent((task.topics || [])[0] || plan.subject || 'Python')}`)}
                      style={{ width: 'auto', fontSize: '0.78rem', padding: '0.35rem 0.6rem' }}
                    >
                      Start quiz
                    </button>
                  )}
                  {task.activity_type === 'interview' && (
                    <button
                      onClick={() => navigate('/interview/setup?mode=general')}
                      style={{ width: 'auto', fontSize: '0.78rem', padding: '0.35rem 0.6rem', background: 'var(--secondary)' }}
                    >
                      Mock interview
                    </button>
                  )}
                  <select
                    value={task.status}
                    onChange={(e) => setStatus(task, e.target.value)}
                    style={{ margin: 0, fontSize: '0.78rem', padding: '0.35rem 0.5rem' }}
                    aria-label={`Status for ${task.title}`}
                  >
                    {Object.entries(STATUS_LABEL).map(([value, label]) => (
                      <option key={value} value={value}>{label}</option>
                    ))}
                  </select>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </SidekickShell>
  );
}
