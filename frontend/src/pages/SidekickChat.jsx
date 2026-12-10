import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { Bot, Send, User, Sparkles, RefreshCw, AlertCircle } from 'lucide-react';

const STARTERS = [
  'I want to prepare for a Python developer interview.',
  'I find functions difficult, give me easier questions.',
  'Show me my weak areas and what to do next.',
];

export default function SidekickChat() {
  const navigate = useNavigate();
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [quickReplies, setQuickReplies] = useState([]);
  const [actions, setActions] = useState([]);
  const [sessionId, setSessionId] = useState(null);
  const [sessionNumber, setSessionNumber] = useState(null);
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const bottomRef = useRef(null);

  const scrollDown = () => {
    if (bottomRef.current) bottomRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' });
  };

  const loadHistory = async () => {
    try {
      const [history, dash] = await Promise.all([
        apiClient.get('/api/sidekick/chat/history'),
        apiClient.get('/api/sidekick/dashboard'),
      ]);
      const rows = history.data.messages || [];
      setMessages(rows.map((m) => ({ role: m.role, content: m.content })));
      setProfile(dash.data.profile || null);
      setSessionId(dash.data.session?.id || null);
      setSessionNumber(dash.data.session?.session_number || null);
      if (rows.length === 0) {
        setQuickReplies(STARTERS);
      }
    } catch (err) {
      setError('Could not load your Sidekick conversation.');
    }
    setLoading(false);
  };

  useEffect(() => {
    loadHistory();
  }, []);

  useEffect(scrollDown, [messages, sending]);

  const send = async (text) => {
    const message = (text ?? input).trim();
    if (!message || sending) return;
    setInput('');
    setError('');
    setQuickReplies([]);
    setMessages((prev) => [...prev, { role: 'user', content: message }]);
    setSending(true);
    try {
      const res = await apiClient.post('/api/sidekick/chat', {
        message,
        session_id: sessionId,
      });
      const data = res.data;
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: data.reply, updates: data.memory_updates || [] },
      ]);
      setQuickReplies(data.quick_replies || []);
      setActions(data.actions || []);
      setProfile(data.profile || null);
      if (data.session_id) setSessionId(data.session_id);
      if (data.session_number) setSessionNumber(data.session_number);
    } catch (err) {
      const msg = err.response?.data?.error || err.response?.data?.message || 'The Sidekick could not respond.';
      setError(msg);
    }
    setSending(false);
  };

  const newSession = async () => {
    setSending(true);
    try {
      const res = await apiClient.post('/api/sidekick/session', {});
      setSessionId(res.data.session?.id || null);
      setSessionNumber(res.data.session?.session_number || null);
      setMessages([]);
      setActions([]);
      setQuickReplies(STARTERS);
    } catch (err) {
      setError('Could not start a new session.');
    }
    setSending(false);
  };

  const known = profile
    ? [
        ['Goal', profile.career_goal],
        ['Level', profile.experience_level],
        ['Weekly minutes', profile.weekly_minutes],
        ['Subjects', (profile.focus_subjects || []).join(', ')],
      ].filter(([, v]) => v !== null && v !== undefined && v !== '')
    : [];

  return (
    <SidekickShell
      title="Sidekick"
      actions={
        <button
          onClick={newSession}
          style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', display: 'flex', alignItems: 'center', gap: '6px' }}
        >
          <RefreshCw size={16} /> New session
        </button>
      }
    >
      <div className="grid" style={{ gridTemplateColumns: '2fr 1fr', gap: '1.5rem', marginTop: '1.5rem' }}>
        <div className="glass-card" style={{ padding: '1.25rem', display: 'flex', flexDirection: 'column', minHeight: '520px' }}>
          <div className="flex items-center gap-4" style={{ borderBottom: '1px solid var(--surface-border)', paddingBottom: '0.75rem' }}>
            <Sparkles size={18} />
            <strong>Sidekick chat</strong>
            {sessionNumber && (
              <span style={{ marginLeft: 'auto', fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                Session {sessionNumber}
              </span>
            )}
          </div>

          <div style={{ flex: 1, overflowY: 'auto', padding: '1rem 0', display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
            {loading && <p style={{ color: 'var(--text-secondary)' }}>Loading conversation…</p>}
            {!loading && messages.length === 0 && (
              <p style={{ color: 'var(--text-secondary)' }}>
                Tell me your career goal and I will ask what I need before building your plan.
              </p>
            )}
            {messages.map((m, i) => (
              <div
                key={`${m.role}-${i}`}
                style={{
                  display: 'flex',
                  gap: '0.6rem',
                  alignItems: 'flex-start',
                  flexDirection: m.role === 'user' ? 'row-reverse' : 'row',
                }}
              >
                <div
                  style={{
                    width: 28, height: 28, borderRadius: 8, flexShrink: 0,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    background: m.role === 'user' ? 'rgba(79,70,229,0.25)' : 'rgba(16,185,129,0.2)',
                  }}
                >
                  {m.role === 'user' ? <User size={15} /> : <Bot size={15} />}
                </div>
                <div
                  style={{
                    background: m.role === 'user' ? 'rgba(79,70,229,0.16)' : 'rgba(15,23,42,0.85)',
                    border: '1px solid var(--surface-border)',
                    borderRadius: 12,
                    padding: '0.7rem 0.9rem',
                    maxWidth: '78%',
                    whiteSpace: 'pre-wrap',
                    fontSize: '0.94rem',
                    lineHeight: 1.55,
                  }}
                >
                  {m.content}
                  {m.updates?.length > 0 && (
                    <div style={{ marginTop: '0.5rem', fontSize: '0.72rem', color: 'var(--secondary)' }}>
                      Remembered: {m.updates.map((u) => `${u.type}=${u.after}`).join(', ')}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {sending && <p style={{ color: 'var(--text-secondary)' }}>Sidekick is thinking…</p>}
            <div ref={bottomRef} />
          </div>

          {error && (
            <p className="flex items-center gap-4" style={{ color: '#f87171', fontSize: '0.85rem', margin: '0 0 0.5rem 0' }}>
              <AlertCircle size={15} /> {error}
            </p>
          )}

          {quickReplies.length > 0 && (
            <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.6rem' }}>
              {quickReplies.map((q) => (
                <button
                  key={q}
                  onClick={() => send(q)}
                  style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', fontSize: '0.8rem', padding: '0.35rem 0.7rem' }}
                >
                  {q}
                </button>
              ))}
            </div>
          )}

          <form
            onSubmit={(e) => { e.preventDefault(); send(); }}
            className="flex"
            style={{ gap: '0.5rem', alignItems: 'center' }}
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Type your answer…"
              style={{ margin: 0 }}
              aria-label="Message the Sidekick"
            />
            <button type="submit" style={{ width: 'auto' }} disabled={sending}>
              <Send size={16} />
            </button>
          </form>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          <div className="glass-card" style={{ padding: '1.25rem' }}>
            <h3 style={{ marginTop: 0, fontSize: '1rem' }}>What I remember</h3>
            {known.length === 0 && <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>Nothing yet — I will ask.</p>}
            <ul style={{ paddingLeft: '1rem', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
              {known.map(([label, value]) => (
                <li key={label}><strong style={{ color: 'var(--text-primary)' }}>{label}:</strong> {value}</li>
              ))}
            </ul>
            <button onClick={() => navigate('/profile')} style={{ fontSize: '0.85rem' }}>
              Review or correct memory
            </button>
          </div>

          {actions.length > 0 && (
            <div className="glass-card" style={{ padding: '1.25rem' }}>
              <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Next steps</h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                {actions.map((a, i) => (
                  <button
                    key={`${a.type}-${i}`}
                    onClick={() => navigate(a.path || '/sidekick')}
                    style={{ fontSize: '0.85rem' }}
                  >
                    {a.label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </SidekickShell>
  );
}
