import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { AlertCircle, CheckCircle2, XCircle, MinusCircle, Sparkles, RotateCcw } from 'lucide-react';

const barColor = (pct) => (pct >= 75 ? '#10b981' : pct >= 50 ? '#f59e0b' : '#ef4444');

export default function AssessmentResult() {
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
        setError(err.response?.data?.error || 'Could not load these results.');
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
      navigate(`/rounds/quiz/${res.data.quiz.id}`);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not start the recommended quiz.');
      setBusy(false);
    }
  };

  const questions = result?.questions || [];
  const correct = questions.filter((q) => q.is_correct).length;
  const unanswered = questions.filter((q) => q.selected_index === null || q.selected_index === undefined).length;
  const incorrect = questions.length - correct - unanswered;
  const accuracy = result?.accuracy_pct ?? (questions.length ? Math.round((correct / questions.length) * 100) : 0);

  return (
    <SidekickShell title="Round 1 · Assessment result" subtitle={result ? `${result.subject} · ${result.difficulty} · topic-wise analysis below` : ''}>
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading results…</p>}

      {result && (
        <>
          <div className="glass-card" style={{ padding: '1.25rem', marginTop: '1rem' }}>
            <p style={{ margin: 0, fontSize: '0.72rem', letterSpacing: '0.09em', color: 'var(--text-secondary)' }}>QUIZ RESULT</p>
            <div className="flex items-baseline" style={{ gap: '0.6rem', flexWrap: 'wrap', alignItems: 'baseline' }}>
              <strong style={{ fontSize: '2.1rem', lineHeight: 1.2 }}>
                {result.score ?? correct}/{result.max_score ?? questions.length}
              </strong>
              <span style={{ color: 'var(--text-secondary)' }}>Marks</span>
              <strong style={{ fontSize: '1.15rem', color: barColor(accuracy) }}>{accuracy}% Accuracy</strong>
            </div>
            <p style={{ margin: '0.35rem 0 0 0', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Objective MCQ grading: every question carries 1 mark, a correct option earns that mark,
              and incorrect or unanswered questions earn 0. No partial marks and no AI scoring.
            </p>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '0.75rem', marginTop: '1rem' }}>
            {[
              { label: 'Marks', value: `${result.score ?? correct}/${result.max_score ?? questions.length}` },
              { label: 'Accuracy', value: `${accuracy}%` },
              { label: 'Correct', value: correct },
              { label: 'Incorrect', value: incorrect },
              { label: 'Unanswered', value: result.unanswered_count ?? unanswered },
              {
                label: 'Time taken',
                value: result.time_taken_seconds ? `${Math.floor(result.time_taken_seconds / 60)}m ${result.time_taken_seconds % 60}s` : '—',
              },
            ].map((card) => (
              <div key={card.label} className="glass-card" style={{ padding: '0.9rem 1rem' }}>
                <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--text-secondary)' }}>{card.label}</p>
                <strong style={{ fontSize: '1.35rem' }}>{card.value}</strong>
              </div>
            ))}
          </div>

          {result.auto_submitted && (
            <p style={{ color: '#f59e0b', fontSize: '0.85rem', marginTop: '0.75rem' }}>
              The timer expired, so this attempt was submitted automatically.
            </p>
          )}

          <div className="glass-card" style={{ padding: '1.25rem', marginTop: '1rem' }}>
            <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Topic-wise performance</h3>
            {(result.topic_analysis || []).length === 0 && (
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>No topic evidence recorded for this attempt.</p>
            )}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
              {(result.topic_analysis || []).map((t) => (
                <div key={t.topic}>
                  <div className="flex justify-between" style={{ fontSize: '0.83rem' }}>
                    <span>{t.topic} <span style={{ color: 'var(--text-secondary)' }}>· {t.correct}/{t.total}</span></span>
                    <span style={{ color: barColor(t.accuracy_pct) }}>{t.accuracy_pct}% · {t.status}</span>
                  </div>
                  <div style={{ height: 6, background: 'rgba(255,255,255,0.1)', borderRadius: 999, marginTop: 4 }}>
                    <div style={{ width: `${t.accuracy_pct}%`, height: '100%', background: barColor(t.accuracy_pct), borderRadius: 999 }} />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {result.recommendation && (
            <div className="glass-card" style={{ padding: '1.15rem', marginTop: '1rem', borderLeft: '4px solid var(--secondary)' }}>
              <div className="flex items-center gap-4" style={{ marginBottom: '0.4rem' }}>
                <Sparkles size={17} /> <strong>Recommended next quiz</strong>
              </div>
              <p style={{ margin: '0 0 0.7rem 0', color: 'var(--text-secondary)', fontSize: '0.88rem' }}>{result.recommendation.reason}</p>
              <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
                <button onClick={startRecommended} disabled={busy} style={{ width: 'auto', background: 'var(--secondary)' }}>
                  Start recommended quiz
                </button>
                <button
                  onClick={() => navigate('/rounds/quiz')}
                  className="flex items-center gap-4"
                  style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}
                >
                  <RotateCcw size={15} /> New assessment
                </button>
              </div>
            </div>
          )}

          <h3 style={{ fontSize: '1rem', marginTop: '1.5rem' }}>Question review</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
            {questions.map((q, i) => {
              const skipped = q.selected_index === null || q.selected_index === undefined;
              const Icon = q.is_correct ? CheckCircle2 : skipped ? MinusCircle : XCircle;
              const color = q.is_correct ? '#10b981' : skipped ? '#94a3b8' : '#ef4444';
              return (
                <div key={q.id} className="glass-card" style={{ padding: '1rem', borderLeft: `3px solid ${color}` }}>
                  <div className="flex items-start gap-4" style={{ gap: '0.5rem', marginBottom: '0.4rem' }}>
                    <Icon size={16} color={color} style={{ marginTop: 3 }} />
                    <strong style={{ fontSize: '0.92rem', lineHeight: 1.5 }}>{i + 1}. {q.question}</strong>
                  </div>
                  <p style={{ margin: '0 0 0.35rem 1.5rem', fontSize: '0.78rem', fontWeight: 600, color }}>
                    Question {i + 1} – {q.is_correct ? 'Correct' : skipped ? 'Unanswered' : 'Incorrect'}
                    {!q.is_correct && <span style={{ fontWeight: 400, color: 'var(--text-secondary)' }}> · 0 marks</span>}
                  </p>
                  <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '0 0 0.35rem 1.5rem' }}>
                    {q.topic} · {q.difficulty} · {q.marks} mark{Number(q.marks) === 1 ? '' : 's'}
                    {skipped ? ' · not answered' : ''}
                  </p>
                  {(q.options || []).map((opt, optIndex) => {
                    const isCorrect = optIndex === q.correct_index;
                    const isChosen = optIndex === q.selected_index;
                    return (
                      <div
                        key={`${q.id}-${optIndex}`}
                        style={{
                          marginLeft: '1.5rem',
                          fontSize: '0.85rem',
                          padding: '0.35rem 0.6rem',
                          borderRadius: 6,
                          marginBottom: '0.2rem',
                          background: isCorrect ? 'rgba(16,185,129,0.15)' : isChosen ? 'rgba(239,68,68,0.15)' : 'transparent',
                          border: isCorrect ? '1px solid rgba(16,185,129,0.5)' : isChosen ? '1px solid rgba(239,68,68,0.5)' : '1px solid transparent',
                        }}
                      >
                        {String.fromCharCode(65 + optIndex)}. {opt}
                        {isCorrect ? ' ✓ correct answer' : isChosen ? ' · your answer' : ''}
                      </div>
                    );
                  })}
                  {q.explanation && (
                    <p style={{ marginLeft: '1.5rem', marginTop: '0.5rem', fontSize: '0.83rem', color: 'var(--text-secondary)' }}>
                      <strong style={{ color: 'var(--text-primary)' }}>Why:</strong> {q.explanation}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </SidekickShell>
  );
}
