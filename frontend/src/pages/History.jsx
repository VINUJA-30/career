import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import { 
  ArrowLeft, 
  Search, 
  Calendar, 
  Award, 
  ChevronRight, 
  Filter,
  FileText,
  Zap
} from 'lucide-react';

export default function History() {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');

  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const res = await apiClient.get('/api/reports/history');
        setSessions(res.data);
      } catch (err) {
        console.error(err);
      }
      setLoading(false);
    };
    fetchHistory();
  }, []);

  const filteredSessions = sessions.filter(s => 
    s.type.toLowerCase().includes(searchTerm.toLowerCase()) || 
    s.mode.toLowerCase().includes(searchTerm.toLowerCase())
  );

  if (loading) return <div className="container text-center mt-4"><h3>Retrieving your interview history...</h3></div>;

  return (
    <div className="container" style={{ maxWidth: '1000px', paddingTop: '2rem', paddingBottom: '4rem' }}>
      <header className="flex justify-between items-center mb-8">
        <button onClick={() => navigate('/dashboard')} className="flex items-center gap-2" style={{ width: 'auto', background: 'transparent', color: 'var(--text-secondary)' }}>
          <ArrowLeft size={18} /> Dashboard
        </button>
        <h1 className="text-gradient" style={{ margin: 0 }}>Interview History</h1>
        <div style={{ width: 'auto' }}>
           <button onClick={() => navigate('/interview/setup')} style={{ width: 'auto', background: 'var(--primary)' }}>Start New</button>
        </div>
      </header>

      {/* Search & Filter Bar */}
      <div className="flex gap-4 mb-6">
        <div className="flex-1 relative">
           <Search size={18} style={{ position: 'absolute', left: '1rem', top: '1rem', color: 'var(--text-secondary)' }} />
           <input 
              type="text" 
              placeholder="Search by round type or mode..." 
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              style={{ paddingLeft: '3rem', margin: 0 }}
           />
        </div>
        <button style={{ width: 'auto', background: 'var(--surface)', border: '1px solid var(--surface-border)' }} className="flex items-center gap-2">
           <Filter size={18} /> All Modes
        </button>
      </div>

      {/* Sessions List */}
      <div className="grid" style={{ gap: '1rem' }}>
        {filteredSessions.length > 0 ? filteredSessions.map(session => (
          <div 
            key={session.id} 
            className="glass-card flex justify-between items-center p-4 cursor-pointer hover:bg-slate-800"
            onClick={() => session.status === 'Completed' && navigate(`/report/${session.id}`)}
            style={{ opacity: session.status === 'Completed' ? 1 : 0.7 }}
          >
            <div className="flex items-center gap-6">
              <div style={{ background: session.mode === 'resume' ? 'rgba(79, 70, 229, 0.1)' : 'rgba(16, 185, 129, 0.1)', color: session.mode === 'resume' ? 'var(--primary)' : 'var(--secondary)', width: '48px', height: '48px', borderRadius: '12px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                {session.mode === 'resume' ? <FileText size={24} /> : <Zap size={24} />}
              </div>
              <div>
                <h4 style={{ margin: 0, fontSize: '1.1rem' }}>{session.type} Round</h4>
                <div className="flex gap-4 mt-1" style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                  <span className="flex items-center gap-1"><Calendar size={12} /> {session.date}</span>
                  <span style={{ textTransform: 'capitalize' }}>Mode: {session.mode}</span>
                </div>
              </div>
            </div>

            <div className="flex items-center gap-8">
              <div style={{ textAlign: 'right' }}>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>Performance</div>
                <div className="flex items-center gap-2">
                   <Award size={16} color={session.score >= 7 ? '#10b981' : '#f59e0b'} />
                   <b style={{ color: session.score >= 7 ? '#10b981' : '#f59e0b' }}>{session.score ? session.score.toFixed(1) : '—'}/10</b>
                </div>
              </div>
              <div style={{ color: 'var(--text-secondary)' }}>
                {session.status === 'Completed' ? <ChevronRight size={24} /> : <span style={{ fontSize: '0.8rem', color: '#f59e0b' }}>Ongoing</span>}
              </div>
            </div>
          </div>
        )) : (
          <div className="text-center py-12 glass-card">
            <p style={{ color: 'var(--text-secondary)' }}>No interviews found matching your search.</p>
          </div>
        )}
      </div>

    </div>
  );
}
