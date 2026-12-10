import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import SidekickShell from '../components/SidekickShell';
import { ListChecks, Code2, Cpu, MessagesSquare, AlertCircle, Sparkles, ArrowRight } from 'lucide-react';

const ROUNDS = [
  {
    key: 'quiz',
    path: '/rounds/quiz',
    title: 'Round 1 · Quiz & Aptitude Assessment',
    blurb: 'Timed MCQ assessment: aptitude, technical and resume-based question sets with a question navigator and mark-for-review.',
    icon: ListChecks,
    accent: '#6366f1',
    details: ['One question at a time', 'Countdown timer + auto-submit', 'Topic-wise scoring and explanations'],
  },
  {
    key: 'coding',
    path: '/rounds/coding',
    title: 'Round 2 · Coding Assessment',
    blurb: 'LeetCode-style problems with a real code editor, language choice and actual execution against sample and hidden test cases.',
    icon: Code2,
    accent: '#10b981',
    details: ['Python / Java / C execution', 'Run and Submit with real verdicts', 'Runtime, memory and per-case results'],
  },
  {
    key: 'technical',
    path: '/rounds/technical',
    title: 'Round 3 · Technical Interview',
    blurb: 'One technical question at a time with typed answers, rubric feedback and follow-up questions that adapt to your response.',
    icon: Cpu,
    accent: '#f59e0b',
    details: ['Concept questions from your resume or role', 'Per-answer feedback and improved answer', 'Adaptive follow-ups on weak answers'],
  },
  {
    key: 'hr',
    path: '/rounds/hr',
    title: 'Round 4 · HR Interview',
    blurb: 'Conversational behavioural interview: communication, structure, professionalism and situational judgement — no multiple choice.',
    icon: MessagesSquare,
    accent: '#ec4899',
    details: ['Situational and behavioural questions', 'Conversational follow-ups', 'HR report with strengths and improvements'],
  },
];

export default function RoundsHub() {
  const navigate = useNavigate();
  const [config, setConfig] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try {
        const res = await apiClient.get('/api/rounds/quiz/config');
        setConfig(res.data);
      } catch (err) {
        setError(err.response?.data?.error || 'Could not load round configuration.');
      }
    };
    load();
  }, []);

  const recommendation = config?.recommendation;
  const weak = config?.weak_topics || [];

  return (
    <SidekickShell title="Four interview rounds" subtitle="Each round is a different assessment experience. All of them feed the same Sidekick memory.">
      {error && (
        <p className="flex items-center gap-4" style={{ color: '#f87171' }}>
          <AlertCircle size={16} /> {error}
        </p>
      )}

      {(recommendation || weak.length > 0) && (
        <div className="glass-card" style={{ padding: '1.1rem 1.25rem', marginTop: '1rem', borderLeft: '4px solid var(--secondary)' }}>
          <div className="flex items-center gap-4" style={{ marginBottom: '0.35rem' }}>
            <Sparkles size={17} /> <strong>Sidekick suggests</strong>
          </div>
          {recommendation ? (
            <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
              {recommendation.reason || `${recommendation.subject} needs practice.`}{' '}
              {recommendation.subject ? `→ ${recommendation.subject}` : ''}
            </p>
          ) : (
            <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
              Weak topics stored from your history: {weak.slice(0, 4).map((w) => `${w.subject} · ${w.topic}`).join(', ')}
            </p>
          )}
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '1rem', marginTop: '1.25rem' }}>
        {ROUNDS.map(({ key, path, title, blurb, icon: Icon, accent, details }) => (
          <div key={key} className="glass-card" style={{ padding: '1.35rem', display: 'flex', flexDirection: 'column', gap: '0.65rem', borderTop: `3px solid ${accent}` }}>
            <div className="flex items-center gap-4">
              <Icon size={20} color={accent} />
              <strong style={{ fontSize: '1rem' }}>{title}</strong>
            </div>
            <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '0.88rem', lineHeight: 1.55 }}>{blurb}</p>
            <ul style={{ margin: 0, paddingLeft: '1.1rem', color: 'var(--text-secondary)', fontSize: '0.8rem', lineHeight: 1.7 }}>
              {details.map((d) => <li key={d}>{d}</li>)}
            </ul>
            <button
              onClick={() => navigate(path)}
              className="flex items-center justify-between"
              style={{ width: '100%', marginTop: 'auto', background: accent }}
            >
              Open round <ArrowRight size={16} />
            </button>
          </div>
        ))}
      </div>
    </SidekickShell>
  );
}
