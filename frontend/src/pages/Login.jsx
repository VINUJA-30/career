import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import { useTranslation } from '../context/LanguageContext';
import { Globe } from 'lucide-react';

export default function Login() {
  const [isLogin, setIsLogin] = useState(true);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  
  const navigate = useNavigate();
  const { lang, t, changeLanguage } = useTranslation();

  const handleAuth = async (e) => {
    e.preventDefault();
    setError('');
    const endpoint = isLogin ? '/api/auth/login' : '/api/auth/register';
    const payload = isLogin ? { email, password } : { email, password, name };
    
    try {
      const res = await apiClient.post(endpoint, payload);
      localStorage.setItem('token', res.data.access_token);
      localStorage.setItem('user_id', res.data.user_id);
      localStorage.setItem('user_name', res.data.name);
      navigate('/dashboard');
    } catch (err) {
      setError(err.response?.data?.message || 'Authentication failed');
    }
  };

  return (
    <div className="container" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: '100vh' }}>
      <div className="glass-card" style={{ width: '100%', maxWidth: '400px' }}>
        <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
          <h2 className="text-gradient" style={{ margin: 0, fontSize: '2.5rem' }}>Career Connect</h2>
          <p style={{ color: 'var(--text-secondary)' }}>{t('login_subtitle')}</p>
        </div>
        
        <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1.5rem' }}>
          <div className="flex items-center gap-2" style={{ background: 'var(--surface)', padding: '0.4rem 1rem', borderRadius: '12px', border: '1px solid var(--surface-border)' }}>
            <Globe size={18} />
            <select 
              value={lang} 
              onChange={(e) => changeLanguage(e.target.value)}
              style={{ background: 'transparent', border: 'none', color: 'var(--text-primary)', cursor: 'pointer', fontSize: '0.9rem' }}
            >
              <option value="en">English</option>
              <option value="hi">हिन्दी (Hindi)</option>
            </select>
          </div>
        </div>

        {error && <div style={{ color: '#ef4444', marginBottom: '1rem', textAlign: 'center', background: 'rgba(239, 68, 68, 0.1)', padding: '0.8rem', borderRadius: '8px' }}>{error}</div>}

        <form onSubmit={handleAuth}>
          {!isLogin && (
            <input 
              type="text" 
              placeholder={t('fullname_placeholder')} 
              value={name}
              onChange={(e) => setName(e.target.value)}
              required 
            />
          )}
          <input 
            type="email" 
            placeholder={t('email_placeholder')} 
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required 
          />
          <input 
            type="password" 
            placeholder={t('password_placeholder')} 
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required 
          />
          <button type="submit" style={{ height: '52px', fontSize: '1.1rem' }}>
            {isLogin ? t('login_btn') : t('signup_btn')}
          </button>
        </form>

        <p style={{ textAlign: 'center', marginTop: '1.5rem', color: 'var(--text-secondary)' }}>
          {isLogin ? t('no_account') : t('have_account')}
          <span 
            style={{ color: 'var(--primary)', cursor: 'pointer', marginLeft: '8px', fontWeight: 600 }}
            onClick={() => setIsLogin(!isLogin)}
          >
            {isLogin ? t('signup_btn') : t('login_btn')}
          </span>
        </p>
      </div>
    </div>
  );
}
