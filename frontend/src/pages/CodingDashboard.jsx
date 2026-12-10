import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { AlertCircle, Code2, CheckCircle2, Circle, Sparkles, Terminal } from 'lucide-react';

const difficultyColor = (value) => {
  const d = String(value || '').toLowerCase();
  if (d === 'easy') return '#10b981';
  if (d === 'medium') return '#f59e0b';
  return '#ef4444';
};

export default function CodingDashboard() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [mode, setMode] = useState('general');
  const [topic, setTopic] = useState('');
  const [difficulty, setDifficulty] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const params = { mode };
      if (topic) params.topic = topic;
      if (difficulty) params.difficulty = difficulty;
      const res = await apiClient.get('/api/rounds/coding/problems', { params });
      setData(res.data);
    } catch (err) {
      setError(err.response?.data?.error || 'Could not load coding problems.');
      setData(null);
    }
    setLoading(false);
  };

  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [mode, topic, difficulty]);

  const languages = Object.entries(data?.languages || {}).map(([name, info]) => ({
    name,
    available: typeof info === 'boolean' ? info : info?.available !== false,
  }));

  return (
    <SidekickShell title="Round 2 · Coding assessment" subtitle="Real code execution: every verdict below comes from running your code against the problem's test cases.">
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}

      <div className="glass-card" style={{ padding: '1rem 1.25rem', marginTop: '1rem' }}>
        <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
          {['general', 'resume'].map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              style={{
                width: 'auto',
                background: mode === m ? 'var(--primary)' : 'transparent',
                border: '1px solid var(--surface-border)',
              }}
            >
              {m === 'resume' ? 'Resume-based' : 'General'}
            </button>
          ))}
          <select value={topic} onChange={(e) => setTopic(e.target.value)} style={{ width: 'auto', minWidth: 150 }}>
            <option value="">All topics</option>
            {(data?.topics || []).map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)} style={{ width: 'auto', minWidth: 130 }}>
            <option value="">Any difficulty</option>
            {['easy', 'medium', 'hard'].map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
          <span className="flex items-center gap-4" style={{ marginLeft: 'auto', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
            <Terminal size={14} />
            {languages.length
              ? `Execution: ${languages.map((l) => `${l.name}${l.available ? '' : ' (unavailable)'}`).join(', ')}`
              : 'Checking execution environment…'}
          </span>
        </div>
      </div>

      {loading && <p style={{ color: 'var(--text-secondary)', marginTop: '1rem' }}>Loading problems…</p>}

      {data?.recommended?.length > 0 && (
        <div className="glass-card" style={{ padding: '1.15rem', marginTop: '1rem', borderLeft: '4px solid var(--secondary)' }}>
          <div className="flex items-center gap-4" style={{ marginBottom: '0.5rem' }}>
            <Sparkles size={17} /> <strong>Recommended practice</strong>
          </div>
          <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
            {data.recommended.map((p) => (
              <button
                key={p.key}
                onClick={() => navigate(`/rounds/coding/${p.key}`)}
                style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', fontSize: '0.82rem' }}
                title={p.reason}
              >
                {p.title} · {p.topic} · {p.difficulty}
              </button>
            ))}
          </div>
          {data.recommended[0]?.reason && (
            <p style={{ margin: '0.6rem 0 0 0', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{data.recommended[0].reason}</p>
          )}
        </div>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem', marginTop: '1rem' }}>
        {(data?.problems || []).map((p) => (
          <button
            key={p.key}
            onClick={() => navigate(`/rounds/coding/${p.key}`)}
            className="glass-card"
            style={{
              textAlign: 'left',
              padding: '0.95rem 1.1rem',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '0.75rem',
              background: 'rgba(15,23,42,0.5)',
              border: '1px solid var(--surface-border)',
              fontWeight: 400,
              width: '100%',
            }}
          >
            <span className="flex items-center gap-4" style={{ gap: '0.6rem' }}>
              {p.solved ? <CheckCircle2 size={16} color="#10b981" /> : <Circle size={16} color="#64748b" />}
              <span>
                <strong style={{ fontSize: '0.92rem' }}>{p.title}</strong>
                <span style={{ display: 'block', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                  {p.topic} · {p.test_count ?? p.tests ?? ''} {p.test_count ? 'test cases' : ''}
                  {p.attempts ? ` · ${p.attempts} attempt${p.attempts === 1 ? '' : 's'}` : ''}
                  {p.best_status ? ` · best: ${String(p.best_status).replace(/_/g, ' ')}` : ''}
                </span>
              </span>
            </span>
            <span className="flex items-center gap-4" style={{ gap: '0.5rem' }}>
              <span style={{ fontSize: '0.78rem', color: difficultyColor(p.difficulty), textTransform: 'capitalize' }}>{p.difficulty}</span>
              <Code2 size={15} color="var(--text-secondary)" />
            </span>
          </button>
        ))}
      </div>

      {!loading && data?.problems?.length === 0 && (
        <p style={{ color: 'var(--text-secondary)', marginTop: '1rem' }}>
          No problems match these filters. Try clearing the topic or switching to General mode.
        </p>
      )}
    </SidekickShell>
  );
}
