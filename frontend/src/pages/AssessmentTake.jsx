import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { AlertCircle, ChevronLeft, ChevronRight, Flag, Timer, CheckCircle2 } from 'lucide-react';

const fmt = (seconds) => {
  const s = Math.max(0, Math.floor(seconds));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
};

export default function AssessmentTake() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [quiz, setQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [marked, setMarked] = useState({});
  const [index, setIndex] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [remaining, setRemaining] = useState(null);
  const startedAt = useRef(Date.now());
  const submittedRef = useRef(false);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get(`/api/rounds/quiz/${id}`);
        const payload = res.data?.quiz || res.data;
        if (payload?.status === 'submitted') {
          navigate(`/rounds/quiz/${id}/result`, { replace: true });
          return;
        }
        setQuiz(payload);
        const limit = payload?.duration_seconds;
        if (limit) setRemaining(limit);
        startedAt.current = Date.now();
      } catch (err) {
        setError(err.response?.data?.error || 'Assessment not found.');
      }
      setLoading(false);
    };
    load();
  }, [id, navigate]);

  const questions = quiz?.questions || [];
  const current = questions[index];
  const answeredCount = useMemo(
    () => questions.filter((q) => answers[String(q.id)] !== undefined).length,
    [answers, questions],
  );
  const markedCount = useMemo(
    () => Object.values(marked).filter(Boolean).length,
    [marked],
  );

  const submit = useCallback(async (auto = false) => {
    if (submittedRef.current) return;
    submittedRef.current = true;
    setSubmitting(true);
    setError('');
    try {
      await apiClient.post(`/api/rounds/quiz/${id}/submit`, {
        answers,
        time_taken_seconds: Math.round((Date.now() - startedAt.current) / 1000),
        marked_count: markedCount,
        auto_submitted: auto,
      });
      navigate(`/rounds/quiz/${id}/result`);
    } catch (err) {
      submittedRef.current = false;
      setError(err.response?.data?.error || 'Could not submit this assessment.');
      setSubmitting(false);
    }
  }, [answers, id, markedCount, navigate]);

  // Countdown; auto-submits once the timer reaches zero.
  useEffect(() => {
    if (remaining === null) return undefined;
    if (remaining <= 0) {
      submit(true);
      return undefined;
    }
    const timer = setTimeout(() => setRemaining((prev) => (prev === null ? null : prev - 1)), 1000);
    return () => clearTimeout(timer);
  }, [remaining, submit]);

  const choose = (optIndex) => {
    if (!current) return;
    setAnswers((prev) => ({ ...prev, [String(current.id)]: optIndex }));
  };

  const toggleMark = () => {
    if (!current) return;
    setMarked((prev) => ({ ...prev, [String(current.id)]: !prev[String(current.id)] }));
  };

  const lowTime = remaining !== null && remaining <= 60;

  return (
    <SidekickShell
      title={quiz ? `Round 1 · ${quiz.subject} assessment` : 'Round 1 · Assessment'}
      subtitle={quiz ? `${quiz.category || 'technical'} · ${quiz.mode || 'general'} mode · ${questions.length} questions` : ''}
      actions={remaining !== null ? (
        <span
          className="flex items-center gap-4"
          style={{
            padding: '0.4rem 0.8rem',
            borderRadius: 8,
            fontSize: '0.9rem',
            fontVariantNumeric: 'tabular-nums',
            background: lowTime ? 'rgba(239,68,68,0.2)' : 'rgba(15,23,42,0.6)',
            border: `1px solid ${lowTime ? '#ef4444' : 'var(--surface-border)'}`,
            color: lowTime ? '#fca5a5' : 'inherit',
          }}
        >
          <Timer size={15} /> {fmt(remaining)}
        </span>
      ) : null}
    >
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading assessment…</p>}

      {quiz && current && (
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 240px', gap: '1rem', marginTop: '1rem', alignItems: 'start' }}>
          <div>
            <div className="glass-card" style={{ padding: '1.35rem' }}>
              <div className="flex justify-between items-center" style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.75rem' }}>
                <span>Question {index + 1} of {questions.length}</span>
                <span>{current.topic} · {current.difficulty} · {current.marks} mark{Number(current.marks) === 1 ? '' : 's'}</span>
              </div>
              <strong style={{ display: 'block', fontSize: '1.02rem', lineHeight: 1.6, marginBottom: '0.9rem' }}>
                {current.question}
              </strong>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                {(current.options || []).map((opt, optIndex) => {
                  const active = answers[String(current.id)] === optIndex;
                  return (
                    <button
                      key={`${current.id}-${optIndex}`}
                      onClick={() => choose(optIndex)}
                      style={{
                        textAlign: 'left',
                        background: active ? 'rgba(79,70,229,0.25)' : 'rgba(15,23,42,0.5)',
                        border: active ? '1px solid var(--primary)' : '1px solid var(--surface-border)',
                        fontSize: '0.9rem',
                        fontWeight: 400,
                        padding: '0.6rem 0.85rem',
                      }}
                    >
                      {String.fromCharCode(65 + optIndex)}. {opt}
                    </button>
                  );
                })}
              </div>

              <div className="flex justify-between items-center" style={{ marginTop: '1.1rem', gap: '0.5rem', flexWrap: 'wrap' }}>
                <button
                  onClick={() => setIndex((i) => Math.max(0, i - 1))}
                  disabled={index === 0}
                  className="flex items-center gap-4"
                  style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}
                >
                  <ChevronLeft size={15} /> Previous
                </button>
                <button
                  onClick={toggleMark}
                  className="flex items-center gap-4"
                  style={{
                    width: 'auto',
                    background: marked[String(current.id)] ? 'rgba(245,158,11,0.25)' : 'transparent',
                    border: '1px solid var(--surface-border)',
                  }}
                >
                  <Flag size={15} /> {marked[String(current.id)] ? 'Marked for review' : 'Mark for review'}
                </button>
                {index < questions.length - 1 ? (
                  <button
                    onClick={() => setIndex((i) => Math.min(questions.length - 1, i + 1))}
                    className="flex items-center gap-4"
                    style={{ width: 'auto', background: 'var(--primary)' }}
                  >
                    Next <ChevronRight size={15} />
                  </button>
                ) : (
                  <button
                    onClick={() => setConfirming(true)}
                    className="flex items-center gap-4"
                    style={{ width: 'auto', background: 'var(--secondary)' }}
                  >
                    Review & submit <CheckCircle2 size={15} />
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="glass-card" style={{ padding: '1rem' }}>
            <strong style={{ fontSize: '0.9rem' }}>Question navigator</strong>
            <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', margin: '0.35rem 0 0.7rem 0' }}>
              {answeredCount}/{questions.length} answered · {markedCount} marked
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '0.35rem' }}>
              {questions.map((q, i) => {
                const answered = answers[String(q.id)] !== undefined;
                const isMarked = marked[String(q.id)];
                return (
                  <button
                    key={q.id}
                    onClick={() => setIndex(i)}
                    style={{
                      width: '100%',
                      padding: '0.4rem 0',
                      fontSize: '0.8rem',
                      background: answered ? 'var(--primary)' : 'transparent',
                      border: isMarked
                        ? '2px solid #f59e0b'
                        : i === index
                          ? '2px solid var(--text-primary)'
                          : '1px solid var(--surface-border)',
                    }}
                  >
                    {i + 1}
                  </button>
                );
              })}
            </div>
            <button
              onClick={() => setConfirming(true)}
              style={{ width: '100%', marginTop: '0.9rem', background: 'var(--secondary)' }}
              disabled={submitting}
            >
              {submitting ? 'Evaluating…' : 'Submit assessment'}
            </button>
          </div>
        </div>
      )}

      {confirming && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(2,6,23,0.75)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '1rem',
            zIndex: 50,
          }}
        >
          <div className="glass-card" style={{ padding: '1.5rem', maxWidth: 420, width: '100%' }}>
            <h3 style={{ marginTop: 0 }}>Submit assessment?</h3>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.88rem' }}>
              {answeredCount} of {questions.length} answered
              {questions.length - answeredCount > 0 ? ` · ${questions.length - answeredCount} unanswered` : ''}
              {markedCount ? ` · ${markedCount} still marked for review` : ''}.
            </p>
            <div className="flex" style={{ gap: '0.5rem', justifyContent: 'flex-end', marginTop: '1rem' }}>
              <button onClick={() => setConfirming(false)} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>
                Keep working
              </button>
              <button onClick={() => submit(false)} disabled={submitting} style={{ width: 'auto', background: 'var(--secondary)' }}>
                {submitting ? 'Evaluating…' : 'Submit now'}
              </button>
            </div>
          </div>
        </div>
      )}
    </SidekickShell>
  );
}
