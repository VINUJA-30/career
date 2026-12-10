from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ResumeData(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    skills = db.Column(db.Text, nullable=True) # JSON literal list of skills
    experience_level = db.Column(db.String(50), nullable=True)
    domain = db.Column(db.String(100), nullable=True)
    parsed_text = db.Column(db.Text, nullable=True)

class InterviewSession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    interview_type = db.Column(db.String(50), nullable=False) # HR, Technical, Coding, Quiz
    interview_mode = db.Column(db.String(20), default='resume') # resume, general
    domain = db.Column(db.String(100), nullable=True)
    difficulty = db.Column(db.String(50), nullable=True)
    language_preference = db.Column(db.String(20), default='en')
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)
    performance_score = db.Column(db.Float, nullable=True)
    consistency_score = db.Column(db.Float, nullable=True)
    avg_response_time = db.Column(db.Float, nullable=True)
    performance_class = db.Column(db.String(20), nullable=True) # Weak, Average, Strong
    feedback = db.Column(db.Text, nullable=True)
    weak_areas = db.Column(db.Text, nullable=True) # JSON list
    strong_areas = db.Column(db.Text, nullable=True) # JSON list

class QuestionLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('interview_session.id'), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    user_answer = db.Column(db.Text, nullable=True)
    expected_answer = db.Column(db.Text, nullable=True)
    evaluation_score = db.Column(db.Float, nullable=True)
    feedback = db.Column(db.Text, nullable=True)
    response_time_seconds = db.Column(db.Integer, nullable=True)
