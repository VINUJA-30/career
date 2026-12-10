import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import InterviewSetup from './pages/InterviewSetup';
import InterviewSession from './pages/InterviewSession';
import Report from './pages/Report';
import Analytics from './pages/Analytics';
import History from './pages/History';
import SidekickChat from './pages/SidekickChat';
import LearnerProfile from './pages/LearnerProfile';
import PrepPlan from './pages/PrepPlan';
import QuizDashboard from './pages/QuizDashboard';
import QuizTake from './pages/QuizTake';
import QuizResult from './pages/QuizResult';
import SessionComparison from './pages/SessionComparison';
import RoundsHub from './pages/RoundsHub';
import AssessmentSetup from './pages/AssessmentSetup';
import AssessmentTake from './pages/AssessmentTake';
import AssessmentResult from './pages/AssessmentResult';
import CodingDashboard from './pages/CodingDashboard';
import CodingProblem from './pages/CodingProblem';
import TechnicalInterview from './pages/TechnicalInterview';
import HrInterview from './pages/HrInterview';
import { LanguageProvider } from './context/LanguageContext';

const ProtectedRoute = ({ children }) => {
  const isAuthenticated = !!localStorage.getItem('token');
  return isAuthenticated ? children : <Navigate to="/" />;
};

function App() {
  return (
    <Router>
      <LanguageProvider>
        <div className="app-container">
          <Routes>
            <Route path="/" element={<Login />} />
            <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
            <Route path="/interview/setup" element={<ProtectedRoute><InterviewSetup /></ProtectedRoute>} />
            <Route path="/interview/session" element={<ProtectedRoute><InterviewSession /></ProtectedRoute>} />
            <Route path="/report/:id" element={<ProtectedRoute><Report /></ProtectedRoute>} />
            <Route path="/analytics" element={<ProtectedRoute><Analytics /></ProtectedRoute>} />
            <Route path="/history" element={<ProtectedRoute><History /></ProtectedRoute>} />
            <Route path="/sidekick" element={<ProtectedRoute><SidekickChat /></ProtectedRoute>} />
            <Route path="/profile" element={<ProtectedRoute><LearnerProfile /></ProtectedRoute>} />
            <Route path="/plan" element={<ProtectedRoute><PrepPlan /></ProtectedRoute>} />
            <Route path="/quizzes" element={<ProtectedRoute><QuizDashboard /></ProtectedRoute>} />
            <Route path="/quiz/:id" element={<ProtectedRoute><QuizTake /></ProtectedRoute>} />
            <Route path="/quiz/:id/result" element={<ProtectedRoute><QuizResult /></ProtectedRoute>} />
            <Route path="/sessions" element={<ProtectedRoute><SessionComparison /></ProtectedRoute>} />
            {/* The four rounds: assessment, coding, technical, HR */}
            <Route path="/rounds" element={<ProtectedRoute><RoundsHub /></ProtectedRoute>} />
            <Route path="/rounds/quiz" element={<ProtectedRoute><AssessmentSetup /></ProtectedRoute>} />
            <Route path="/rounds/quiz/:id" element={<ProtectedRoute><AssessmentTake /></ProtectedRoute>} />
            <Route path="/rounds/quiz/:id/result" element={<ProtectedRoute><AssessmentResult /></ProtectedRoute>} />
            <Route path="/rounds/coding" element={<ProtectedRoute><CodingDashboard /></ProtectedRoute>} />
            <Route path="/rounds/coding/:key" element={<ProtectedRoute><CodingProblem /></ProtectedRoute>} />
            <Route path="/rounds/technical" element={<ProtectedRoute><TechnicalInterview /></ProtectedRoute>} />
            <Route path="/rounds/hr" element={<ProtectedRoute><HrInterview /></ProtectedRoute>} />
          </Routes>
        </div>
      </LanguageProvider>
    </Router>
  );
}

export default App;
