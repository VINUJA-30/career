import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { Trash2, Save, AlertCircle } from 'lucide-react';

const SUBJECTS = ['Python', 'Java', 'SQL', 'DBMS', 'Data Structures', 'Aptitude', 'AI and Machine Learning'];

const EMPTY = {
  career_goal: '',
  target_role: '',
  experience_level: 'fresher',
  focus_subjects: [],
  weekly_minutes: 300,
  learning_style: 'practice',
  difficulty_preference: 'auto',
};

export default function LearnerProfile() {
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY);
  const [memory, setMemory] = useState([]);
  const [weakAreas, setWeakAreas] = useState([]);
  const [strongAreas, setStrongAreas] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const apply = (data) => {
    const p = data.profile || {};
    setForm({
      career_goal: p.career_goal || '',
      target_role: p.target_role || '',
      experience_level: p.experience_level || 'fresher',
      focus_subjects: p.focus_subjects || [],
      weekly_minutes: p.weekly_minutes || 300,
      learning_style: p.learning_style || 'practice',
      difficulty_preference: p.difficulty_preference || 'auto',
    });
    setMemory(data.memory || []);
    setWeakAreas(data.weak_areas || []);
    setStrongAreas(data.strong_areas || []);
  };

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get('/api/sidekick/profile');
        apply(res.data);
      } catch (err) {
        setError('Could not load your learning profile.');
      }
      setLoading(false);
    };
    load();
  }, []);

  const toggleSubject = (name) => {
    setForm((prev) => ({
      ...prev,
      focus_subjects: prev.focus_subjects.includes(name)
        ? prev.focus_subjects.filter((s) => s !== name)
        : [...prev.focus_subjects, name],
    }));
  };

  const save = async () => {
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const res = await apiClient.put('/api/sidekick/profile', {
        ...form,
        weekly_minutes: Number(form.weekly_minutes) || null,
      });
      apply(res.data);
      setNotice('Preferences saved. Future plans and recommendations use them.');
    } catch (err) {
      setError(err.response?.data?.error || 'Could not save your preferences.');
    }
    setSaving(false);
  };

  const forget = async (id) => {
    try {
      const res = await apiClient.delete(`/api/sidekick/memory/${id}`);
      setMemory(res.data.memory || []);
      setNotice('Memory removed.');
    } catch (err) {
      setError('Could not remove that memory.');
    }
  };

  return (
    <SidekickShell
      title="Learning profile & memory"
      subtitle="Everything here is stored in the database and reused in later sessions. Correct anything that is wrong."
      actions={<button onClick={() => navigate('/sidekick')} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)' }}>Back to chat</button>}
    >
      {error && <p className="flex items-center gap-4" style={{ color: '#f87171' }}><AlertCircle size={16} /> {error}</p>}
      {notice && <p style={{ color: 'var(--secondary)' }}>{notice}</p>}

      <div className="grid" style={{ gridTemplateColumns: '3fr 2fr', gap: '1.5rem', marginTop: '1rem' }}>
        <div className="glass-card">
          <h3 style={{ marginTop: 0 }}>Preferences</h3>
          {loading ? <p style={{ color: 'var(--text-secondary)' }}>Loading…</p> : (
            <div>
              <label>Career goal</label>
              <input
                value={form.career_goal}
                onChange={(e) => setForm({ ...form, career_goal: e.target.value })}
                placeholder="Prepare for a Python developer interview"
              />

              <label>Target role</label>
              <input
                value={form.target_role}
                onChange={(e) => setForm({ ...form, target_role: e.target.value })}
                placeholder="Python Developer"
              />

              <label>Experience level</label>
              <select value={form.experience_level} onChange={(e) => setForm({ ...form, experience_level: e.target.value })}>
                <option value="fresher">Fresher</option>
                <option value="intermediate">Intermediate</option>
                <option value="experienced">Experienced</option>
              </select>

              <label>Subjects to focus on</label>
              <div className="flex" style={{ gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1.25rem' }}>
                {SUBJECTS.map((s) => {
                  const on = form.focus_subjects.includes(s);
                  return (
                    <button
                      key={s}
                      type="button"
                      onClick={() => toggleSubject(s)}
                      style={{
                        width: 'auto', fontSize: '0.8rem', padding: '0.35rem 0.7rem',
                        background: on ? 'var(--primary)' : 'transparent',
                        border: '1px solid var(--surface-border)',
                      }}
                    >
                      {s}
                    </button>
                  );
                })}
              </div>

              <label>Weekly practice time (minutes)</label>
              <input
                type="number"
                min="30"
                max="3000"
                value={form.weekly_minutes}
                onChange={(e) => setForm({ ...form, weekly_minutes: e.target.value })}
              />

              <label>Preferred learning style</label>
              <select value={form.learning_style} onChange={(e) => setForm({ ...form, learning_style: e.target.value })}>
                <option value="video">Video</option>
                <option value="practice">Hands-on practice</option>
                <option value="reading">Reading</option>
                <option value="quiz">Quizzes</option>
                <option value="mixed">Mixed</option>
              </select>

              <label>Preferred difficulty</label>
              <select value={form.difficulty_preference} onChange={(e) => setForm({ ...form, difficulty_preference: e.target.value })}>
                <option value="auto">Let the Sidekick decide</option>
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
              </select>

              <button onClick={save} disabled={saving} className="flex items-center justify-between">
                {saving ? 'Saving…' : 'Save preferences'} <Save size={16} />
              </button>
            </div>
          )}
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          <div className="glass-card" style={{ padding: '1.25rem' }}>
            <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Weak areas (from real attempts)</h3>
            {weakAreas.length === 0 ? (
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>No evidence yet — take a quiz.</p>
            ) : (
              <ul style={{ paddingLeft: '1rem', fontSize: '0.85rem' }}>
                {weakAreas.map((w) => (
                  <li key={`${w.subject}-${w.topic}`}>
                    {w.subject} · {w.topic} — {w.accuracy_pct}% ({w.questions_answered} q)
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="glass-card" style={{ padding: '1.25rem' }}>
            <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Strong areas</h3>
            {strongAreas.length === 0 ? (
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>Not enough evidence yet.</p>
            ) : (
              <ul style={{ paddingLeft: '1rem', fontSize: '0.85rem' }}>
                {strongAreas.map((w) => (
                  <li key={`${w.subject}-${w.topic}`}>{w.subject} · {w.topic} — {w.accuracy_pct}%</li>
                ))}
              </ul>
            )}
          </div>

          <div className="glass-card" style={{ padding: '1.25rem' }}>
            <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Stored memory ({memory.length})</h3>
            <div style={{ maxHeight: '320px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {memory.length === 0 && <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>Nothing stored yet.</p>}
              {memory.map((m) => (
                <div key={m.id} style={{ border: '1px solid var(--surface-border)', borderRadius: 8, padding: '0.5rem 0.6rem', fontSize: '0.78rem' }}>
                  <div className="flex justify-between items-center" style={{ gap: '0.5rem' }}>
                    <strong>{m.memory_type} · {m.key}</strong>
                    <button
                      onClick={() => forget(m.id)}
                      style={{ width: 'auto', background: 'transparent', border: 'none', padding: '0.15rem', color: '#f87171' }}
                      aria-label={`Forget ${m.key}`}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                  <div style={{ color: 'var(--text-secondary)' }}>{String(m.content).slice(0, 140)}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </SidekickShell>
  );
}
