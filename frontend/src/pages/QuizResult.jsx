import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { CheckCircle2, XCircle, Sparkles, AlertCircle, TrendingUp } from 'lucide-react';

export default function QuizResult() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get(`/api/sidekick/quiz/${id}/result`);
        setResult(res.data);
      } catch (err) {
        setError(err.response?.data?.error || 'Result not available yet.');
      }
      setLoading(false);
    };
    load();
  }, [id]);

  const startRecommended = async () => {
    const rec = result?.recommendation;
    if (!rec) return;
    setBusy(true);
    try {
      const res = await apiClient.post(`/api/sidekick/recommendation/${rec.id}/accept`, {});
      navigate(`/quiz/${res.data.quiz.id}`);
    } catch (err) {
      setError('Could not start the recommended quiz.');
      setBusy(false);
    }
  };

  return (
    <SidekickShell title="Quiz result" subtitle="Topic-level analysis, explanations and the next recommended step.">
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading result…</p>}

      {result && (
        <>
          <div className="grid grid-cols-3" style={{ gap: '1.25rem', marginTop: '1rem' }}>
            <div className="glass-card" style={{ padding: '1.25rem', borderLeft: '4px solid #3b82f6' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>SCORE</span>
              <h2 style={{ margin: '0.3rem 0 0 0' }}>
                {result.score}/{result.max_score}
                <small style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}> · {result.accuracy_pct}%</small>
              </h2>
            </div>
            <div className="glass-card" style={{ padding: '1.25rem', borderLeft: '4px solid #10b981' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>CORRECT</span>
              <h2 style={{ margin: '0.3rem 0 0 0' }}>{result.correct_count}/{result.total_questions}</h2>
            </div>
            <div className="glass-card" style={{ padding: '1.25rem', borderLeft: '4px solid #f59e0b' }}>
              <span style={{ fontSize: '0.75rem', letterSpacing: 1, color: 'var(--text-secondary)' }}>SUBJECT</span>
              <h2 style={{ margin: '0.3rem 0 0 0', fontSize: '1.4rem' }}>{result.subject}</h2>
            </div>
          </div>

          <div className="grid" style={{ gridTemplateColumns: '3fr 2fr', gap: '1.5rem', marginTop: '1.5rem' }}>
            <div className="glass-card" style={{ padding: '1.25rem' }}>
              <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Topic-wise analysis</h3>
              {(result.topic_analysis || []).map((t) => (
                <div key={t.topic} style={{ marginBottom: '0.7rem' }}>
                  <div className="flex justify-between" style={{ fontSize: '0.85rem' }}>
                    <span>{t.topic}</span>
                    <span style={{ color: t.accuracy_pct >= 60 ? 'var(--secondary)' : '#f87171' }}>
                      {t.correct}/{t.total} · {t.accuracy_pct}%
                    </span>
                  </div>
                  <div style={{ height: 6, background: 'rgba(255,255,255,0.1)', borderRadius: 999, marginTop: 4 }}>
                    <div
                      style={{
                        width: `${Math.max(3, t.accuracy_pct)}%`,
                        height: '100%',
                        borderRadius: 999,
                        background: t.accuracy_pct >= 60 ? 'var(--secondary)' : '#f87171',
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <div className="glass-card" style={{ padding: '1.25rem' }}>
                <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Needs practice</h3>
                {(result.weak_topics || []).length === 0 ? (
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>No weak topic in this quiz.</p>
                ) : (
                  <ul style={{ paddingLeft: '1rem', fontSize: '0.85rem' }}>
                    {(result.weak_topics || []).map((w, i) => {
                      const label = typeof w === 'string' ? w : w.topic;
                      const pct = typeof w === 'string' ? null : w.accuracy_pct;
                      return <li key={`${label}-${i}`}>{label}{pct === null || pct === undefined ? '' : ` — ${pct}%`}</li>;
                    })}
                  </ul>
                )}
              </div>

              {result.recommendation && (
                <div className="glass-card" style={{ padding: '1.25rem', borderLeft: '4px solid var(--secondary)' }}>
                  <div className="flex items-center gap-4" style={{ marginBottom: '0.4rem' }}>
                    <Sparkles size={16} /> <strong style={{ fontSize: '0.95rem' }}>Recommended next</strong>
                  </div>
                  <p style={{ fontSize: '0.85rem', margin: '0 0 0.6rem 0' }}>{result.recommendation.reason}</p>
                  <button onClick={startRecommended} disabled={busy} style={{ background: 'var(--secondary)' }}>
                    {busy ? 'Starting…' : `Start ${result.recommendation.difficulty} quiz`}
                  </button>
                </div>
              )}

              {(result.attempt_history || []).length > 0 && (
                <div className="glass-card" style={{ padding: '1.25rem' }}>
                  <h3 style={{ marginTop: 0, fontSize: '1rem', display: 'flex', alignItems: 'center', gap: 6 }}>
                    <TrendingUp size={15} /> Improvement
                  </h3>
                  <table style={{ width: '100%', fontSize: '0.8rem', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr style={{ color: 'var(--text-secondary)', textAlign: 'left' }}>
                        <th style={{ padding: '0.25rem' }}>Attempt</th>
                        <th style={{ padding: '0.25rem' }}>Score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(result.attempt_history || []).map((a, i) => (
                        <tr key={`${a.quiz_id}-${i}`} style={{ borderTop: '1px solid var(--surface-border)' }}>
                          <td style={{ padding: '0.25rem' }}>{a.topic || a.subject || `#${i + 1}`}</td>
                          <td style={{ padding: '0.25rem' }}>{a.accuracy_pct}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem', marginTop: '1.5rem' }}>
            {(result.questions || []).map((q, index) => (
              <div key={q.id} className="glass-card" style={{ padding: '1.1rem 1.25rem' }}>
                <div className="flex justify-between items-start" style={{ gap: '0.75rem' }}>
                  <strong style={{ fontSize: '0.92rem', lineHeight: 1.5 }}>
                    {index + 1}. {q.question}
                  </strong>
                  <span style={{ color: q.is_correct ? 'var(--secondary)' : '#f87171', flexShrink: 0 }}>
                    {q.is_correct ? <CheckCircle2 size={18} /> : <XCircle size={18} />}
                  </span>
                </div>
                <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', margin: '0.45rem 0 0 0' }}>
                  Your answer: <strong style={{ color: q.is_correct ? 'var(--secondary)' : '#f87171' }}>
                    {(q.options || [])[q.selected_index] ?? 'not answered'}
                  </strong>
                  {!q.is_correct && (
                    <> · Correct: <strong style={{ color: 'var(--secondary)' }}>{(q.options || [])[q.correct_index]}</strong></>
                  )}
                </p>
                {q.explanation && (
                  <p style={{ fontSize: '0.82rem', margin: '0.4rem 0 0 0', color: 'var(--text-secondary)' }}>
                    <em>{q.explanation}</em>
                  </p>
                )}
              </div>
            ))}
          </div>

          <div className="flex" style={{ gap: '0.6rem', marginTop: '1.25rem', flexWrap: 'wrap' }}>
            <button onClick={() => navigate('/quizzes')} style={{ width: 'auto' }}>Back to quizzes</button>
            <button onClick={() => navigate('/plan')} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>
              View updated plan
            </button>
          </div>
        </>
      )}
    </SidekickShell>
  );
}
