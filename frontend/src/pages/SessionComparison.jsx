import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { ArrowUpRight, ArrowDownRight, Minus, AlertCircle } from 'lucide-react';

function Delta({ value, suffix = '%' }) {
  if (value === null || value === undefined) return <span style={{ color: 'var(--text-secondary)' }}>—</span>;
  const positive = value > 0;
  const flat = value === 0;
  const Icon = flat ? Minus : positive ? ArrowUpRight : ArrowDownRight;
  const color = flat ? 'var(--text-secondary)' : positive ? 'var(--secondary)' : '#f87171';
  return (
    <span className="flex items-center gap-4" style={{ color, fontSize: '0.82rem' }}>
      <Icon size={14} /> {positive ? '+' : ''}{value}{suffix}
    </span>
  );
}

export default function SessionComparison() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get('/api/sidekick/sessions');
        setData(res.data);
      } catch (err) {
        setError('Could not load your sessions.');
      }
      setLoading(false);
    };
    load();
  }, []);

  const sessions = data?.sessions || [];

  return (
    <SidekickShell
      title="Session comparison"
      subtitle="Each session is a real database record: activities, scores, weak areas, recommendations and memory changes."
    >
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading sessions…</p>}

      {data && (
        <>
          <div className="grid grid-cols-3" style={{ gap: '1.25rem', marginTop: '1rem' }}>
            <div className="glass-card" style={{ padding: '1.25rem' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>SESSIONS</span>
              <h2 style={{ margin: '0.3rem 0 0 0' }}>{sessions.length}</h2>
            </div>
            <div className="glass-card" style={{ padding: '1.25rem' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>QUIZ ATTEMPTS</span>
              <h2 style={{ margin: '0.3rem 0 0 0' }}>{data.total_quiz_attempts ?? 0}</h2>
            </div>
            <div className="glass-card" style={{ padding: '1.25rem' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>MEMORY ITEMS</span>
              <h2 style={{ margin: '0.3rem 0 0 0' }}>{data.memory_count ?? 0}</h2>
            </div>
          </div>

          {data.improvement && (
            <div className="glass-card" style={{ marginTop: '1.25rem', padding: '1.25rem', borderLeft: '4px solid var(--secondary)' }}>
              <strong style={{ fontSize: '0.95rem' }}>Learning across sessions</strong>
              <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', margin: '0.4rem 0 0 0' }}>
                {data.improvement.summary}
              </p>
            </div>
          )}

          {sessions.length === 0 && (
            <p style={{ color: 'var(--text-secondary)', marginTop: '1rem' }}>
              No sessions recorded yet — start chatting with your Sidekick to create session 1.
            </p>
          )}

          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem', marginTop: '1.5rem' }}>
            {sessions.map((s) => (
              <div key={s.id} className="glass-card" style={{ padding: '1.25rem' }}>
                <div className="flex justify-between items-center" style={{ flexWrap: 'wrap', gap: '0.5rem' }}>
                  <strong>
                    Session {s.session_number}
                    {s.is_open && <span style={{ color: 'var(--secondary)', fontSize: '0.75rem' }}> · active</span>}
                  </strong>
                  <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    {s.started_at ? new Date(s.started_at).toLocaleString() : ''}
                    {s.ended_at ? ` → ${new Date(s.ended_at).toLocaleTimeString()}` : ''}
                  </span>
                </div>

                <div className="grid grid-cols-3" style={{ gap: '0.75rem', marginTop: '0.75rem', fontSize: '0.82rem' }}>
                  <div>
                    <span style={{ color: 'var(--text-secondary)' }}>Goal</span>
                    <p style={{ margin: '0.15rem 0 0 0' }}>{s.goal_at_start || '—'}</p>
                  </div>
                  <div>
                    <span style={{ color: 'var(--text-secondary)' }}>Preferred difficulty</span>
                    <p style={{ margin: '0.15rem 0 0 0' }}>{s.difficulty_preference || '—'}</p>
                  </div>
                  <div>
                    <span style={{ color: 'var(--text-secondary)' }}>Activities</span>
                    <p style={{ margin: '0.15rem 0 0 0' }}>{s.activity_count ?? (s.activities || []).length}</p>
                  </div>
                </div>

                {(s.quiz_scores || []).length > 0 && (
                  <div style={{ marginTop: '0.75rem' }}>
                    <span style={{ color: 'var(--text-secondary)', fontSize: '0.78rem' }}>Quiz scores</span>
                    <div className="flex" style={{ gap: '0.4rem', flexWrap: 'wrap', marginTop: '0.25rem' }}>
                      {s.quiz_scores.map((q, i) => (
                        <span
                          key={`${s.id}-score-${i}`}
                          style={{
                            fontSize: '0.75rem',
                            padding: '0.2rem 0.5rem',
                            borderRadius: 999,
                            background: 'rgba(79,70,229,0.18)',
                            border: '1px solid var(--surface-border)',
                          }}
                        >
                          {q.subject} {q.accuracy_pct}%
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div className="grid" style={{ gridTemplateColumns: '1fr 1fr', gap: '0.75rem', marginTop: '0.75rem', fontSize: '0.8rem' }}>
                  <div>
                    <span style={{ color: 'var(--text-secondary)' }}>Weak areas at start</span>
                    <p style={{ margin: '0.15rem 0 0 0' }}>
                      {(s.weak_areas_start || []).length
                        ? s.weak_areas_start.map((w) => (typeof w === 'string' ? w : `${w.subject} ${w.topic} ${w.accuracy_pct}%`)).join(', ')
                        : 'none recorded'}
                    </p>
                  </div>
                  <div>
                    <span style={{ color: 'var(--text-secondary)' }}>Weak areas at end</span>
                    <p style={{ margin: '0.15rem 0 0 0' }}>
                      {(s.weak_areas_end || []).length
                        ? s.weak_areas_end.map((w) => (typeof w === 'string' ? w : `${w.subject} ${w.topic} ${w.accuracy_pct}%`)).join(', ')
                        : 'none recorded'}
                    </p>
                  </div>
                </div>

                {(s.memory_changes || []).length > 0 && (
                  <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', margin: '0.6rem 0 0 0' }}>
                    Memory changes: {(s.memory_changes || []).map((m) => (typeof m === 'string' ? m : m.content || m.type)).join(' · ')}
                  </p>
                )}

                {(s.recommendations || []).length > 0 && (
                  <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', margin: '0.35rem 0 0 0' }}>
                    Recommendation: {s.recommendations[s.recommendations.length - 1].reason
                      || `${s.recommendations[s.recommendations.length - 1].subject} ${s.recommendations[s.recommendations.length - 1].difficulty}`}
                  </p>
                )}

                {s.improvement !== null && s.improvement !== undefined && (
                  <div className="flex items-center justify-between" style={{ marginTop: '0.6rem' }}>
                    <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Change vs previous session</span>
                    <Delta value={s.improvement} />
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="flex" style={{ gap: '0.6rem', marginTop: '1.25rem', flexWrap: 'wrap' }}>
            <button onClick={() => navigate('/sidekick')} style={{ width: 'auto' }}>Continue with Sidekick</button>
            <button onClick={() => navigate('/quizzes')} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>
              Go to quizzes
            </button>
          </div>
        </>
      )}
    </SidekickShell>
  );
}
