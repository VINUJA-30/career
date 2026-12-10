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


# ---------------------------------------------------------------------------
# Sidekick (Track 2) tables.
# Added additively: no existing table or column is renamed, altered or dropped.
# ---------------------------------------------------------------------------

class SidekickMemory(db.Model):
    """Persistent, user-scoped memory of everything the Sidekick has learned.

    One row per (user, memory_type, key). Updates bump evidence_count and
    updated_at instead of inserting duplicates.
    """
    __tablename__ = 'sidekick_memory'
    __table_args__ = (
        db.UniqueConstraint('user_id', 'memory_type', 'key', name='uq_sidekick_memory_key'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    memory_type = db.Column(db.String(40), nullable=False)  # profile/goal/skill/weak_area/...
    key = db.Column(db.String(200), nullable=False)
    topic = db.Column(db.String(120), nullable=True)
    content = db.Column(db.Text, nullable=False)
    source_activity = db.Column(db.String(120), nullable=True)
    confidence = db.Column(db.Float, default=0.5)
    evidence_count = db.Column(db.Integer, default=1)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)


class PrepPlan(db.Model):
    __tablename__ = 'prep_plan'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    goal = db.Column(db.String(200), nullable=True)
    target_role = db.Column(db.String(120), nullable=True)
    experience_level = db.Column(db.String(40), nullable=True)
    weekly_minutes = db.Column(db.Integer, nullable=True)
    learning_style = db.Column(db.String(40), nullable=True)
    status = db.Column(db.String(20), default='active')  # active/archived
    adjusted_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)


class PlanTask(db.Model):
    __tablename__ = 'plan_task'
    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey('prep_plan.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    day_number = db.Column(db.Integer, nullable=False)
    order_index = db.Column(db.Integer, default=0)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    activity_type = db.Column(db.String(30), nullable=False)  # quiz/coding/interview/reading
    subject = db.Column(db.String(60), nullable=True)
    topic = db.Column(db.String(120), nullable=True)
    difficulty = db.Column(db.String(30), nullable=True)
    estimated_minutes = db.Column(db.Integer, default=30)
    status = db.Column(db.String(20), default='pending')  # pending/completed/skipped
    adjusted_reason = db.Column(db.Text, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Quiz(db.Model):
    __tablename__ = 'quiz'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    subject = db.Column(db.String(60), nullable=False)
    difficulty = db.Column(db.String(30), nullable=False)
    question_count = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='active')  # active/submitted
    score = db.Column(db.Float, nullable=True)
    max_score = db.Column(db.Float, nullable=True)
    accuracy = db.Column(db.Float, nullable=True)
    time_taken_seconds = db.Column(db.Integer, nullable=True)
    source_quiz_id = db.Column(db.Integer, nullable=True)
    recommendation_reason = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    submitted_at = db.Column(db.DateTime, nullable=True)


class QuizQuestion(db.Model):
    __tablename__ = 'quiz_question'
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    order_index = db.Column(db.Integer, default=0)
    bank_key = db.Column(db.String(160), nullable=True, index=True)
    question_text = db.Column(db.Text, nullable=False)
    options = db.Column(db.Text, nullable=False)  # JSON list
    correct_index = db.Column(db.Integer, nullable=False)
    explanation = db.Column(db.Text, nullable=True)
    topic = db.Column(db.String(120), nullable=False)
    difficulty = db.Column(db.String(30), nullable=False)
    marks = db.Column(db.Float, default=1)


class QuizAnswer(db.Model):
    __tablename__ = 'quiz_answer'
    __table_args__ = (
        db.UniqueConstraint('quiz_id', 'question_id', name='uq_quiz_answer_question'),
    )
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id'), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey('quiz_question.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    selected_index = db.Column(db.Integer, nullable=True)
    is_correct = db.Column(db.Boolean, default=False)
    topic = db.Column(db.String(120), nullable=False)
    difficulty = db.Column(db.String(30), nullable=False)
    marks_awarded = db.Column(db.Float, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class TopicPerformance(db.Model):
    """Running topic-level performance used by the adaptive engine."""
    __tablename__ = 'topic_performance'
    __table_args__ = (
        db.UniqueConstraint('user_id', 'subject', 'topic', name='uq_topic_perf'),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    subject = db.Column(db.String(60), nullable=False)
    topic = db.Column(db.String(120), nullable=False)
    questions_answered = db.Column(db.Integer, default=0)
    correct_answers = db.Column(db.Integer, default=0)
    attempts = db.Column(db.Integer, default=0)
    accuracy = db.Column(db.Float, default=0.0)
    last_difficulty = db.Column(db.String(30), nullable=True)
    last_attempt_at = db.Column(db.DateTime, nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)


class Recommendation(db.Model):
    __tablename__ = 'recommendation'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    session_id = db.Column(db.Integer, nullable=True)
    activity_type = db.Column(db.String(30), default='quiz')
    subject = db.Column(db.String(60), nullable=False)
    topic = db.Column(db.String(120), nullable=True)
    difficulty = db.Column(db.String(30), nullable=True)
    question_count = db.Column(db.Integer, default=10)
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending/accepted/completed/dismissed
    quiz_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    resolved_at = db.Column(db.DateTime, nullable=True)


class SidekickSession(db.Model):
    __tablename__ = 'sidekick_session'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    session_number = db.Column(db.Integer, nullable=False)
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    ended_at = db.Column(db.DateTime, nullable=True)
    summary = db.Column(db.Text, nullable=True)
    memory_snapshot = db.Column(db.Text, nullable=True)  # JSON profile snapshot at session start


class SidekickActivity(db.Model):
    __tablename__ = 'sidekick_activity'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    session_id = db.Column(db.Integer, db.ForeignKey('sidekick_session.id'), nullable=True)
    activity_type = db.Column(db.String(40), nullable=False)
    subject = db.Column(db.String(60), nullable=True)
    topic = db.Column(db.String(120), nullable=True)
    score = db.Column(db.Float, nullable=True)
    accuracy = db.Column(db.Float, nullable=True)
    detail = db.Column(db.Text, nullable=True)  # JSON
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SidekickMessage(db.Model):
    __tablename__ = 'sidekick_message'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    session_id = db.Column(db.Integer, db.ForeignKey('sidekick_session.id'), nullable=True, index=True)
    role = db.Column(db.String(12), nullable=False)  # user/assistant
    content = db.Column(db.Text, nullable=False)
    intent = db.Column(db.String(40), nullable=True)
    actions = db.Column(db.Text, nullable=True)  # JSON
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
