import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { Sparkles, Play, AlertCircle, TrendingUp } from 'lucide-react';

const DIFFICULTIES = ['auto', 'beginner', 'intermediate', 'advanced'];

export default function QuizDashboard() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [subjects, setSubjects] = useState([]);
  const [history, setHistory] = useState([]);
  const [inProgress, setInProgress] = useState([]);
  const [stats, setStats] = useState(null);
  const [weakAreas, setWeakAreas] = useState([]);
  const [topics, setTopics] = useState([]);
  const [recommendation, setRecommendation] = useState(null);
  const [selected, setSelected] = useState(params.get('subject') || 'Python');
  const [difficulty, setDifficulty] = useState('auto');
  const [count, setCount] = useState(10);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const [dash, quizzes] = await Promise.all([
        apiClient.get('/api/sidekick/dashboard'),
        apiClient.get('/api/sidekick/quizzes'),
      ]);
      setSubjects(dash.data.subjects || []);
      setWeakAreas(dash.data.weak_areas || []);
      setTopics(dash.data.topic_performance || []);
      setRecommendation(dash.data.recommendation || null);
      setHistory(quizzes.data.history || []);
      setInProgress(quizzes.data.in_progress || []);
      setStats(quizzes.data.stats || null);
      if (!params.get('subject') && dash.data.profile?.focus_subjects?.length) {
        setSelected(dash.data.profile.focus_subjects[0]);
      }
    } catch (err) {
      setError('Could not load your quiz dashboard.');
    }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const startQuiz = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post('/api/sidekick/quiz', {
        subject: selected,
        question_count: Number(count) || 10,
        difficulty: difficulty === 'auto' ? null : difficulty,
      });
      navigate(`/quiz/${res.data.quiz.id}`);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not generate that quiz.');
    }
    setBusy(false);
  };

  const startRecommended = async () => {
    if (!recommendation) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post(`/api/sidekick/recommendation/${recommendation.id}/accept`, {});
      navigate(`/quiz/${res.data.quiz.id}`);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not start the recommended quiz.');
    }
    setBusy(false);
  };

  const dismissRecommended = async () => {
    if (!recommendation) return;
    try {
      await apiClient.post(`/api/sidekick/recommendation/${recommendation.id}/dismiss`, {});
      setRecommendation(null);
    } catch (err) {
      setError('Could not dismiss that recommendation.');
    }
  };

  const selectedSubject = subjects.find((s) => s.name === selected);

  return (
    <SidekickShell title="Quiz dashboard" subtitle="Every recommendation below comes from your own stored results.">
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading…</p>}

      {!loading && (
        <>
          {recommendation && (
            <div className="glass-card" style={{ marginTop: '1rem', padding: '1.25rem', borderLeft: '4px solid var(--secondary)' }}>
              <div className="flex items-center gap-4" style={{ marginBottom: '0.5rem' }}>
                <Sparkles size={18} />
                <strong>Recommended next quiz</strong>
              </div>
              <p style={{ margin: '0 0 0.5rem 0' }}>{recommendation.reason}</p>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', margin: '0 0 0.75rem 0' }}>
                {recommendation.subject}
                {recommendation.topic ? ` · ${recommendation.topic}` : ''} · {recommendation.difficulty} · {recommendation.question_count} questions
              </p>
              <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
                <button onClick={startRecommended} disabled={busy} style={{ width: 'auto', background: 'var(--secondary)' }}>
                  Accept & start
                </button>
                <button
                  onClick={() => { setSelected(recommendation.subject); setDifficulty(recommendation.difficulty); setCount(recommendation.question_count); }}
                  style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}
                >
                  Modify
                </button>
                <button onClick={dismissRecommended} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>
                  Not now
                </button>
              </div>
            </div>
          )}

          <div className="grid grid-cols-3" style={{ gap: '1.25rem', marginTop: '1.25rem' }}>
            <div className="glass-card" style={{ padding: '1.25rem' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>QUIZZES TAKEN</span>
              <h2 style={{ margin: '0.3rem 0 0 0' }}>{stats?.quizzes_taken ?? 0}</h2>
            </div>
            <div className="glass-card" style={{ padding: '1.25rem' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>AVERAGE ACCURACY</span>
              <h2 style={{ margin: '0.3rem 0 0 0' }}>{stats?.average_accuracy_pct ?? 0}%</h2>
            </div>
            <div className="glass-card" style={{ padding: '1.25rem' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>WEAK TOPICS</span>
              <h2 style={{ margin: '0.3rem 0 0 0' }}>{stats?.weak_topic_count ?? weakAreas.length}</h2>
            </div>
          </div>

          <div className="grid" style={{ gridTemplateColumns: '2fr 3fr', gap: '1.5rem', marginTop: '1.5rem' }}>
            <div className="glass-card">
              <h3 style={{ marginTop: 0 }}>Start a quiz</h3>
              <label>Subject</label>
              <select value={selected} onChange={(e) => setSelected(e.target.value)}>
                {subjects.map((s) => (
                  <option key={s.name} value={s.name}>{s.name}</option>
                ))}
              </select>

              <label>Difficulty</label>
              <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                {DIFFICULTIES.map((d) => (
                  <option key={d} value={d}>{d === 'auto' ? 'Adaptive (from my results)' : d}</option>
                ))}
              </select>

              <label>Questions</label>
              <input type="number" min="3" max="20" value={count} onChange={(e) => setCount(e.target.value)} />

              {selectedSubject && (
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.82rem', marginTop: 0 }}>
                  {selectedSubject.questions_available} questions available
                  {selectedSubject.accuracy_pct !== null ? ` · your accuracy ${selectedSubject.accuracy_pct}%` : ' · not attempted yet'}
                </p>
              )}

              <button onClick={startQuiz} disabled={busy} className="flex items-center justify-between">
                {busy ? 'Preparing…' : 'Generate quiz'} <Play size={16} />
              </button>

              {inProgress.length > 0 && (
                <div style={{ marginTop: '1rem' }}>
                  <strong style={{ fontSize: '0.85rem' }}>Unfinished</strong>
                  <ul style={{ paddingLeft: '1rem', fontSize: '0.85rem' }}>
                    {inProgress.map((q) => (
                      <li key={q.id}>
                        <button
                          onClick={() => navigate(`/quiz/${q.id}`)}
                          style={{ width: 'auto', background: 'transparent', color: 'var(--primary)', padding: 0, border: 'none' }}
                        >
                          {q.subject} · {q.question_count} questions
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <div className="glass-card" style={{ padding: '1.25rem' }}>
                <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Weak areas</h3>
                {weakAreas.length === 0 ? (
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>No weak topic identified yet — more attempts needed.</p>
                ) : (
                  weakAreas.slice(0, 6).map((w) => (
                    <div key={`${w.subject}-${w.topic}`} style={{ marginBottom: '0.6rem' }}>
                      <div className="flex justify-between" style={{ fontSize: '0.82rem' }}>
                        <span>{w.subject} · {w.topic}</span>
                        <span style={{ color: '#f87171' }}>{w.accuracy_pct}%</span>
                      </div>
                      <div style={{ height: 6, background: 'rgba(255,255,255,0.1)', borderRadius: 999, marginTop: 4 }}>
                        <div style={{ width: `${Math.max(3, w.accuracy_pct)}%`, height: '100%', background: '#f87171', borderRadius: 999 }} />
                      </div>
                    </div>
                  ))
                )}
              </div>

              <div className="glass-card" style={{ padding: '1.25rem' }}>
                <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Topic-wise accuracy</h3>
                {topics.length === 0 ? (
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>Take a quiz to build topic-level data.</p>
                ) : (
                  <div style={{ maxHeight: 240, overflowY: 'auto' }}>
                    {topics.map((t) => (
                      <div key={`${t.subject}-${t.topic}`} style={{ marginBottom: '0.5rem' }}>
                        <div className="flex justify-between" style={{ fontSize: '0.78rem' }}>
                          <span>{t.topic} <span style={{ color: 'var(--text-secondary)' }}>({t.subject})</span></span>
                          <span>{t.accuracy_pct}%</span>
                        </div>
                        <div style={{ height: 5, background: 'rgba(255,255,255,0.1)', borderRadius: 999, marginTop: 3 }}>
                          <div style={{ width: `${Math.max(3, t.accuracy_pct)}%`, height: '100%', background: t.accuracy_pct >= 60 ? 'var(--secondary)' : '#f59e0b', borderRadius: 999 }} />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="glass-card" style={{ marginTop: '1.5rem' }}>
            <h3 style={{ marginTop: 0 }}>Quiz history</h3>
            {history.length === 0 ? (
              <p style={{ color: 'var(--text-secondary)' }}>No submitted quizzes yet.</p>
            ) : (
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                <thead>
                  <tr style={{ color: 'var(--text-secondary)', textAlign: 'left' }}>
                    <th style={{ padding: '0.4rem' }}>Subject</th>
                    <th style={{ padding: '0.4rem' }}>Difficulty</th>
                    <th style={{ padding: '0.4rem' }}>Score</th>
                    <th style={{ padding: '0.4rem' }}>Accuracy</th>
                    <th style={{ padding: '0.4rem' }}>When</th>
                    <th style={{ padding: '0.4rem' }} />
                  </tr>
                </thead>
                <tbody>
                  {history.map((h) => (
                    <tr key={h.id} style={{ borderTop: '1px solid var(--surface-border)' }}>
                      <td style={{ padding: '0.4rem' }}>{h.subject}</td>
                      <td style={{ padding: '0.4rem' }}>{h.difficulty}</td>
                      <td style={{ padding: '0.4rem' }}>{h.score}/{h.max_score}</td>
                      <td style={{ padding: '0.4rem', color: h.accuracy_pct >= 60 ? 'var(--secondary)' : '#f59e0b' }}>{h.accuracy_pct}%</td>
                      <td style={{ padding: '0.4rem', color: 'var(--text-secondary)' }}>
                        {h.submitted_at ? new Date(h.submitted_at).toLocaleString() : '—'}
                      </td>
                      <td style={{ padding: '0.4rem' }}>
                        <button
                          onClick={() => navigate(`/quiz/${h.id}/result`)}
                          style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', fontSize: '0.78rem', padding: '0.25rem 0.5rem' }}
                        >
                          Review
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.78rem', display: 'flex', alignItems: 'center', gap: 6, marginBottom: 0 }}>
              <TrendingUp size={14} /> Difficulty is raised or lowered from topic-level accuracy, never from a single answer.
            </p>
          </div>
        </>
      )}
    </SidekickShell>
  );
}
