import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import apiClient from '../api';
import { 
  FileText, 
  User, 
  Calendar, 
  Award, 
  CheckCircle2, 
  Clock, 
  TrendingUp,
  ChevronDown,
  ChevronUp,
  BrainCircuit,
  Lightbulb,
  AlertTriangle
} from 'lucide-react';

export default function Report() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expandedQuestion, setExpandedQuestion] = useState(null);

  useEffect(() => {
    const fetchReport = async () => {
      try {
        const res = await apiClient.get(`/api/reports/${id}`);
        setReport(res.data);
      } catch (err) {
        console.error(err);
      }
      setLoading(false);
    };
    fetchReport();
  }, [id]);

  if (loading) return <div className="container text-center mt-4"><h3>AI is compiling your report...</h3></div>;
  if (!report) return <div className="container text-center mt-4"><h3>Report not found</h3></div>;

  const getClassColor = (cls) => {
    if (cls === 'Strong') return '#10b981';
    if (cls === 'Average') return '#f59e0b';
    return '#ef4444';
  };

  return (
    <div className="container" style={{ maxWidth: '1000px', paddingTop: '2rem', paddingBottom: '4rem' }}>
      <header className="flex justify-between items-center mb-6">
        <button onClick={() => navigate('/dashboard')} style={{ width: 'auto', background: 'transparent', color: 'var(--text-secondary)' }}>
          &larr; Back to Dashboard
        </button>
        <div style={{ background: 'rgba(79, 70, 229, 0.1)', padding: '0.4rem 1rem', borderRadius: '20px', fontSize: '0.8rem', color: 'var(--primary)', border: '1px solid var(--surface-border)' }}>
          Session ID: #{report.id}
        </div>
      </header>

      {/* Main Header / Classification */}
      <div className="glass-card mb-6" style={{ background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.9) 0%, rgba(30, 41, 59, 0.8) 100%)', borderTop: `4px solid ${getClassColor(report.performance_class)}` }}>
        <div className="flex justify-between items-start">
          <div>
            <h1 style={{ margin: 0, fontSize: '2.5rem' }}>Interview Performance Report</h1>
            <div className="flex gap-6 mt-4" style={{ color: 'var(--text-secondary)' }}>
              <span className="flex items-center gap-2"><User size={16} /> {localStorage.getItem('user_name')}</span>
              <span className="flex items-center gap-2"><FileText size={16} /> {report.type} ({report.mode})</span>
              <span className="flex items-center gap-2"><Calendar size={16} /> {new Date().toLocaleDateString()}</span>
            </div>
          </div>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', marginBottom: '0.5rem', textTransform: 'uppercase' }}>Classification</div>
            <div style={{ fontSize: '1.8rem', fontWeight: 700, color: getClassColor(report.performance_class) }}>
              {report.performance_class}
            </div>
          </div>
        </div>
      </div>

      {/* Key Metrics Grid */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        <div className="glass-card text-center" style={{ padding: '1.5rem' }}>
          <Award size={24} color="var(--primary)" style={{ margin: '0 auto 0.5rem auto' }} />
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>Total Score</div>
          <h2 style={{ margin: 0 }}>{(report.total_score).toFixed(1)}/10</h2>
        </div>
        <div className="glass-card text-center" style={{ padding: '1.5rem' }}>
          <CheckCircle2 size={24} color="#10b981" style={{ margin: '0 auto 0.5rem auto' }} />
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>Attempted</div>
          <h2 style={{ margin: 0 }}>{report.questions.length}/10</h2>
        </div>
        <div className="glass-card text-center" style={{ padding: '1.5rem' }}>
          <Clock size={24} color="#f59e0b" style={{ margin: '0 auto 0.5rem auto' }} />
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>Avg. Response</div>
          <h2 style={{ margin: 0 }}>32s</h2>
        </div>
        <div className="glass-card text-center" style={{ padding: '1.5rem' }}>
          <TrendingUp size={24} color="#8b5cf6" style={{ margin: '0 auto 0.5rem auto' }} />
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>Accuracy</div>
          <h2 style={{ margin: 0 }}>{Math.round((report.total_score / 10) * 100)}%</h2>
        </div>
      </div>

      {/* Strengths & Weaknesses */}
      <div className="grid grid-cols-2 gap-6 mb-6">
        <div className="glass-card" style={{ borderLeft: '4px solid #10b981' }}>
          <h3 className="flex items-center gap-4" style={{ marginTop: 0 }}><BrainCircuit size={20} color="#10b981"/> Key Strengths</h3>
          <ul style={{ paddingLeft: '1.2rem', color: '#cbd5e1' }}>
            {report.strong_areas.map(area => <li key={area} style={{ marginBottom: '0.5rem' }}>{area}</li>)}
          </ul>
        </div>
        <div className="glass-card" style={{ borderLeft: '4px solid #ef4444' }}>
          <h3 className="flex items-center gap-4" style={{ marginTop: 0 }}><AlertTriangle size={20} color="#ef4444"/> Areas for Improvement</h3>
          <ul style={{ paddingLeft: '1.2rem', color: '#cbd5e1' }}>
            {report.weak_areas.map(area => <li key={area} style={{ marginBottom: '0.5rem' }}>{area}</li>)}
          </ul>
        </div>
      </div>

      {/* AI Overall Feedback */}
      <div className="glass-card mb-6" style={{ background: 'rgba(79, 70, 229, 0.05)', border: '1px solid rgba(79, 70, 229, 0.2)' }}>
        <h3 className="flex items-center gap-4" style={{ marginTop: 0 }}><Lightbulb size={20} color="var(--primary)"/> Comprehensive AI Insight</h3>
        <p style={{ lineHeight: '1.7', color: '#e2e8f0' }}>{report.feedback}</p>
      </div>

      {/* Detailed Response Log */}
      <h2 style={{ marginTop: '3rem', marginBottom: '1.5rem' }}>Detailed Response Analysis</h2>
      <div className="grid" style={{ gap: '1rem' }}>
        {report.questions.map((q, idx) => (
          <div key={idx} className="glass-card" style={{ padding: '0', overflow: 'hidden' }}>
            <div 
              className="flex justify-between items-center p-4 cursor-pointer hover:bg-slate-800" 
              onClick={() => setExpandedQuestion(expandedQuestion === idx ? null : idx)}
              style={{ background: expandedQuestion === idx ? 'rgba(255,255,255,0.05)' : 'transparent' }}
            >
              <div className="flex items-center gap-4">
                <span style={{ background: 'var(--primary)', width: '24px', height: '24px', borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.75rem' }}>{idx + 1}</span>
                <span style={{ fontWeight: 500, fontSize: '0.95rem' }}>{q.question.substring(0, 80)}...</span>
              </div>
              <div className="flex items-center gap-6">
                <span style={{ fontWeight: 600, color: q.score >= 7 ? '#10b981' : '#f59e0b' }}>{q.score}/10</span>
                {expandedQuestion === idx ? <ChevronUp size={20} /> : <ChevronDown size={20} />}
              </div>
            </div>
            
            {expandedQuestion === idx && (
              <div style={{ padding: '1.5rem', borderTop: '1px solid var(--surface-border)', background: 'rgba(15, 23, 42, 0.3)' }}>
                <div className="mb-4">
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', textTransform: 'uppercase', marginBottom: '0.5rem' }}>Question</div>
                  <p style={{ margin: 0, color: '#e2e8f0' }}>{q.question}</p>
                </div>
                <div className="mb-4">
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', textTransform: 'uppercase', marginBottom: '0.5rem' }}>Your Response</div>
                  <p style={{ margin: 0, color: '#cbd5e1', fontStyle: 'italic', background: 'rgba(0,0,0,0.2)', padding: '1rem', borderRadius: '8px' }}>{q.answer || "No response provided"}</p>
                </div>
                <div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', textTransform: 'uppercase', marginBottom: '0.5rem' }}>Evaluation Feedback</div>
                  <p style={{ margin: 0, color: '#94a3b8', lineHeight: '1.6' }}>{q.feedback}</p>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      <div style={{ marginTop: '4rem', textAlign: 'center' }}>
        <button onClick={() => window.print()} style={{ width: 'auto', background: 'transparent', border: '1px solid var(--surface-border)', marginRight: '1rem' }}>Download PDF Report</button>
        <button onClick={() => navigate('/dashboard')} style={{ width: 'auto' }}>Return to Dashboard</button>
      </div>
    </div>
  );
}
