import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import apiClient from '../api';
import { UploadCloud, CheckCircle, Brain, Target, Shield, Globe } from 'lucide-react';
import { useTranslation } from '../context/LanguageContext';

const ROUND_TYPES = [
  { key: 'HR', hint: 'Behavioural' },
  { key: 'Technical', hint: 'Concept Q&A' },
  { key: 'Coding', hint: 'Code editor' },
];

export default function InterviewSetup() {
  const navigate = useNavigate();
  const { lang, t, changeLanguage } = useTranslation();
  const [searchParams] = useSearchParams();
  const mode = searchParams.get('mode') || 'resume';
  
  const [file, setFile] = useState(null);
  const [resumeParsed, setResumeParsed] = useState(false);
  const [extractedSkills, setExtractedSkills] = useState([]);
  const [interviewType, setInterviewType] = useState('Technical');
  const [domain, setDomain] = useState('Software Engineering');
  const [difficulty, setDifficulty] = useState('Intermediate');
  const [loading, setLoading] = useState(false);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) return;
    
    setLoading(true);
    const formData = new FormData();
    formData.append('file', file);
    
    try {
      const res = await apiClient.post('/api/resume/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setExtractedSkills(res.data.data?.skills || []);
      setResumeParsed(true);
    } catch (err) {
      console.error(err);
      alert('Failed to parse resume');
    }
    setLoading(false);
  };

  const startSession = async () => {
    // Multiple-choice quizzes are scored objectively in Round 1 and never use the
    // AI interview evaluator, so route them to the dedicated assessment flow.
    if (interviewType === 'Quiz') {
      navigate('/rounds/quiz');
      return;
    }
    setLoading(true);
    try {
      const res = await apiClient.post('/api/interview/start', {
        type: interviewType,
        mode: mode,
        domain: mode === 'general' ? domain : 'From Resume',
        difficulty: mode === 'general' ? difficulty : 'Personalized',
        language: lang
      });
      
      localStorage.setItem('current_session_id', res.data.session_id);
      navigate('/interview/session');
    } catch (err) {
      console.error(err);
      const msg = err.response?.data?.message || err.message || 'Unknown error';
      alert(`Failed to start interview: ${msg}`);
    }
    setLoading(false);
  };

  return (
    <div className="container" style={{ maxWidth: '1000px', paddingTop: '4rem' }}>
      <button 
        style={{ width: 'auto', background: 'transparent', color: 'var(--text-secondary)', padding: '0', marginBottom: '2rem' }}
        onClick={() => navigate('/dashboard')}
      >
        &larr; {t('back_dashboard')}
      </button>

      <div className="flex justify-between items-center mb-4">
        <h1 className="text-gradient" style={{ margin: 0 }}>
          {mode === 'resume' ? t('resume_mode') : t('general_mode')}
        </h1>
        <div style={{ background: 'var(--surface)', padding: '0.4rem 1rem', borderRadius: '20px', fontSize: '0.8rem', border: '1px solid var(--surface-border)' }}>
          Mode: <b style={{ color: mode === 'resume' ? 'var(--primary)' : 'var(--secondary)' }}>{mode.toUpperCase()}</b>
        </div>
      </div>
      
      <div className="grid grid-cols-2 mt-4" style={{ gap: '2rem' }}>
        
        {/* Left Column: Context Setup */}
        <div className="glass-card">
          {mode === 'resume' ? (
            <>
              <h3>{t('step1')}: {t('resume_analysis')}</h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: '1.5rem' }}>
                {t('resume_desc')}
              </p>
              
              {!resumeParsed ? (
                <form onSubmit={handleUpload}>
                  <div 
                    style={{ border: '2px dashed var(--surface-border)', padding: '2rem', textAlign: 'center', borderRadius: '12px', marginBottom: '1.5rem', background: 'rgba(15, 23, 42, 0.4)' }}
                  >
                    <UploadCloud size={40} color="var(--primary)" style={{ margin: '0 auto 1rem auto' }} />
                    <input 
                      type="file" 
                      accept="application/pdf"
                      onChange={(e) => setFile(e.target.files[0])}
                      style={{ marginBottom: '1rem' }}
                    />
                    <p style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>PDF files only, max 5MB</p>
                  </div>
                  <button type="submit" disabled={!file || loading}>
                    {loading ? t('analyzing') : t('upload_resume')}
                  </button>
                </form>
              ) : (
                <div style={{ background: 'rgba(16, 185, 129, 0.05)', padding: '1.5rem', borderRadius: '12px', border: '1px solid var(--secondary)' }}>
                  <div className="flex items-center gap-4 text-green-400 mb-4" style={{ color: 'var(--secondary)' }}>
                    <CheckCircle size={24} />
                    <b>Analysis Complete</b>
                  </div>
                  <p style={{ margin: '0 0 0.8rem 0', fontSize: '0.9rem' }}>Extracting insights from your resume...</p>
                  <div className="flex" style={{ flexWrap: 'wrap', gap: '0.5rem' }}>
                    {extractedSkills.map(skill => (
                      <span key={skill} style={{ background: 'var(--primary)', padding: '0.3rem 0.7rem', borderRadius: '6px', fontSize: '0.8rem', fontWeight: 500 }}>
                        {skill}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : (
            <>
              <h3>{t('step1')}: {t('manual_config')}</h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: '1.5rem' }}>
                {t('general_desc')}
              </p>
              
              <div className="flex items-center gap-2 mb-4" style={{ background: 'rgba(79, 70, 229, 0.05)', padding: '0.8rem', borderRadius: '12px', border: '1px solid rgba(79, 70, 229, 0.1)' }}>
                <Globe size={18} color="var(--primary)" />
                <select 
                  value={lang} 
                  onChange={(e) => changeLanguage(e.target.value)}
                  style={{ background: 'transparent', border: 'none', color: 'var(--text-primary)', width: '100%' }}
                >
                  <option value="en">English</option>
                  <option value="hi">हिन्दी (Hindi)</option>
                </select>
              </div>

              <label style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '0.3rem' }}>{t('domain')}</label>
              <select value={domain} onChange={(e) => setDomain(e.target.value)}>
                <optgroup label="🤖 AI / ML">
                  <option value="AI Engineering">AI Engineering</option>
                  <option value="Machine Learning Engineering">Machine Learning Engineering</option>
                  <option value="Data Science">Data Science</option>
                  <option value="Deep Learning">Deep Learning &amp; Neural Networks</option>
                  <option value="NLP Engineering">NLP Engineering</option>
                  <option value="Computer Vision">Computer Vision</option>
                  <option value="MLOps">MLOps &amp; AI Infrastructure</option>
                </optgroup>
                <optgroup label="💻 Software Development">
                  <option value="Software Engineering">Software Engineering</option>
                  <option value="Frontend Development">Frontend Development</option>
                  <option value="Backend Development">Backend Development</option>
                  <option value="Full Stack Development">Full Stack Development</option>
                  <option value="Mobile Development">Mobile Development (iOS/Android)</option>
                  <option value="Embedded Systems">Embedded Systems &amp; IoT</option>
                  <option value="Game Development">Game Development</option>
                </optgroup>
                <optgroup label="☁️ Cloud / Infrastructure">
                  <option value="Cloud Engineering">Cloud Engineering (AWS/GCP/Azure)</option>
                  <option value="DevOps Engineering">DevOps Engineering</option>
                  <option value="Site Reliability Engineering">Site Reliability Engineering (SRE)</option>
                  <option value="Platform Engineering">Platform Engineering</option>
                </optgroup>
                <optgroup label="🔐 Security / Data">
                  <option value="Cybersecurity">Cybersecurity</option>
                  <option value="Data Engineering">Data Engineering</option>
                  <option value="Database Administration">Database Administration</option>
                  <option value="Blockchain Development">Blockchain Development</option>
                </optgroup>
                <optgroup label="📊 Management / Design">
                  <option value="Project Management">Project Management</option>
                  <option value="Product Management">Product Management</option>
                  <option value="Product Design">UI/UX &amp; Product Design</option>
                  <option value="Business Analysis">Business Analysis</option>
                  <option value="Scrum Master">Scrum Master / Agile Coach</option>
                </optgroup>
                <optgroup label="📣 Other">
                  <option value="Marketing">Marketing &amp; Sales</option>
                  <option value="Technical Writing">Technical Writing</option>
                  <option value="QA Engineering">QA &amp; Test Engineering</option>
                  <option value="IT Support">IT Support &amp; Systems Admin</option>
                </optgroup>
              </select>

              <label style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '0.3rem', marginTop: '1rem' }}>{t('difficulty')}</label>
              <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                <option value="Junior">Junior (Entry Level)</option>
                <option value="Intermediate">Intermediate (Mid Level)</option>
                <option value="Senior">Senior (Expert/Lead)</option>
              </select>
            </>
          )}
        </div>

        {/* Right Column: Round Selection */}
        <div className="glass-card">
          <h3>{t('step2')}: {t('assessment_type')}</h3>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: '1.5rem' }}>
            Choose the specific round you want to prepare for.
          </p>
          
          <div className="grid grid-cols-2 gap-4" style={{ marginBottom: '2rem' }}>
            {ROUND_TYPES.map(({ key, hint }) => (
              <div 
                key={key}
                onClick={() => setInterviewType(key)}
                style={{ 
                  padding: '1rem', 
                  borderRadius: '12px', 
                  border: interviewType === key ? '2px solid var(--primary)' : '1px solid var(--surface-border)',
                  background: interviewType === key ? 'rgba(79, 70, 229, 0.1)' : 'transparent',
                  cursor: 'pointer',
                  textAlign: 'center'
                }}
              >
                <div style={{ fontWeight: 600 }}>{key}</div>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)' }}>{hint}</div>
              </div>
            ))}

            {/* Quiz is an objective MCQ assessment, so it opens its own flow. */}
            <div
              onClick={() => navigate('/rounds/quiz')}
              title="Timed MCQ assessment with objective scoring"
              style={{
                padding: '1rem',
                borderRadius: '12px',
                border: '1px dashed var(--surface-border)',
                background: 'transparent',
                cursor: 'pointer',
                textAlign: 'center',
              }}
            >
              <div style={{ fontWeight: 600 }}>Quiz &rarr;</div>
              <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)' }}>Timed MCQ · objective scoring</div>
            </div>
          </div>

          <button 
            onClick={startSession}
            disabled={loading || (mode === 'resume' && !resumeParsed)}
            style={{ 
              height: '56px', 
              fontSize: '1.1rem', 
              background: 'linear-gradient(to right, #4f46e5, #7c3aed)',
              opacity: (loading || (mode === 'resume' && !resumeParsed)) ? 0.5 : 1
            }}
          >
            {loading ? t('analyzing') : t('launch_simulation')}
          </button>
          
          {mode === 'resume' && !resumeParsed && (
            <p style={{ textAlign: 'center', fontSize: '0.8rem', color: '#f87171', marginTop: '1rem' }}>
               Please upload and parse your resume to proceed.
            </p>
          )}
        </div>

      </div>
    </div>
  );
}
