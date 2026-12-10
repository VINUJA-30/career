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
    # Round 3/4 upgrade: rubric dimension scores + final report payload.
    rubric = db.Column(db.Text, nullable=True) # JSON dict of averaged dimensions
    report_json = db.Column(db.Text, nullable=True) # JSON full round report
    duration_seconds = db.Column(db.Integer, nullable=True)

class QuestionLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('interview_session.id'), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    user_answer = db.Column(db.Text, nullable=True)
    expected_answer = db.Column(db.Text, nullable=True)
    evaluation_score = db.Column(db.Float, nullable=True)
    feedback = db.Column(db.Text, nullable=True)
    response_time_seconds = db.Column(db.Integer, nullable=True)
    # Additive: conversational round metadata.
    order_index = db.Column(db.Integer, default=0)
    topic = db.Column(db.String(120), nullable=True)
    question_type = db.Column(db.String(30), nullable=True)  # core/follow_up/behavioural
    dimensions = db.Column(db.Text, nullable=True)  # JSON rubric scores
    suggested_answer = db.Column(db.Text, nullable=True)
    missing_points = db.Column(db.Text, nullable=True)  # JSON list
    follow_up_question = db.Column(db.Text, nullable=True)


# ---------------------------------------------------------------------------
# Sidekick (Track 2) tables.
# Added additively: no existing table or column is renamed, altered or dropped.
# ---------------------------------------------------------------------------

def ensure_schema():
    """Additive SQLite migration for the round upgrade.

    db.create_all() only creates missing tables, so pre-existing databases need
    explicit ALTER TABLE ... ADD COLUMN for the new columns. Nothing is renamed,
    dropped or rewritten, so existing users, quizzes and interviews are intact.
    """
    from sqlalchemy import inspect, text

    additions = {
        'quiz': [
            ('category', "VARCHAR(30) DEFAULT 'technical'"),
            ('mode', "VARCHAR(20) DEFAULT 'general'"),
            ('duration_seconds', 'INTEGER'),
            ('started_at', 'DATETIME'),
            ('marked_count', 'INTEGER DEFAULT 0'),
            ('unanswered_count', 'INTEGER DEFAULT 0'),
        ],
        'quiz_question': [('category', "VARCHAR(30) DEFAULT 'technical'")],
        'quiz_answer': [
            ('marked_for_review', 'BOOLEAN DEFAULT 0'),
            ('time_spent_seconds', 'INTEGER'),
        ],
        'interview_session': [
            ('rubric', 'TEXT'),
            ('report_json', 'TEXT'),
            ('duration_seconds', 'INTEGER'),
        ],
        'question_log': [
            ('order_index', 'INTEGER DEFAULT 0'),
            ('topic', 'VARCHAR(120)'),
            ('question_type', 'VARCHAR(30)'),
            ('dimensions', 'TEXT'),
            ('suggested_answer', 'TEXT'),
            ('missing_points', 'TEXT'),
            ('follow_up_question', 'TEXT'),
        ],
    }

    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    for table, columns in additions.items():
        if table not in existing_tables:
            continue
        present = {col['name'] for col in inspector.get_columns(table)}
        for name, ddl in columns:
            if name in present:
                continue
            try:
                db.session.execute(text('ALTER TABLE %s ADD COLUMN %s %s' % (table, name, ddl)))
                db.session.commit()
            except Exception:  # pragma: no cover - another worker already added it
                db.session.rollback()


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
    status = db.Column(db.String(20), default='active')  # active/submitted/expired
    score = db.Column(db.Float, nullable=True)
    max_score = db.Column(db.Float, nullable=True)
    accuracy = db.Column(db.Float, nullable=True)
    time_taken_seconds = db.Column(db.Integer, nullable=True)
    source_quiz_id = db.Column(db.Integer, nullable=True)
    recommendation_reason = db.Column(db.Text, nullable=True)
    # Round 1 assessment upgrade (additive columns, defaults keep old rows valid).
    category = db.Column(db.String(30), default='technical')  # aptitude/technical/resume/mixed
    mode = db.Column(db.String(20), default='general')  # general/resume
    duration_seconds = db.Column(db.Integer, nullable=True)  # None = untimed practice
    started_at = db.Column(db.DateTime, nullable=True)
    marked_count = db.Column(db.Integer, default=0)
    unanswered_count = db.Column(db.Integer, default=0)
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
    category = db.Column(db.String(30), default='technical')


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
    marked_for_review = db.Column(db.Boolean, default=False)
    time_spent_seconds = db.Column(db.Integer, nullable=True)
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


class CodingSubmission(db.Model):
    """Every coding round attempt, including the executed test-case evidence."""
    __tablename__ = 'coding_submission'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    problem_key = db.Column(db.String(80), nullable=False, index=True)
    problem_title = db.Column(db.String(200), nullable=True)
    topic = db.Column(db.String(120), nullable=True)
    difficulty = db.Column(db.String(30), nullable=True)
    language = db.Column(db.String(30), nullable=False)
    code = db.Column(db.Text, nullable=False)
    mode = db.Column(db.String(20), default='general')  # general/resume
    status = db.Column(db.String(40), nullable=False)  # accepted/wrong_answer/runtime_error/...
    tests_passed = db.Column(db.Integer, default=0)
    tests_failed = db.Column(db.Integer, default=0)
    tests_total = db.Column(db.Integer, default=0)
    runtime_ms = db.Column(db.Float, nullable=True)
    memory_kb = db.Column(db.Float, nullable=True)
    detail = db.Column(db.Text, nullable=True)  # JSON per-test evidence + feedback
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class RoundQuestion(db.Model):
    """One asked question inside a technical (round 3) or HR (round 4) interview.

    Stored separately from QuestionLog because these rounds need per-question
    rubric dimensions, follow-up linkage and the improved answer, none of which
    the legacy log models.
    """
    __tablename__ = 'round_question'
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('interview_session.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    round_type = db.Column(db.String(20), nullable=False)  # technical / hr
    order_index = db.Column(db.Integer, default=0)
    question_key = db.Column(db.String(120), nullable=True)
    question_text = db.Column(db.Text, nullable=False)
    topic = db.Column(db.String(120), nullable=True)
    category = db.Column(db.String(120), nullable=True)
    difficulty = db.Column(db.String(30), nullable=True)
    source = db.Column(db.String(30), default='general')  # general / resume
    is_follow_up = db.Column(db.Boolean, default=False)
    answer_text = db.Column(db.Text, nullable=True)
    score = db.Column(db.Float, nullable=True)
    max_score = db.Column(db.Float, default=10)
    rubric_json = db.Column(db.Text, nullable=True)
    matched_points = db.Column(db.Text, nullable=True)  # JSON list
    missing_points = db.Column(db.Text, nullable=True)  # JSON list
    improved_answer = db.Column(db.Text, nullable=True)
    feedback = db.Column(db.Text, nullable=True)
    answered_at = db.Column(db.DateTime, nullable=True)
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
