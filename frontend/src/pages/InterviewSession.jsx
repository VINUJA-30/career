import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import { Play, Check, XCircle, Clock, BarChart, ChevronRight, Award } from 'lucide-react';
import { useTranslation } from '../context/LanguageContext';

export default function InterviewSession() {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const sessionId = localStorage.getItem('current_session_id');
  
  const [question, setQuestion] = useState(null);
  const [answer, setAnswer] = useState('');
  const [codeLang, setCodeLang] = useState('python');
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState(null);
  const [score, setScore] = useState(0);
  const [terminalOutput, setTerminalOutput] = useState('');
  const [timeLeft, setTimeLeft] = useState(900); // 15 minutes
  const [isFinishing, setIsFinishing] = useState(false);

  useEffect(() => {
    if (!sessionId) navigate('/dashboard');
    else fetchQuestion();

    const timer = setInterval(() => {
      setTimeLeft(prev => prev > 0 ? prev - 1 : 0);
    }, 1000);

    return () => clearInterval(timer);
  }, []);

  const formatTime = (seconds) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const fetchQuestion = async () => {
    setLoading(true);
    setFeedback(null);
    setAnswer('');
    setSelectedOption(null); // Reset selection
    setTerminalOutput('');
    try {
      const res = await apiClient.get(`/api/interview/question?session_id=${sessionId}`);
      setQuestion(res.data);
    } catch (err) {
      console.error(err);
      alert('Failed to get question');
    }
    setLoading(false);
  };

  const [selectedOption, setSelectedOption] = useState(null);

  const handleTestCode = async () => {
    setLoading(true);
    try {
      const res = await apiClient.post('/api/interview/execute', {
        code: answer,
        language: codeLang
      });
      setTerminalOutput(res.data.output);
    } catch (err) {
      setTerminalOutput('Execution failed');
    }
    setLoading(false);
  };

  const handleSubmit = async (directOption = null) => {
    const finalAnswer = directOption || selectedOption || answer;
    if (!finalAnswer) return;
    setLoading(true);
    
    try {
      const res = await apiClient.post('/api/interview/answer', {
        session_id: sessionId,
        question: question.question,
        answer: finalAnswer,
        response_time: 30 
      });
      
      setFeedback(res.data.feedback);
      setScore(res.data.score);
    } catch (err) {
      console.error(err);
      alert('Failed to submit answer');
    }
    setLoading(false);
  };

  const finishSession = async () => {
    setIsFinishing(true);
    try {
      const res = await apiClient.post('/api/interview/complete', {
        session_id: sessionId
      });
      navigate(`/report/${res.data.report_id}`);
    } catch (err) {
      console.error(err);
      alert('Failed to finalize session');
    }
    setIsFinishing(false);
  };

  const renderQuizOptions = () => {
    const lines = question.question.split('\n');
    const options = lines.filter(l => l.match(/^[A-D][\)\:]/));
    return (
      <div className="grid grid-cols-2 gap-4 mt-4">
        {options.map(opt => (
          <button 
            key={opt} 
            className="glass-card flex items-center p-4 hover-scale"
            style={{ 
              textAlign: 'left', 
              background: selectedOption === opt[0] ? 'rgba(79, 70, 229, 0.2)' : 'rgba(255,255,255,0.03)', 
              border: selectedOption === opt[0] ? '1px solid var(--primary)' : '1px solid var(--surface-border)' 
            }}
            onClick={() => setSelectedOption(opt[0])}
          >
            <b style={{ marginRight: '1rem', color: 'var(--primary)' }}>{opt[0]}</b>
            <span>{opt.substring(2)}</span>
          </button>
        ))}
        <div style={{ gridColumn: 'span 2', marginTop: '1rem' }}>
           <button 
             onClick={() => handleSubmit()} 
             disabled={!selectedOption || loading}
             style={{ background: selectedOption ? 'var(--primary)' : 'rgba(255,255,255,0.05)' }}
           >
             {loading ? t('analyzing') : t('submit_continue')}
           </button>
        </div>
      </div>
    );
  };

  if (loading && !question) return <div className="container text-center mt-4"><h3>{t('analyzing')}</h3></div>;

  return (
    <div className="container" style={{ maxWidth: '1100px', paddingTop: '2rem' }}>
      <header className="flex justify-between items-center mb-6">
        <div className="flex items-center gap-4">
          <h2 className="text-gradient" style={{ margin: 0 }}>{question?.interview_type} {t('session') || "Session"}</h2>
          <span style={{ padding: '0.3rem 0.8rem', background: 'rgba(79, 70, 229, 0.1)', color: 'var(--primary)', borderRadius: '12px', fontSize: '0.8rem', fontWeight: 600 }}>
             {t('live_monitoring')}
          </span>
        </div>
        <div className="flex gap-6 items-center">
          <div className="flex items-center gap-2" style={{ color: timeLeft < 60 ? '#f87171' : 'var(--text-secondary)' }}>
            <Clock size={18} />
            <span style={{ fontWeight: 600, fontSize: '1.2rem', minWidth: '60px' }}>{formatTime(timeLeft)}</span>
          </div>
          <button onClick={() => navigate('/dashboard')} style={{ width: 'auto', background: 'transparent', color: '#f87171' }}>{t('logout')}</button>
        </div>
      </header>

      <div className="grid grid-cols-3 gap-6">
        
        {/* Main Content Area */}
        <div style={{ gridColumn: 'span 2' }}>
          <div className="grid" style={{ gap: '1.5rem' }}>
            {/* Question Area */}
            <div className="glass-card" style={{ borderLeft: '4px solid var(--primary)' }}>
              <div className="flex justify-between mb-4">
                <h3 style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '0.9rem', textTransform: 'uppercase' }}>{t('interviewer')}</h3>
                <span style={{ fontSize: '0.9rem', color: 'var(--primary)', fontWeight: 600 }}>{t('question')} {question?.question_number} / 10</span>
              </div>
              <p style={{ fontSize: '1.2rem', lineHeight: '1.6', whiteSpace: 'pre-wrap' }}>
                {question?.interview_type === 'Quiz' 
                  ? question.question.split('\n').filter(l => !l.match(/^[A-D][\)\:]/)).join('\n')
                  : question?.question
                }
              </p>
            </div>

            {/* Answer Area */}
            {!feedback && (
              <div className="glass-card">
                {question?.interview_type === 'Quiz' ? (
                  renderQuizOptions()
                ) : (
                  <>
                    {question?.type === 'code' && (
                      <div className="flex justify-between mb-4">
                        <select value={codeLang} onChange={e => setCodeLang(e.target.value)} style={{ width: 'auto', margin: 0 }}>
                          <option value="python">Python 3</option>
                          <option value="java">Java (Unsupported)</option>
                        </select>
                        <button onClick={handleTestCode} style={{ width: 'auto', background: 'var(--secondary)' }} className="flex items-center gap-4">
                          <Play size={16} /> {t('run_code')}
                        </button>
                      </div>
                    )}
                    
                    <textarea 
                      rows={question?.type === 'code' ? 12 : 8}
                      placeholder={question?.type === 'code' ? "Write your code implementation here..." : "Type your detailed answer here..."}
                      style={{ fontFamily: question?.type === 'code' ? 'monospace' : 'inherit', marginBottom: '1.5rem', background: '#020617', border: '1px solid #1e293b' }}
                      value={answer}
                      onChange={(e) => setAnswer(e.target.value)}
                    />

                    {terminalOutput && (
                      <div style={{ background: '#0f172a', padding: '1rem', borderRadius: '8px', marginBottom: '1.5rem', border: '1px solid #334155' }}>
                        <div style={{ color: '#94a3b8', fontSize: '0.75rem', marginBottom: '0.5rem', textTransform: 'uppercase', letterSpacing: '1px' }}>Console Output</div>
                        <pre style={{ color: '#e2e8f0', margin: 0, whiteSpace: 'pre-wrap', fontSize: '0.9rem' }}>{terminalOutput}</pre>
                      </div>
                    )}

                    <button onClick={() => handleSubmit()} disabled={loading} style={{ height: '52px', fontSize: '1.05rem', fontWeight: 600 }}>
                      {loading ? t('analyzing') : t('submit_continue')}
                    </button>
                  </>
                )}
              </div>
            )}

            {/* Feedback Area */}
            {feedback && (
              <div className="glass-card" style={{ borderLeft: `4px solid ${score >= 7 ? 'var(--secondary)' : '#f59e0b'}` }}>
                <div className="flex justify-between items-center mb-4">
                  <h3 style={{ margin: 0 }} className="flex items-center gap-4">
                    {score >= 7 ? <Check color="var(--secondary)"/> : <XCircle color="#f59e0b"/>}
                    {t('ai_assessment')}
                  </h3>
                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Score</div>
                    <b style={{ fontSize: '1.5rem', color: score >= 7 ? 'var(--secondary)' : '#f59e0b' }}>{score}/10</b>
                  </div>
                </div>
                
                <p style={{ lineHeight: '1.7', marginBottom: '2.5rem', color: '#cbd5e1' }}>{feedback}</p>
                
                <div className="flex gap-4">
                  {question?.question_number < 10 ? (
                    <button onClick={fetchQuestion} className="flex items-center justify-center gap-4">
                      {t('next_question')} <ChevronRight size={20} />
                    </button>
                  ) : (
                    <button 
                      onClick={finishSession} 
                      disabled={isFinishing}
                      style={{ background: 'linear-gradient(to right, #10b981, #059669)' }} 
                      className="flex items-center justify-center gap-4"
                    >
                      <Award size={20} /> {isFinishing ? t('analyzing') : t('finalize_report')}
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Sidebar: Progress Tracking */}
        <div style={{ gridColumn: 'span 1' }}>
          <div className="glass-card" style={{ position: 'sticky', top: '2rem' }}>
            <h3 style={{ marginTop: 0, fontSize: '1rem', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <BarChart size={18} /> Round Progress
            </h3>
            
            <div style={{ marginTop: '1.5rem' }}>
              <div className="flex justify-between text-sm mb-2" style={{ fontSize: '0.85rem' }}>
                <span>Overall Completion</span>
                <span>{(question?.question_number || 0) * 10}%</span>
              </div>
              <div style={{ height: '8px', background: 'rgba(255,255,255,0.1)', borderRadius: '4px', overflow: 'hidden' }}>
                <div style={{ width: `${(question?.question_number || 0) * 10}%`, height: '100%', background: 'var(--primary)', transition: 'width 0.5s ease' }} />
              </div>
            </div>

            <div style={{ marginTop: '2rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(qNum => (
                <div key={qNum} className="flex items-center gap-3">
                  <div style={{ 
                    width: '32px', 
                    height: '32px', 
                    borderRadius: '50%', 
                    display: 'flex', 
                    alignItems: 'center', 
                    justifyContent: 'center',
                    fontSize: '0.9rem',
                    background: qNum < (question?.question_number || 1) ? 'var(--secondary)' : qNum === question?.question_number ? 'var(--primary)' : 'rgba(255,255,255,0.05)',
                    color: qNum <= (question?.question_number || 1) ? 'white' : 'var(--text-secondary)'
                  }}>
                    {qNum < (question?.question_number || 1) ? <Check size={16} /> : qNum}
                  </div>
                  <span style={{ fontSize: '0.85rem', color: qNum === question?.question_number ? 'var(--text-primary)' : 'var(--text-secondary)' }}>
                    {t('question')} {qNum}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
