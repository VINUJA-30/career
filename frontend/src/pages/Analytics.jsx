import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../api';
import { 
  LineChart, 
  Line, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer, 
  AreaChart, 
  Area,
  BarChart,
  Bar,
  Cell
} from 'recharts';
import { 
  Trophy, 
  Target, 
  BarChart3, 
  ArrowLeft, 
  Filter,
  Activity,
  Zap
} from 'lucide-react';

export default function Analytics() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchAnalytics = async () => {
      try {
        const res = await apiClient.get('/api/analytics/summary');
        setData(res.data);
      } catch (err) {
        console.error(err);
      }
      setLoading(false);
    };
    fetchAnalytics();
  }, []);

  if (loading) return <div className="container text-center mt-4"><h3>Preparing your performance dashboard...</h3></div>;

  const COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6'];

  return (
    <div className="container" style={{ maxWidth: '1200px', paddingTop: '2rem', paddingBottom: '4rem' }}>
      <header className="flex justify-between items-center mb-8">
        <button onClick={() => navigate('/dashboard')} className="flex items-center gap-2" style={{ width: 'auto', background: 'transparent', color: 'var(--text-secondary)' }}>
          <ArrowLeft size={18} /> Dashboard
        </button>
        <h1 className="text-gradient" style={{ margin: 0 }}>Performance Analytics</h1>
        <div className="flex gap-4">
           {/* Placeholder for range selection */}
           <button style={{ width: 'auto', background: 'var(--surface)', border: '1px solid var(--surface-border)', fontSize: '0.8rem' }} className="flex items-center gap-2">
             <Filter size={14} /> Last 30 Days
           </button>
        </div>
      </header>

      {/* Top Level Stats */}
      <div className="grid grid-cols-4 gap-6 mb-8">
        <div className="glass-card" style={{ padding: '1.5rem' }}>
          <div className="flex justify-between items-start mb-4">
             <Activity color="var(--primary)" size={24} />
             <span style={{ fontSize: '0.7rem', color: '#10b981' }}>+12% vs last week</span>
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>Avg. Score</div>
          <h2 style={{ margin: '0.5rem 0' }}>{data?.latest_score ? data.latest_score.toFixed(1) : '0.0'}</h2>
        </div>
        <div className="glass-card" style={{ padding: '1.5rem' }}>
          <div className="flex justify-between items-start mb-4">
             <Trophy color="#f59e0b" size={24} />
             <span style={{ fontSize: '0.7rem', color: '#10b981' }}>Excellent</span>
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>Best Round</div>
          <h2 style={{ margin: '0.5rem 0' }}>9.2</h2>
        </div>
        <div className="glass-card" style={{ padding: '1.5rem' }}>
          <div className="flex justify-between items-start mb-4">
             <Target color="#10b981" size={24} />
             <span style={{ fontSize: '0.7rem', color: '#10b981' }}>85% Attempt</span>
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>Consistency</div>
          <h2 style={{ margin: '0.5rem 0' }}>High</h2>
        </div>
        <div className="glass-card" style={{ padding: '1.5rem' }}>
          <div className="flex justify-between items-start mb-4">
             <Zap color="#8b5cf6" size={24} />
             <span style={{ fontSize: '0.7rem', color: '#94a3b8' }}>Stable</span>
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>Response Speed</div>
          <h2 style={{ margin: '0.5rem 0' }}>32s</h2>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-6">
        
        {/* Main Score Trend Chart */}
        <div className="glass-card" style={{ gridColumn: 'span 2', minHeight: '400px' }}>
          <h3 style={{ marginTop: 0, marginBottom: '2rem' }}>Score Progression Trend</h3>
          <div style={{ width: '100%', height: '300px' }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.score_trend || []}>
                <defs>
                  <linearGradient id="colorScore" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#4f46e5" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                <XAxis dataKey="date" stroke="#94a3b8" fontSize={12} tickLine={false} axisLine={false} />
                <YAxis stroke="#94a3b8" fontSize={12} tickLine={false} axisLine={false} domain={[0, 10]} />
                <Tooltip 
                  contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: '8px' }}
                  itemStyle={{ color: '#f8fafc' }}
                />
                <Area type="monotone" dataKey="score" stroke="#4f46e5" strokeWidth={3} fillOpacity={1} fill="url(#colorScore)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Weak Topic Analysis (Bar Chart) */}
        <div className="glass-card" style={{ gridColumn: 'span 1' }}>
          <h3 style={{ marginTop: 0, marginBottom: '2rem' }}>Knowledge Gaps</h3>
          <div style={{ width: '100%', height: '300px' }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={(data?.weak_areas || []).map(area => ({ area, count: 5 }))} layout="vertical">
                <XAxis type="number" hide />
                <YAxis dataKey="area" type="category" stroke="#94a3b8" fontSize={10} width={80} />
                <Tooltip cursor={{fill: 'rgba(255,255,255,0.05)'}} />
                <Bar dataKey="count" radius={[0, 4, 4, 0]}>
                  {(data?.weak_areas || []).map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', textAlign: 'center' }}>
            Focus on these top 5 areas to improve your score.
          </p>
        </div>

      </div>

      <div className="grid grid-cols-2 gap-6 mt-8">
        <div className="glass-card">
           <h3>Recent Recommendations</h3>
           <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
             {[
               "Review 'Asynchronous JavaScript' concepts as they appeared in 3 technical rounds.",
               "Try a 'Coding' round specifically focusing on 'Data Structures'.",
               "Your response time in HR rounds is excellent, keep it up!"
             ].map((rec, i) => (
               <div key={i} className="flex gap-4 p-4" style={{ background: 'rgba(255,255,255,0.02)', borderRadius: '12px', border: '1px solid var(--surface-border)' }}>
                 <div style={{ background: 'var(--primary)', width: '8px', minWidth: '8px', borderRadius: '4px' }} />
                 <span style={{ fontSize: '0.9rem', color: '#e2e8f0' }}>{rec}</span>
               </div>
             ))}
           </div>
        </div>
        
        <div className="glass-card">
           <h3>Performance by Category</h3>
           <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem', marginTop: '1rem' }}>
             {[
               { label: 'Technical Accuracy', value: 82, color: '#3b82f6' },
               { label: 'Communication Skills', value: 95, color: '#10b981' },
               { label: 'Problem Solving', value: 74, color: '#f59e0b' },
               { label: 'Coding Efficiency', value: 68, color: '#ef4444' },
             ].map((cat, i) => (
               <div key={i}>
                 <div className="flex justify-between mb-2">
                   <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{cat.label}</span>
                   <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>{cat.value}%</span>
                 </div>
                 <div style={{ height: '6px', background: 'rgba(255,255,255,0.05)', borderRadius: '3px', overflow: 'hidden' }}>
                    <div style={{ width: `${cat.value}%`, height: '100%', background: cat.color }} />
                 </div>
               </div>
             ))}
           </div>
        </div>
      </div>
    </div>
  );
}
