import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { AlertCircle, CheckCircle2 } from 'lucide-react';

export default function QuizTake() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [quiz, setQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const startedAt = useRef(Date.now());

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get(`/api/sidekick/quiz/${id}`);
        setQuiz(res.data.quiz);
        if (res.data.quiz?.status === 'submitted') {
          navigate(`/quiz/${id}/result`, { replace: true });
        }
      } catch (err) {
        setError(err.response?.data?.error || 'Quiz not found.');
      }
      setLoading(false);
    };
    load();
  }, [id, navigate]);

  const questions = quiz?.questions || [];
  const answeredCount = useMemo(
    () => questions.filter((q) => answers[String(q.id)] !== undefined).length,
    [answers, questions],
  );

  const submit = async () => {
    if (answeredCount !== questions.length) {
      setError('Answer every question before submitting.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await apiClient.post(`/api/sidekick/quiz/${id}/submit`, {
        answers,
        time_taken: Math.round((Date.now() - startedAt.current) / 1000),
      });
      navigate(`/quiz/${id}/result`);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not submit this quiz.');
      setSubmitting(false);
    }
  };

  return (
    <SidekickShell
      title={quiz ? `${quiz.subject} quiz` : 'Quiz'}
      subtitle={quiz ? `${quiz.difficulty} · ${questions.length} questions · ${quiz.max_score ?? questions.length} marks` : ''}
    >
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading quiz…</p>}

      {quiz && (
        <>
          <div className="glass-card" style={{ padding: '0.9rem 1.25rem', marginTop: '1rem' }}>
            <div className="flex justify-between items-center" style={{ fontSize: '0.85rem' }}>
              <span>{answeredCount}/{questions.length} answered</span>
              <span style={{ color: 'var(--text-secondary)' }}>Answers are evaluated with topic-level analysis</span>
            </div>
            <div style={{ height: 6, background: 'rgba(255,255,255,0.1)', borderRadius: 999, marginTop: 8 }}>
              <div
                style={{
                  width: `${questions.length ? (answeredCount / questions.length) * 100 : 0}%`,
                  height: '100%',
                  background: 'var(--primary)',
                  borderRadius: 999,
                  transition: 'width 0.2s ease',
                }}
              />
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', marginTop: '1rem' }}>
            {questions.map((q, index) => {
              const chosen = answers[String(q.id)];
              return (
                <div key={q.id} className="glass-card" style={{ padding: '1.25rem' }}>
                  <div className="flex justify-between items-start" style={{ gap: '0.75rem', marginBottom: '0.6rem' }}>
                    <strong style={{ fontSize: '0.98rem', lineHeight: 1.5 }}>
                      {index + 1}. {q.question}
                    </strong>
                    <span style={{ fontSize: '0.7rem', whiteSpace: 'nowrap', color: 'var(--text-secondary)' }}>
                      {q.topic} · {q.difficulty} · {q.marks} mark{Number(q.marks) === 1 ? '' : 's'}
                    </span>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                    {(q.options || []).map((opt, optIndex) => {
                      const active = chosen === optIndex;
                      return (
                        <button
                          key={`${q.id}-${optIndex}`}
                          onClick={() => setAnswers((prev) => ({ ...prev, [String(q.id)]: optIndex }))}
                          style={{
                            textAlign: 'left',
                            background: active ? 'rgba(79,70,229,0.25)' : 'rgba(15,23,42,0.5)',
                            border: active ? '1px solid var(--primary)' : '1px solid var(--surface-border)',
                            fontSize: '0.9rem',
                            fontWeight: 400,
                            padding: '0.55rem 0.8rem',
                          }}
                        >
                          {String.fromCharCode(65 + optIndex)}. {opt}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="flex justify-between items-center" style={{ marginTop: '1.25rem', gap: '1rem', flexWrap: 'wrap' }}>
            <button
              onClick={() => navigate('/quizzes')}
              style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}
            >
              Back to dashboard
            </button>
            <button
              onClick={submit}
              disabled={submitting}
              className="flex items-center justify-between"
              style={{ width: 'auto', minWidth: 200, background: 'var(--secondary)' }}
            >
              {submitting ? 'Evaluating…' : 'Submit & evaluate'} <CheckCircle2 size={16} />
            </button>
          </div>
        </>
      )}
    </SidekickShell>
  );
}
