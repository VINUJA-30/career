import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { AlertCircle, Send, Cpu, CheckCircle2, XCircle, Lightbulb, Flag, Loader2 } from 'lucide-react';

const scoreColor = (pct) => (pct >= 70 ? '#10b981' : pct >= 45 ? '#f59e0b' : '#ef4444');

export default function TechnicalInterview() {
  const navigate = useNavigate();
  const [config, setConfig] = useState(null);
  const [mode, setMode] = useState('general');
  const [domain, setDomain] = useState('');
  const [difficulty, setDifficulty] = useState('intermediate');
  const [maxQuestions, setMaxQuestions] = useState(6);
  const [session, setSession] = useState(null);
  const [answer, setAnswer] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const bottomRef = useRef(null);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get('/api/rounds/technical/config');
        setConfig(res.data);
        setDomain(res.data.domains?.[0] || '');
        setMaxQuestions(res.data.max_questions || 6);
      } catch (err) {
        setError(err.response?.data?.error || 'Could not load the technical round.');
      }
      setLoading(false);
    };
    load();
  }, []);

  useEffect(() => {
    if (bottomRef.current) bottomRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [session?.history?.length, session?.current_question?.id]);

  const start = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post('/api/rounds/technical/start', {
        mode, domain, difficulty, max_questions: Number(maxQuestions),
      });
      setSession(res.data);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not start the technical interview.');
    }
    setBusy(false);
  };

  const send = async () => {
    if (!answer.trim() || !session?.session?.id) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post(`/api/rounds/technical/${session.session.id}/answer`, {
        answer, max_questions: Number(maxQuestions),
      });
      setSession(res.data);
      setAnswer('');
    } catch (err) {
      setError(err.response?.data?.error || 'Could not evaluate that answer.');
    }
    setBusy(false);
  };

  const finish = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post(`/api/rounds/technical/${session.session.id}/finish`, {});
      setSession((prev) => ({ ...prev, report: res.data.report, session: res.data.session, current_question: null }));
    } catch (err) {
      setError(err.response?.data?.error || 'Could not finish the interview.');
    }
    setBusy(false);
  };

  const history = session?.history || [];
  const current = session?.current_question;
  const report = session?.report;
  const progress = session?.progress;
  const done = report || !current;

  const lastFeedback = useMemo(() => {
    const answered = [...history].reverse().find((h) => h.answered || h.answer_text);
    return answered || null;
  }, [history]);

  const rubricOf = (item) => item?.rubric || {};

  return (
    <SidekickShell
      title="Round 3 · Technical interview"
      subtitle="One question at a time. Each answer is scored on technical correctness, then the interviewer follows up based on what you said."
      actions={session?.session?.id ? (
        <button onClick={finish} disabled={busy} className="flex items-center gap-4" style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>
          <Flag size={15} /> End interview
        </button>
      ) : null}
    >
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading technical round…</p>}

      {config && !session && (
        <div className="glass-card" style={{ padding: '1.25rem', marginTop: '1rem' }}>
          <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
            {['general', 'resume'].map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                disabled={m === 'resume' && !config.resume?.available}
                style={{
                  width: 'auto',
                  background: mode === m ? 'var(--primary)' : 'transparent',
                  border: '1px solid var(--surface-border)',
                  opacity: m === 'resume' && !config.resume?.available ? 0.45 : 1,
                }}
              >
                {m === 'resume' ? 'Resume-based' : 'General'}
              </button>
            ))}
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '0.9rem' }}>
            <label style={{ display: 'block' }}>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Domain</span>
              <select value={domain} onChange={(e) => setDomain(e.target.value)}>
                {(config.domains || []).map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
            </label>
            <label style={{ display: 'block' }}>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Difficulty</span>
              <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                {(config.difficulties || ['beginner', 'intermediate', 'advanced']).map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </label>
            <label style={{ display: 'block' }}>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Questions</span>
              <select value={maxQuestions} onChange={(e) => setMaxQuestions(Number(e.target.value))}>
                {[4, 5, 6, 8, 10].map((n) => <option key={n} value={n}>{n} questions</option>)}
              </select>
            </label>
          </div>
          {mode === 'resume' && (
            <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: '0.6rem' }}>
              Questions will target your resume skills
              {config.resume?.skills?.length ? `: ${config.resume.skills.slice(0, 8).join(', ')}` : ''}.
            </p>
          )}
          {config.weak_topics?.length > 0 && (
            <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
              The interviewer will also probe stored weak areas: {config.weak_topics.slice(0, 4).map((w) => w.topic).join(', ')}.
            </p>
          )}
          <button onClick={start} disabled={busy} className="flex items-center gap-4" style={{ width: 'auto', marginTop: '1rem', background: 'var(--secondary)' }}>
            {busy ? <Loader2 size={15} /> : <Cpu size={15} />} Begin technical interview
          </button>
        </div>
      )}

      {session && (
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 300px', gap: '1rem', marginTop: '1rem', alignItems: 'start' }}>
          <div>
            {history.map((item, i) => {
              const rubric = rubricOf(item);
              const matched = rubric.matched_points || rubric.matched || [];
              const missing = rubric.missing_points || rubric.missing || [];
              const pct = item.max_score ? Math.round((item.score / item.max_score) * 100) : null;
              return (
                <div key={item.id || i} style={{ marginBottom: '0.9rem' }}>
                  <div className="glass-card" style={{ padding: '0.9rem 1rem', borderLeft: '3px solid var(--primary)' }}>
                    <div className="flex justify-between items-center" style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginBottom: '0.3rem' }}>
                      <span>Q{i + 1} · {item.topic || item.category}</span>
                      {item.is_follow_up && <span style={{ color: '#f59e0b' }}>follow-up</span>}
                    </div>
                    <strong style={{ fontSize: '0.9rem', lineHeight: 1.55 }}>{item.question}</strong>
                  </div>
                  <div style={{ margin: '0.45rem 0 0.45rem 1.25rem', fontSize: '0.86rem', color: 'var(--text-secondary)', whiteSpace: 'pre-wrap' }}>
                    {item.answer}
                  </div>
                  <div className="glass-card" style={{ padding: '0.85rem 1rem', marginLeft: '1.25rem', borderLeft: `3px solid ${pct === null ? '#64748b' : scoreColor(pct)}` }}>
                    <div className="flex justify-between items-center" style={{ marginBottom: '0.35rem' }}>
                      <strong style={{ fontSize: '0.85rem' }}>
                        Score {item.score}/{item.max_score}
                      </strong>
                      {pct !== null && <span style={{ fontSize: '0.8rem', color: scoreColor(pct) }}>{pct}%</span>}
                    </div>
                    {item.feedback && <p style={{ fontSize: '0.83rem', margin: '0 0 0.35rem 0' }}>{item.feedback}</p>}
                    {matched.length > 0 && (
                      <div style={{ fontSize: '0.8rem', marginBottom: '0.3rem' }}>
                        {matched.map((m, k) => (
                          <span key={k} className="flex items-start gap-4" style={{ gap: 6, color: '#10b981' }}>
                            <CheckCircle2 size={13} style={{ marginTop: 3 }} /> {m}
                          </span>
                        ))}
                      </div>
                    )}
                    {missing.length > 0 && (
                      <div style={{ fontSize: '0.8rem', marginBottom: '0.3rem' }}>
                        {missing.map((m, k) => (
                          <span key={k} className="flex items-start gap-4" style={{ gap: 6, color: '#f87171' }}>
                            <XCircle size={13} style={{ marginTop: 3 }} /> {m}
                          </span>
                        ))}
                      </div>
                    )}
                    {item.improved_answer && (
                      <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '0.3rem 0 0 0' }}>
                        <Lightbulb size={13} style={{ verticalAlign: '-2px' }} /> <strong style={{ color: 'var(--text-primary)' }}>Stronger answer:</strong> {item.improved_answer}
                      </p>
                    )}
                  </div>
                </div>
              );
            })}

            {current && !report && (
              <div className="glass-card" style={{ padding: '1rem', borderLeft: '3px solid var(--secondary)' }}>
                <div className="flex justify-between items-center" style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginBottom: '0.35rem' }}>
                  <span>Q{history.length + 1} · {current.topic || current.category} · {current.difficulty}</span>
                  {current.is_follow_up && <span style={{ color: '#f59e0b' }}>follow-up</span>}
                </div>
                <strong style={{ fontSize: '0.95rem', lineHeight: 1.6 }}>{current.question}</strong>
                <textarea
                  value={answer}
                  onChange={(e) => setAnswer(e.target.value)}
                  rows={5}
                  placeholder="Explain your reasoning the way you would to an interviewer…"
                  style={{ width: '100%', marginTop: '0.7rem', fontSize: '0.88rem' }}
                />
                <div className="flex justify-between items-center" style={{ marginTop: '0.6rem' }}>
                  <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                    {progress ? `${progress.answered}/${progress.total} answered` : ''}
                  </span>
                  <button onClick={send} disabled={busy || !answer.trim()} className="flex items-center gap-4" style={{ width: 'auto', background: 'var(--secondary)' }}>
                    {busy ? <Loader2 size={15} /> : <Send size={15} />} Submit answer
                  </button>
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <div className="glass-card" style={{ padding: '1rem' }}>
            <strong style={{ fontSize: '0.9rem' }}>Interviewer notes</strong>
            {progress && (
              <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '0.35rem 0' }}>
                {progress.answered} of {progress.total} questions · running score{' '}
                {progress.score !== undefined ? `${progress.score}/${progress.max_score}` : '—'}
              </p>
            )}
            {lastFeedback?.topic && (
              <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Last topic: {lastFeedback.topic}
              </p>
            )}
            <p style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '0.6rem' }}>
              Scoring uses the required key points for each question — a vague answer loses points even when the topic is right.
            </p>
            {report && (
              <button onClick={() => navigate('/history')} style={{ width: '100%', marginTop: '0.6rem', background: 'transparent', border: '1px solid var(--surface-border)', fontSize: '0.82rem' }}>
                View interview history
              </button>
            )}
          </div>
        </div>
      )}

      {report && (
        <div className="glass-card" style={{ padding: '1.25rem', marginTop: '1rem', borderLeft: '4px solid var(--secondary)' }}>
          <h3 style={{ marginTop: 0 }}>Technical performance report</h3>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '0.6rem', marginBottom: '0.8rem' }}>
            <div>
              <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--text-secondary)' }}>Overall</p>
              <strong style={{ fontSize: '1.3rem' }}>{report.overall_score ?? report.score ?? '—'}{report.max_score ? `/${report.max_score}` : ''}</strong>
            </div>
            <div>
              <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--text-secondary)' }}>Accuracy</p>
              <strong style={{ fontSize: '1.3rem' }}>{report.accuracy_pct !== undefined ? `${report.accuracy_pct}%` : '—'}</strong>
            </div>
            <div>
              <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--text-secondary)' }}>Questions</p>
              <strong style={{ fontSize: '1.3rem' }}>{report.answered_count ?? history.length}</strong>
            </div>
          </div>
          {report.summary && <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{report.summary}</p>}
          {[['strong_areas', 'Strong areas', '#10b981'], ['weak_areas', 'Needs work', '#f87171']].map(([key, label, color]) => (
            Array.isArray(report[key]) && report[key].length > 0 && (
              <div key={key} style={{ marginTop: '0.5rem' }}>
                <strong style={{ fontSize: '0.85rem', color }}>{label}</strong>
                <p style={{ fontSize: '0.83rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>{report[key].join(', ')}</p>
              </div>
            )
          ))}
          {Array.isArray(report.topic_breakdown) && report.topic_breakdown.length > 0 && (
            <div style={{ marginTop: '0.6rem' }}>
              <strong style={{ fontSize: '0.85rem' }}>Topic breakdown</strong>
              {report.topic_breakdown.map((t) => (
                <p key={t.topic} style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>
                  {t.topic}: {t.score}/{t.max_score}{t.accuracy_pct !== undefined ? ` (${t.accuracy_pct}%)` : ''}
                </p>
              ))}
            </div>
          )}
          {Array.isArray(report.recommendations) && report.recommendations.length > 0 && (
            <div style={{ marginTop: '0.6rem' }}>
              <strong style={{ fontSize: '0.85rem' }}>Recommended next steps</strong>
              {report.recommendations.map((r, i) => (
                <p key={i} style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>• {typeof r === 'string' ? r : r.text || r.reason}</p>
              ))}
            </div>
          )}
          <div className="flex" style={{ gap: '0.5rem', marginTop: '0.9rem', flexWrap: 'wrap' }}>
            <button onClick={() => { setSession(null); setAnswer(''); }} style={{ width: 'auto', background: 'var(--secondary)' }}>
              Start another technical interview
            </button>
            <button onClick={() => navigate('/rounds')} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>
              Back to rounds
            </button>
          </div>
        </div>
      )}
    </SidekickShell>
  );
}
