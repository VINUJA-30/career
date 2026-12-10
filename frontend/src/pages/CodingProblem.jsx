import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { AlertCircle, Play, Send, RotateCcw, ChevronLeft, Terminal, Loader2 } from 'lucide-react';

const VERDICT = {
  accepted: { label: 'Accepted', color: '#10b981' },
  wrong_answer: { label: 'Wrong Answer', color: '#ef4444' },
  runtime_error: { label: 'Runtime Error', color: '#f97316' },
  compilation_error: { label: 'Compilation Error', color: '#f97316' },
  time_limit_exceeded: { label: 'Time Limit Exceeded', color: '#a855f7' },
  memory_limit_exceeded: { label: 'Memory Limit Exceeded', color: '#a855f7' },
  ran: { label: 'Ran successfully', color: '#38bdf8' },
  unavailable: { label: 'Execution unavailable', color: '#f59e0b' },
};

const LANGUAGE_LABEL = { python: 'Python 3', java: 'Java', c: 'C' };

export default function CodingProblem() {
  const { key } = useParams();
  const navigate = useNavigate();
  const [problem, setProblem] = useState(null);
  const [languages, setLanguages] = useState({});
  const [code, setCode] = useState('');
  const [language, setLanguage] = useState('python');
  const [customInput, setCustomInput] = useState('');
  const [showCustom, setShowCustom] = useState(false);
  const [result, setResult] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get(`/api/rounds/coding/problems/${key}`);
        setProblem(res.data);
        const langs = res.data.languages || {};
        setLanguages(langs);
        const usable = Object.keys(langs).filter((name) => {
          const info = langs[name];
          return typeof info === 'boolean' ? info : info?.available !== false;
        });
        const preferred = usable.includes('python') ? 'python' : usable[0] || 'python';
        setLanguage(preferred);
        setCode(res.data.starter_code?.[preferred] || '');
      } catch (err) {
        setError(err.response?.data?.error || 'Problem not found.');
      }
      setLoading(false);
    };
    load();
  }, [key]);

  const usableLanguages = useMemo(
    () => Object.keys(languages).filter((name) => {
      const info = languages[name];
      return typeof info === 'boolean' ? info : info?.available !== false;
    }),
    [languages],
  );

  const switchLanguage = (next) => {
    setLanguage(next);
    setCode(problem?.starter_code?.[next] || '');
    setResult(null);
    setAnalysis(null);
  };

  const reset = () => {
    setCode(problem?.starter_code?.[language] || '');
    setResult(null);
    setAnalysis(null);
  };

  const execute = async (mode) => {
    setRunning(true);
    setError('');
    setResult(null);
    setAnalysis(null);
    try {
      const payload = { problem_key: key, language, code };
      if (mode === 'run' && showCustom && customInput) payload.custom_input = customInput;
      const res = await apiClient.post(`/api/rounds/coding/${mode}`, payload);
      setResult(res.data.result || res.data);
      setAnalysis(res.data.analysis || null);
      if (res.data.problem) setProblem((prev) => ({ ...prev, ...res.data.problem }));
    } catch (err) {
      setError(err.response?.data?.error || 'Execution failed.');
    }
    setRunning(false);
  };

  const onKeyDown = (e) => {
    if (e.key !== 'Tab') return;
    e.preventDefault();
    const el = e.target;
    const start = el.selectionStart;
    const next = `${code.slice(0, start)}    ${code.slice(el.selectionEnd)}`;
    setCode(next);
    requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = start + 4; });
  };

  const verdict = result ? (VERDICT[result.status] || { label: result.status, color: '#94a3b8' }) : null;

  return (
    <SidekickShell
      title={problem ? problem.title : 'Round 2 · Coding problem'}
      subtitle={problem ? `${problem.topic} · ${problem.difficulty} · ${problem.test_count ?? ''} test cases` : ''}
      actions={(
        <button onClick={() => navigate('/rounds/coding')} className="flex items-center gap-4" style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>
          <ChevronLeft size={15} /> All problems
        </button>
      )}
    >
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading problem…</p>}

      {problem && (
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1.15fr)', gap: '1rem', marginTop: '1rem', alignItems: 'start' }}>
          <div className="glass-card" style={{ padding: '1.25rem' }}>
            <p style={{ fontSize: '0.9rem', lineHeight: 1.65, whiteSpace: 'pre-wrap' }}>{problem.description}</p>
            {problem.input_format && (
              <>
                <h4 style={{ fontSize: '0.85rem', marginBottom: '0.25rem' }}>Input format</h4>
                <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', whiteSpace: 'pre-wrap', marginTop: 0 }}>{problem.input_format}</p>
              </>
            )}
            {problem.output_format && (
              <>
                <h4 style={{ fontSize: '0.85rem', marginBottom: '0.25rem' }}>Output format</h4>
                <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', whiteSpace: 'pre-wrap', marginTop: 0 }}>{problem.output_format}</p>
              </>
            )}
            {problem.constraints && (
              <>
                <h4 style={{ fontSize: '0.85rem', marginBottom: '0.25rem' }}>Constraints</h4>
                <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', whiteSpace: 'pre-wrap', marginTop: 0 }}>{problem.constraints}</p>
              </>
            )}
            {(problem.examples || []).map((ex, i) => (
              <div key={i} style={{ marginTop: '0.6rem', background: 'rgba(15,23,42,0.6)', border: '1px solid var(--surface-border)', borderRadius: 8, padding: '0.6rem 0.75rem' }}>
                <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--text-secondary)' }}>Example {i + 1}</p>
                <pre style={{ margin: '0.25rem 0', fontSize: '0.8rem', whiteSpace: 'pre-wrap' }}>Input: {ex.input}
Output: {ex.output}</pre>
                {ex.explanation && <p style={{ margin: 0, fontSize: '0.78rem', color: 'var(--text-secondary)' }}>{ex.explanation}</p>}
              </div>
            ))}
            {problem.submissions?.length > 0 && (
              <>
                <h4 style={{ fontSize: '0.85rem', marginTop: '1rem' }}>Your previous submissions</h4>
                {problem.submissions.slice(0, 5).map((s) => (
                  <p key={s.id} style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', margin: '0.15rem 0' }}>
                    {(VERDICT[s.status] || { label: s.status }).label} · {s.passed}/{s.total} · {s.language} · {new Date(s.created_at).toLocaleString()}
                  </p>
                ))}
              </>
            )}
          </div>

          <div>
            <div className="glass-card" style={{ padding: '1rem' }}>
              <div className="flex justify-between items-center" style={{ gap: '0.5rem', marginBottom: '0.6rem', flexWrap: 'wrap' }}>
                <select value={language} onChange={(e) => switchLanguage(e.target.value)} style={{ width: 'auto', minWidth: 130 }}>
                  {(usableLanguages.length ? usableLanguages : Object.keys(problem.starter_code || {})).map((name) => (
                    <option key={name} value={name}>{LANGUAGE_LABEL[name] || name}</option>
                  ))}
                </select>
                <div className="flex" style={{ gap: '0.4rem' }}>
                  <button onClick={reset} className="flex items-center gap-4" style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', fontSize: '0.82rem' }}>
                    <RotateCcw size={14} /> Reset
                  </button>
                  <button onClick={() => execute('run')} disabled={running} className="flex items-center gap-4" style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', fontSize: '0.82rem' }}>
                    {running ? <Loader2 size={14} className="spin" /> : <Play size={14} />} Run
                  </button>
                  <button onClick={() => execute('submit')} disabled={running} className="flex items-center gap-4" style={{ width: 'auto', background: 'var(--secondary)', fontSize: '0.82rem' }}>
                    {running ? <Loader2 size={14} className="spin" /> : <Send size={14} />} Submit
                  </button>
                </div>
              </div>

              <textarea
                value={code}
                onChange={(e) => setCode(e.target.value)}
                onKeyDown={onKeyDown}
                spellCheck={false}
                rows={18}
                style={{
                  width: '100%',
                  fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
                  fontSize: '0.82rem',
                  lineHeight: 1.55,
                  background: '#0b1120',
                  color: '#e2e8f0',
                  border: '1px solid var(--surface-border)',
                  borderRadius: 8,
                  padding: '0.75rem',
                  resize: 'vertical',
                  tabSize: 4,
                }}
              />

              <label className="flex items-center gap-4" style={{ fontSize: '0.8rem', marginTop: '0.6rem', color: 'var(--text-secondary)' }}>
                <input type="checkbox" checked={showCustom} onChange={(e) => setShowCustom(e.target.checked)} style={{ width: 'auto' }} />
                Custom input
              </label>
              {showCustom && (
                <textarea
                  value={customInput}
                  onChange={(e) => setCustomInput(e.target.value)}
                  rows={3}
                  placeholder="stdin for your custom run"
                  style={{ width: '100%', marginTop: '0.4rem', fontFamily: 'ui-monospace, monospace', fontSize: '0.8rem' }}
                />
              )}
            </div>

            {result && (
              <div className="glass-card" style={{ padding: '1rem', marginTop: '0.75rem', borderLeft: `3px solid ${verdict.color}` }}>
                <div className="flex justify-between items-center" style={{ marginBottom: '0.4rem' }}>
                  <strong style={{ color: verdict.color }}>{verdict.label}</strong>
                  {result.total !== undefined && (
                    <span style={{ fontSize: '0.85rem' }}>{result.passed}/{result.total} test cases passed</span>
                  )}
                </div>
                {(result.runtime_ms !== undefined || result.memory_kb !== undefined) && (
                  <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '0 0 0.5rem 0' }}>
                    {result.runtime_ms !== undefined ? `Runtime: ${result.runtime_ms} ms` : ''}
                    {result.memory_kb !== undefined ? ` · Memory: ${(result.memory_kb / 1024).toFixed(1)} MB` : ''}
                  </p>
                )}
                {result.compile_output && (
                  <pre style={{ fontSize: '0.78rem', whiteSpace: 'pre-wrap', color: '#fca5a5', background: 'rgba(15,23,42,0.7)', padding: '0.5rem', borderRadius: 6 }}>
                    {result.compile_output}
                  </pre>
                )}
                {(result.cases || []).map((c, i) => (
                  <div key={i} style={{ fontSize: '0.78rem', marginBottom: '0.35rem' }}>
                    <span style={{ color: c.passed ? '#10b981' : '#ef4444' }}>
                      {c.passed ? '✓' : '✗'} {c.name || c.label || `Test ${i + 1}`}{c.hidden ? ' (hidden)' : ''}
                    </span>
                    {!c.hidden && c.passed === false && (
                      <pre style={{ margin: '0.2rem 0 0 0', whiteSpace: 'pre-wrap', color: 'var(--text-secondary)' }}>
                        {c.stdout !== undefined ? `got: ${c.stdout || '(no output)'}\n` : ''}
                        {c.expected !== undefined ? `expected: ${c.expected}\n` : ''}
                        {c.error ? `error: ${c.error}` : ''}
                      </pre>
                    )}
                  </div>
                ))}
                {result.stdout !== undefined && (
                  <pre style={{ fontSize: '0.78rem', whiteSpace: 'pre-wrap', background: 'rgba(15,23,42,0.7)', padding: '0.5rem', borderRadius: 6 }}>
                    {result.stdout || '(no output)'}
                  </pre>
                )}
                {result.stderr && (
                  <pre style={{ fontSize: '0.78rem', whiteSpace: 'pre-wrap', color: '#fca5a5' }}>{result.stderr}</pre>
                )}
                {analysis && (
                  <div style={{ marginTop: '0.6rem', borderTop: '1px solid var(--surface-border)', paddingTop: '0.5rem' }}>
                    <strong style={{ fontSize: '0.82rem' }}>Code review</strong>
                    {Array.isArray(analysis.notes) && analysis.notes.map((n, i) => (
                      <p key={i} style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>• {n}</p>
                    ))}
                    {analysis.complexity && (
                      <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>Complexity: {analysis.complexity}</p>
                    )}
                    {Array.isArray(analysis.suggestions) && analysis.suggestions.map((n, i) => (
                      <p key={i} style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>→ {n}</p>
                    ))}
                  </div>
                )}
                {result.recommended?.length > 0 && (
                  <div style={{ marginTop: '0.6rem' }}>
                    <strong style={{ fontSize: '0.82rem' }}>Practice next</strong>
                    {result.recommended.map((p) => (
                      <button key={p.key} onClick={() => navigate(`/rounds/coding/${p.key}`)} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', fontSize: '0.78rem', margin: '0.25rem 0.3rem 0 0' }}>
                        {p.title}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            <p className="flex items-center gap-4" style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '0.6rem' }}>
              <Terminal size={13} /> Run executes your code against the sample cases; Submit executes the full suite in an isolated, resource-limited sandbox. Hidden cases stay hidden.
            </p>
          </div>
        </div>
      )}
    </SidekickShell>
  );
}
