import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { AlertCircle, Play, FileText, Sparkles, Clock } from 'lucide-react';

const DURATIONS = [
  { value: 0, label: 'No timer' },
  { value: 300, label: '5 minutes' },
  { value: 600, label: '10 minutes' },
  { value: 900, label: '15 minutes' },
  { value: 1200, label: '20 minutes' },
  { value: 1800, label: '30 minutes' },
];

const CATEGORY_LABELS = {
  aptitude: 'Aptitude',
  technical: 'Technical MCQ',
  resume: 'Resume-based',
  mixed: 'Mixed',
};

export default function AssessmentSetup() {
  const navigate = useNavigate();
  const [config, setConfig] = useState(null);
  const [category, setCategory] = useState('technical');
  const [mode, setMode] = useState('general');
  const [subject, setSubject] = useState('Python');
  const [topic, setTopic] = useState('');
  const [difficulty, setDifficulty] = useState('mixed');
  const [count, setCount] = useState(10);
  const [duration, setDuration] = useState(600);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get('/api/rounds/quiz/config');
        setConfig(res.data);
        const first = res.data.categories?.technical?.[0];
        if (first) setSubject(first);
      } catch (err) {
        setError(err.response?.data?.error || 'Could not load assessment configuration.');
      }
      setLoading(false);
    };
    load();
  }, []);

  const subjectsFor = useMemo(() => {
    if (!config) return [];
    if (category === 'resume') return config.categories?.resume || [];
    if (category === 'mixed') {
      return [...(config.categories?.technical || []), ...(config.categories?.aptitude || [])];
    }
    return config.categories?.[category] || config.subjects || [];
  }, [config, category]);

  const topicsFor = config?.topics?.[subject] || [];

  const pickCategory = (next) => {
    setCategory(next);
    setTopic('');
    if (next === 'resume') {
      setMode('resume');
      const first = config?.categories?.resume?.[0];
      if (first) setSubject(first);
      return;
    }
    if (next === 'aptitude') {
      setMode('general');
      setSubject('Aptitude');
      return;
    }
    if (next === 'technical') {
      setMode('general');
      const first = config?.categories?.technical?.[0];
      if (first) setSubject(first);
      return;
    }
    setMode('general');
    const first = config?.categories?.technical?.[0];
    if (first) setSubject(first);
  };

  const start = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post('/api/rounds/quiz/start', {
        category,
        mode,
        subject,
        topic: topic || null,
        difficulty,
        question_count: Number(count) || 10,
        duration_seconds: Number(duration) || 0,
      });
      navigate(`/rounds/quiz/${res.data.id}`);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not start that assessment.');
      setBusy(false);
    }
  };

  const startRecommended = async () => {
    const rec = config?.recommendation;
    if (!rec) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiClient.post(`/api/sidekick/recommendation/${rec.id}/accept`, {});
      navigate(`/rounds/quiz/${res.data.quiz.id}`);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not start the recommended quiz.');
      setBusy(false);
    }
  };

  const resumeAvailable = config?.resume?.available;

  return (
    <SidekickShell title="Round 1 · Assessment setup" subtitle="Pick the question category, topic, difficulty, length and timer before you begin.">
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading configuration…</p>}

      {config && (
        <>
          {config.recommendation && (
            <div className="glass-card" style={{ padding: '1rem 1.25rem', marginTop: '1rem', borderLeft: '4px solid var(--secondary)' }}>
              <div className="flex items-center gap-4" style={{ marginBottom: '0.4rem' }}>
                <Sparkles size={17} /> <strong>Recommended assessment</strong>
              </div>
              <p style={{ margin: '0 0 0.6rem 0', color: 'var(--text-secondary)', fontSize: '0.88rem' }}>
                {config.recommendation.reason}
              </p>
              <button onClick={startRecommended} disabled={busy} style={{ width: 'auto', background: 'var(--secondary)' }}>
                Accept & start
              </button>
            </div>
          )}

          <div className="glass-card" style={{ padding: '1.25rem', marginTop: '1rem' }}>
            <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Category</h3>
            <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
              {Object.keys(CATEGORY_LABELS).map((key) => {
                const disabled = key === 'resume' && !resumeAvailable;
                const active = category === key;
                return (
                  <button
                    key={key}
                    disabled={disabled}
                    onClick={() => pickCategory(key)}
                    title={disabled ? 'Upload a resume first to use resume-based questions' : undefined}
                    style={{
                      width: 'auto',
                      background: active ? 'var(--primary)' : 'transparent',
                      border: '1px solid var(--surface-border)',
                      opacity: disabled ? 0.45 : 1,
                    }}
                  >
                    {CATEGORY_LABELS[key]}
                  </button>
                );
              })}
            </div>

            <h3 style={{ fontSize: '1rem', marginTop: '1.25rem' }}>Mode</h3>
            <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
              {['general', 'resume'].map((key) => {
                const disabled = key === 'resume' && !resumeAvailable;
                return (
                  <button
                    key={key}
                    disabled={disabled}
                    onClick={() => setMode(key)}
                    style={{
                      width: 'auto',
                      background: mode === key ? 'var(--primary)' : 'transparent',
                      border: '1px solid var(--surface-border)',
                      opacity: disabled ? 0.45 : 1,
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                    }}
                  >
                    <FileText size={14} /> {key === 'resume' ? 'Resume-based' : 'General'}
                  </button>
                );
              })}
            </div>
            {mode === 'resume' && (
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.82rem', marginTop: '0.5rem' }}>
                Questions will follow the technologies detected on your resume
                {config.resume?.skills?.length ? `: ${config.resume.skills.slice(0, 8).join(', ')}` : ''}.
              </p>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '0.9rem', marginTop: '1.25rem' }}>
              <label style={{ display: 'block' }}>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Subject</span>
                <select value={subject} onChange={(e) => { setSubject(e.target.value); setTopic(''); }}>
                  {subjectsFor.map((name) => <option key={name} value={name}>{name}</option>)}
                </select>
              </label>
              <label style={{ display: 'block' }}>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Topic</span>
                <select value={topic} onChange={(e) => setTopic(e.target.value)}>
                  <option value="">All topics</option>
                  {topicsFor.map((name) => <option key={name} value={name}>{name}</option>)}
                </select>
              </label>
              <label style={{ display: 'block' }}>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Difficulty</span>
                <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                  {['mixed', 'beginner', 'intermediate', 'advanced'].map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </label>
              <label style={{ display: 'block' }}>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Questions</span>
                <select value={count} onChange={(e) => setCount(Number(e.target.value))}>
                  {(config.question_counts || [5, 10, 15, 20]).map((n) => (
                    <option key={n} value={n}>{n} questions</option>
                  ))}
                </select>
              </label>
              <label style={{ display: 'block' }}>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Time limit</span>
                <select value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
                  {DURATIONS.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
                </select>
              </label>
            </div>

            {config.weak_topics?.length > 0 && (
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.82rem', marginTop: '1rem' }}>
                Stored weak topics: {config.weak_topics.slice(0, 5).map((w) => `${w.subject} · ${w.topic}`).join(', ')}
              </p>
            )}

            <div className="flex justify-between items-center" style={{ marginTop: '1.35rem', gap: '1rem', flexWrap: 'wrap' }}>
              <span className="flex items-center gap-4" style={{ color: 'var(--text-secondary)', fontSize: '0.82rem' }}>
                <Clock size={14} /> {duration ? 'Auto-submits when the timer ends' : 'No countdown for this attempt'}
              </span>
              <button onClick={start} disabled={busy} className="flex items-center justify-between" style={{ width: 'auto', minWidth: 210, background: 'var(--secondary)' }}>
                {busy ? 'Building quiz…' : 'Start assessment'} <Play size={16} />
              </button>
            </div>
          </div>
        </>
      )}
    </SidekickShell>
  );
}
