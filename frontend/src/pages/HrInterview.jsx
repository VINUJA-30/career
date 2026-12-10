import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { AlertCircle, Send, MessagesSquare, Flag, Loader2, User } from 'lucide-react';

const DIMENSIONS = [
  ['communication_clarity', 'Communication clarity'],
  ['confidence', 'Confidence indicators'],
  ['relevance', 'Relevance'],
  ['structure', 'Answer structure'],
  ['professionalism', 'Professionalism'],
  ['behavioural_reasoning', 'Behavioural reasoning'],
];

export default function HrInterview() {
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
  const endRef = useRef(null);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get('/api/rounds/hr/config');
        setConfig(res.data);
        setDomain(res.data.domains?.[0] || '');
        setMaxQuestions(res.data.max_questions || 6);
      } catch (err) {
        setError(err.response?.data?.error || 'Could not load the HR round.');
      }
      setLoading(false);
    };
    load();
  }, []);

  useEffect(() => {
    if (endRef.current) endRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [session?.history?.length, session?.current_question?.id, busy]);

  const start = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post('/api/rounds/hr/start', {
        mode, domain, difficulty, max_questions: Number(maxQuestions),
      });
      setSession(res.data);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not start the HR interview.');
    }
    setBusy(false);
  };

  const send = async () => {
    if (!answer.trim() || !session?.session?.id) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post(`/api/rounds/hr/${session.session.id}/answer`, {
        answer, max_questions: Number(maxQuestions),
      });
      setSession(res.data);
      setAnswer('');
    } catch (err) {
      setError(err.response?.data?.error || 'Could not record that answer.');
    }
    setBusy(false);
  };

  const finish = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post(`/api/rounds/hr/${session.session.id}/finish`, {});
      setSession((prev) => ({ ...prev, report: res.data.report, session: res.data.session, current_question: null }));
    } catch (err) {
      setError(err.response?.data?.error || 'Could not close the interview.');
    }
    setBusy(false);
  };

  const history = session?.history || [];
  const current = session?.current_question;
  const report = session?.report;
  const progress = session?.progress;

  return (
    <SidekickShell
      title="Round 4 · HR interview"
      subtitle="A conversation, not a quiz. Talk naturally — the interviewer listens for clarity, structure and how you reason about people situations."
      actions={session?.session?.id ? (
        <button onClick={finish} disabled={busy} className="flex items-center gap-4" style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>
          <Flag size={15} /> Wrap up
        </button>
      ) : null}
    >
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading HR round…</p>}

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
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Role you are targeting</span>
              <select value={domain} onChange={(e) => setDomain(e.target.value)}>
                {(config.domains || []).map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
            </label>
            <label style={{ display: 'block' }}>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Level</span>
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
              Behavioural questions will reference your resume
              {config.resume?.skills?.length ? ` (${config.resume.skills.slice(0, 6).join(', ')})` : ''}.
            </p>
          )}
          {config.history?.length > 0 && (
            <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Previous HR interviews: {config.history.length} · latest score {config.history[0].performance_score ?? '—'}
            </p>
          )}
          <button onClick={start} disabled={busy} className="flex items-center gap-4" style={{ width: 'auto', marginTop: '1rem', background: 'var(--secondary)' }}>
            {busy ? <Loader2 size={15} /> : <MessagesSquare size={15} />} Start HR interview
          </button>
        </div>
      )}

      {session && (
        <div style={{ marginTop: '1rem' }}>
          <div className="glass-card" style={{ padding: '1rem 1.15rem', maxHeight: '58vh', overflowY: 'auto' }}>
            <div className="flex items-center gap-4" style={{ marginBottom: '0.75rem', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              <MessagesSquare size={15} /> HR interview in progress
              {progress ? ` · ${progress.answered}/${progress.total}` : ''}
            </div>

            {history.map((item, i) => (
              <div key={item.id || i} style={{ marginBottom: '0.9rem' }}>
                <div className="flex items-start gap-4" style={{ gap: '0.55rem' }}>
                  <span style={{ background: 'var(--primary)', borderRadius: '50%', width: 26, height: 26, display: 'grid', placeItems: 'center', flexShrink: 0 }}>
                    <MessagesSquare size={14} />
                  </span>
                  <div style={{ background: 'rgba(79,70,229,0.16)', border: '1px solid rgba(79,70,229,0.35)', borderRadius: '10px 10px 10px 2px', padding: '0.55rem 0.8rem', fontSize: '0.88rem', maxWidth: '85%' }}>
                    {item.question}
                    {item.is_follow_up && <span style={{ display: 'block', fontSize: '0.72rem', color: '#f59e0b', marginTop: 3 }}>follow-up</span>}
                  </div>
                </div>
                <div className="flex items-start gap-4" style={{ gap: '0.55rem', justifyContent: 'flex-end', marginTop: '0.4rem' }}>
                  <div style={{ background: 'rgba(15,23,42,0.65)', border: '1px solid var(--surface-border)', borderRadius: '10px 10px 2px 10px', padding: '0.55rem 0.8rem', fontSize: '0.86rem', maxWidth: '85%', whiteSpace: 'pre-wrap', color: 'var(--text-secondary)' }}>
                    {item.answer}
                  </div>
                  <span style={{ background: 'rgba(148,163,184,0.25)', borderRadius: '50%', width: 26, height: 26, display: 'grid', placeItems: 'center', flexShrink: 0 }}>
                    <User size={14} />
                  </span>
                </div>
                {(item.feedback || item.improved_answer) && (
                  <div style={{ margin: '0.35rem 0 0 2.1rem', fontSize: '0.8rem', color: 'var(--text-secondary)', borderLeft: '2px solid var(--secondary)', paddingLeft: '0.6rem' }}>
                    {item.feedback}
                    {item.improved_answer && (
                      <span style={{ display: 'block', marginTop: '0.2rem' }}>
                        <strong style={{ color: 'var(--text-primary)' }}>A stronger way to say it:</strong> {item.improved_answer}
                      </span>
                    )}
                  </div>
                )}
              </div>
            ))}

            {current && !report && (
              <div className="flex items-start gap-4" style={{ gap: '0.55rem' }}>
                <span style={{ background: 'var(--primary)', borderRadius: '50%', width: 26, height: 26, display: 'grid', placeItems: 'center', flexShrink: 0 }}>
                  <MessagesSquare size={14} />
                </span>
                <div style={{ background: 'rgba(79,70,229,0.16)', border: '1px solid rgba(79,70,229,0.35)', borderRadius: '10px 10px 10px 2px', padding: '0.55rem 0.8rem', fontSize: '0.88rem', maxWidth: '85%' }}>
                  {current.question}
                  <span style={{ display: 'block', fontSize: '0.72rem', color: 'var(--text-secondary)', marginTop: 3 }}>
                    {current.category || current.topic}{current.is_follow_up ? ' · follow-up' : ''}
                  </span>
                </div>
              </div>
            )}
            {busy && !report && (
              <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginLeft: '2.1rem' }}>Interviewer is considering your answer…</p>
            )}
            <div ref={endRef} />
          </div>

          {current && !report && (
            <div className="glass-card" style={{ padding: '0.85rem', marginTop: '0.75rem' }}>
              <textarea
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                rows={3}
                placeholder="Answer as you would in a real conversation…"
                style={{ width: '100%', fontSize: '0.88rem' }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) send();
                }}
              />
              <div className="flex justify-between items-center" style={{ marginTop: '0.5rem' }}>
                <span style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>Ctrl/⌘ + Enter to send</span>
                <button onClick={send} disabled={busy || !answer.trim()} className="flex items-center gap-4" style={{ width: 'auto', background: 'var(--secondary)' }}>
                  {busy ? <Loader2 size={15} /> : <Send size={15} />} Reply
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {report && (
        <div className="glass-card" style={{ padding: '1.25rem', marginTop: '1rem', borderLeft: '4px solid var(--secondary)' }}>
          <h3 style={{ marginTop: 0 }}>HR interview report</h3>
          {report.summary && <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{report.summary}</p>}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: '0.6rem', marginBottom: '0.9rem' }}>
            <div>
              <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--text-secondary)' }}>Overall HR score</p>
              <strong style={{ fontSize: '1.3rem' }}>
                {report.overall_score ?? report.score ?? '—'}{report.max_score ? `/${report.max_score}` : ''}
              </strong>
            </div>
            <div>
              <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--text-secondary)' }}>Questions answered</p>
              <strong style={{ fontSize: '1.3rem' }}>{report.answered_count ?? history.length}</strong>
            </div>
          </div>

          {report.dimensions && (
            <div style={{ marginBottom: '0.9rem' }}>
              <strong style={{ fontSize: '0.85rem' }}>Dimensions</strong>
              {DIMENSIONS.map(([key, label]) => {
                const raw = report.dimensions[key];
                if (raw === undefined) return null;
                const pct = typeof raw === 'number' ? (raw <= 10 ? raw * 10 : raw) : raw.percent;
                return (
                  <div key={key} style={{ marginTop: '0.4rem' }}>
                    <div className="flex justify-between" style={{ fontSize: '0.8rem' }}>
                      <span>{label}</span>
                      <span style={{ color: 'var(--text-secondary)' }}>{typeof raw === 'number' ? `${raw}` : raw.label || `${pct}%`}</span>
                    </div>
                    {pct !== undefined && (
                      <div style={{ height: 5, background: 'rgba(255,255,255,0.1)', borderRadius: 999, marginTop: 3 }}>
                        <div style={{ width: `${Math.min(100, pct)}%`, height: '100%', background: pct >= 70 ? '#10b981' : pct >= 45 ? '#f59e0b' : '#ef4444', borderRadius: 999 }} />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {Array.isArray(report.strengths) && report.strengths.length > 0 && (
            <div style={{ marginBottom: '0.5rem' }}>
              <strong style={{ fontSize: '0.85rem', color: '#10b981' }}>Strengths</strong>
              {report.strengths.map((s, i) => <p key={i} style={{ fontSize: '0.83rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>• {s}</p>)}
            </div>
          )}
          {Array.isArray(report.improvements || report.areas_for_improvement) && (report.improvements || report.areas_for_improvement).length > 0 && (
            <div style={{ marginBottom: '0.5rem' }}>
              <strong style={{ fontSize: '0.85rem', color: '#f59e0b' }}>Areas to improve</strong>
              {(report.improvements || report.areas_for_improvement).map((s, i) => (
                <p key={i} style={{ fontSize: '0.83rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>• {s}</p>
              ))}
            </div>
          )}
          {Array.isArray(report.recommendations) && report.recommendations.length > 0 && (
            <div>
              <strong style={{ fontSize: '0.85rem' }}>Preparation recommendations</strong>
              {report.recommendations.map((r, i) => (
                <p key={i} style={{ fontSize: '0.83rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>
                  • {typeof r === 'string' ? r : r.text || r.reason}
                </p>
              ))}
            </div>
          )}

          <div className="flex" style={{ gap: '0.5rem', marginTop: '0.9rem', flexWrap: 'wrap' }}>
            <button onClick={() => { setSession(null); setAnswer(''); }} style={{ width: 'auto', background: 'var(--secondary)' }}>
              Practise again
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
