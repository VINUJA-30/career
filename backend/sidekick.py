"""Sidekick: the adaptive preparation agent behind Career Connect (Track 2).

The module is organised as cooperating services rather than separate LLM calls
per task, which keeps the behaviour deterministic and testable:

* User Understanding  -> ``parse_*`` helpers + ``handle_chat`` state machine
* Memory              -> ``set_memory`` / ``get_profile`` / ``weak_topics``
* Planning            -> ``generate_plan`` / ``adjust_plan_for_weakness``
* Quiz                -> ``generate_quiz`` / ``submit_quiz``
* Performance         -> ``subject_performance`` / ``topic_attempt_history``
* Feedback            -> ``record_feedback``
* Sessions            -> ``start_session`` / ``session_comparison``
* Interview bridge    -> ``record_interview_performance``

Every decision is derived from database rows (QuizAnswer, TopicPerformance,
SidekickMemory) so the assistant genuinely changes behaviour between sessions.
"""

import hashlib
import json
import os
import re
from datetime import datetime

import knowledge
from models import (
    db,
    InterviewSession,
    PlanTask,
    PrepPlan,
    Quiz,
    QuizAnswer,
    QuizQuestion,
    Recommendation,
    SidekickActivity,
    SidekickMemory,
    SidekickMessage,
    SidekickSession,
    TopicPerformance,
)

PROFILE_FIELDS = ['career_goal', 'target_role', 'experience_level',
                  'focus_subjects', 'weekly_minutes', 'learning_style']

FIELD_LABELS = {
    'career_goal': 'career goal',
    'target_role': 'target job role',
    'experience_level': 'experience level',
    'focus_subjects': 'subjects to focus on',
    'weekly_minutes': 'weekly practice time',
    'learning_style': 'preferred learning style',
}

FIELD_QUESTIONS = {
    'career_goal': ("Let's start with your goal. Which role or career goal should I prepare you for? "
                    "For example: \u201cPython developer interview\u201d."),
    'target_role': "Which job role are you targeting? For example: Backend Developer, Data Analyst, Full-Stack Developer.",
    'experience_level': ("Are you preparing as a fresher or with experience? "
                         "You can answer \u201cfresher\u201d, \u201c1-3 years\u201d or \u201c5+ years\u201d."),
    'focus_subjects': ("Which subjects should we focus on first? Pick one or more: "
                       "Python, Java, SQL, DBMS, Data Structures, Aptitude, AI and Machine Learning."),
    'weekly_minutes': ("How much time can you practise each week? "
                       "For example \u201c30 minutes daily\u201d or \u201c4 hours a week\u201d."),
    'learning_style': ("How do you learn best: hands-on practice, short explanations first, "
                       "video-style walkthroughs, or a mix?"),
}

FIELD_QUICK_REPLIES = {
    'career_goal': ['Python developer interview', 'Java developer interview', 'Data analyst role', 'SQL developer role'],
    'target_role': ['Backend Developer', 'Full-Stack Developer', 'Data Analyst', 'Software Engineer'],
    'experience_level': ['Fresher', '1-3 years', '5+ years'],
    'focus_subjects': ['Python', 'Java', 'SQL', 'Data Structures'],
    'weekly_minutes': ['30 minutes daily', '1 hour daily', '4 hours a week'],
    'learning_style': ['Hands-on practice', 'Explanations first', 'Video-style', 'A mix'],
}

DIFFICULTY_MARKS = {'beginner': 1, 'intermediate': 2, 'advanced': 3}
DIFFICULTY_LEVEL = {'beginner': 0, 'intermediate': 1, 'advanced': 2}


# ---------------------------------------------------------------------------
# Configuration (thresholds are configurable, never hardcoded behaviour)
# ---------------------------------------------------------------------------

def config():
    return {
        'weak_threshold': float(os.environ.get('SIDEKICK_WEAK_THRESHOLD', '0.6')),
        'strong_threshold': float(os.environ.get('SIDEKICK_STRONG_THRESHOLD', '0.8')),
        'min_topic_evidence': int(os.environ.get('SIDEKICK_MIN_TOPIC_EVIDENCE', '2')),
        'plan_days': int(os.environ.get('SIDEKICK_PLAN_DAYS', '7')),
        'max_quiz_questions': int(os.environ.get('SIDEKICK_MAX_QUIZ_QUESTIONS', '20')),
    }


def _now():
    return datetime.utcnow()


def _loads(value, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Memory service
# ---------------------------------------------------------------------------

def set_memory(user_id, memory_type, key, content, topic=None, source=None,
               confidence=0.5, evidence=1):
    """Insert or update one memory. Never creates duplicates for the same key.

    Empty values are ignored so a failed parse can never write a null memory.
    """
    if content is None or (isinstance(content, str) and not content.strip()):
        return None, False
    row = SidekickMemory.query.filter_by(user_id=user_id, memory_type=memory_type, key=key).first()
    if row:
        changed = (row.content != content) or (row.topic != (topic or row.topic))
        if row.content != content:
            # A corrected value replaces the old one instead of accumulating evidence.
            row.evidence_count = 1
        else:
            row.evidence_count = (row.evidence_count or 0) + max(evidence, 0)
        row.content = content
        if topic:
            row.topic = topic
        if source:
            row.source_activity = source
        row.confidence = confidence
        row.updated_at = _now()
        return row, changed
    row = SidekickMemory(
        user_id=user_id, memory_type=memory_type, key=key, topic=topic,
        content=content, source_activity=source, confidence=confidence,
        evidence_count=max(evidence, 1),
    )
    db.session.add(row)
    return row, True


def get_memory(user_id, memory_type=None, key=None):
    query = SidekickMemory.query.filter_by(user_id=user_id)
    if memory_type:
        query = query.filter_by(memory_type=memory_type)
    if key:
        query = query.filter_by(key=key)
    return query.order_by(SidekickMemory.updated_at.desc()).all()


def get_memory_value(user_id, memory_type, key, default=None):
    row = SidekickMemory.query.filter_by(user_id=user_id, memory_type=memory_type, key=key).first()
    return row.content if row else default


def delete_memory(user_id, memory_id):
    row = SidekickMemory.query.filter_by(id=memory_id, user_id=user_id).first()
    if not row:
        return False
    db.session.delete(row)
    db.session.commit()
    return True


def memory_payload(user_id):
    rows = SidekickMemory.query.filter_by(user_id=user_id).order_by(
        SidekickMemory.memory_type, SidekickMemory.updated_at.desc()).all()
    return [{
        'id': r.id,
        'memory_type': r.memory_type,
        'key': r.key,
        'topic': r.topic,
        'content': r.content,
        'source_activity': r.source_activity,
        'confidence': round(r.confidence or 0, 2),
        'evidence_count': r.evidence_count or 1,
        'created_at': r.created_at.isoformat() if r.created_at else None,
        'updated_at': r.updated_at.isoformat() if r.updated_at else None,
    } for r in rows]


# ---------------------------------------------------------------------------
# User understanding: parsing free text into structured preferences
# ---------------------------------------------------------------------------

def _normalise(text):
    return re.sub(r'\s+', ' ', (text or '').strip().lower())


def parse_experience(text):
    t = _normalise(text)
    if not t:
        return None
    if any(w in t for w in ['fresher', 'no experience', 'student', 'graduate', 'just starting', 'beginner']):
        return 'beginner'
    if any(w in t for w in ['senior', 'lead', 'principal', 'expert']):
        return 'advanced'
    if any(w in t for w in ['intermediate', 'mid level', 'mid-level', 'some experience', 'working professional']):
        return 'intermediate'
    years = re.search(r'(\d+)\s*(?:\+)?\s*(?:years?|yrs?)', t)
    if years:
        n = int(years.group(1))
        if n <= 1:
            return 'beginner'
        if n <= 4:
            return 'intermediate'
        return 'advanced'
    if 'experienced' in t or 'experience' in t:
        return 'intermediate'
    return None


def parse_minutes(text):
    """Convert '30 minutes daily' / '4 hours a week' into weekly minutes."""
    t = _normalise(text)
    if not t:
        return None
    number = re.search(r'(\d+(?:\.\d+)?)', t)
    if not number:
        return None
    value = float(number.group(1))
    per_day = any(w in t for w in ['daily', 'per day', 'a day', 'each day', 'every day'])
    per_week = any(w in t for w in ['week', 'weekly'])
    if 'hour' in t or 'hr' in t:
        minutes = value * 60
    elif 'min' in t:
        minutes = value
    else:
        minutes = value * 60 if value <= 12 else value
    if per_day:
        minutes *= 7
    elif not per_week:
        # Bare number without a period is treated as daily practice.
        minutes *= 7
    return int(max(30, min(3000, round(minutes))))


def parse_learning_style(text):
    t = _normalise(text)
    if not t:
        return None
    if any(w in t for w in ['video', 'watch', 'visual']):
        return 'video'
    if any(w in t for w in ['practice', 'hands on', 'hands-on', 'coding', 'solve']):
        return 'practice'
    if any(w in t for w in ['reading', 'read', 'notes', 'theory', 'explanation', 'explain first']):
        return 'reading'
    if any(w in t for w in ['mix', 'mixed', 'both', 'all', 'combination']):
        return 'mixed'
    return None


def parse_subjects(text):
    t = _normalise(text)
    if not t:
        return []
    found = []
    for subject in knowledge.subject_names():
        if subject.lower() in t:
            found.append(subject)
    if 'ai and machine learning' in t or 'ml' in t.split() or 'machine learning' in t:
        if 'AI and Machine Learning' not in found:
            found.append('AI and Machine Learning')
    # Topic names imply their subject.
    for subject, entry in knowledge.SUBJECTS.items():
        for topic in entry['topics']:
            if topic.lower() in t and subject not in found:
                found.append(subject)
    return found


def parse_difficulty_preference(text):
    t = _normalise(text)
    if not t:
        return None
    if any(w in t for w in ['easier', 'easy', 'beginner', 'basic', 'simple', 'too hard', 'difficult', 'slow down']):
        return 'beginner'
    if any(w in t for w in ['harder', 'challenge', 'advanced', 'too easy', 'tougher']):
        return 'advanced'
    if 'intermediate' in t:
        return 'intermediate'
    return None


def _detect_answer_slot(text, pending=None):
    """Return the profile field a short chat answer most plausibly fills.

    Asking before assuming means an answer is attributed to the field it
    actually matches instead of blindly to the question asked last: "fresher"
    fills experience_level even when the pending question was about the role.
    """
    t = _normalise(text)
    if not t:
        return None
    if any(w in t for w in ['prepare for', 'preparing for', 'i want to become', 'my goal is',
                            'i want to prepare', 'goal']):
        return 'career_goal'
    if parse_experience(text):
        return 'experience_level'
    if parse_minutes(text):
        return 'weekly_minutes'
    if parse_learning_style(text) and any(
            w in t for w in ['video', 'watch', 'visual', 'practice', 'hands on', 'coding',
                             'reading', 'read', 'notes', 'theory', 'mixed', 'both', 'prefer', 'learn']):
        return 'learning_style'
    if derive_target_role(text) and any(
            w in t for w in ['developer', 'engineer', 'analyst', 'scientist', 'tester',
                             'manager', 'designer', 'consultant', 'intern']):
        return 'target_role'
    if parse_subjects(text):
        return 'focus_subjects'
    return None


def derive_target_role(goal_text):
    t = _normalise(goal_text)
    if not t:
        return None
    roles = ['data scientist', 'data analyst', 'backend developer', 'frontend developer',
             'full stack developer', 'full-stack developer', 'software developer',
             'software engineer', 'qa engineer', 'tester', 'ml engineer',
             'machine learning engineer', 'devops engineer', 'analyst', 'developer',
             'engineer', 'intern']
    subject = knowledge.find_subject(t)
    for role in roles:
        if role in t:
            pretty = role.replace('full-stack', 'Full-Stack').replace('full stack', 'Full-Stack').title()
            if subject and subject.lower() not in pretty.lower():
                return f'{subject} {pretty}'.replace('  ', ' ')
            return pretty
    if subject:
        return f'{subject} Developer'
    return None


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def get_profile(user_id):
    profile = {
        'career_goal': None,
        'target_role': None,
        'experience_level': None,
        'focus_subjects': [],
        'weekly_minutes': None,
        'learning_style': None,
        'difficulty_preference': None,
    }
    goal = get_memory_value(user_id, 'career_goal', 'career_goal')
    if goal:
        profile['career_goal'] = goal
    for row in SidekickMemory.query.filter_by(user_id=user_id, memory_type='profile').all():
        if row.key in ('focus_subjects',):
            profile['focus_subjects'] = _loads(row.content, []) or []
        elif row.key == 'weekly_minutes':
            try:
                profile['weekly_minutes'] = int(row.content)
            except (TypeError, ValueError):
                profile['weekly_minutes'] = None
        elif row.key in profile:
            profile[row.key] = row.content
    pref = get_memory_value(user_id, 'learning_preference', 'difficulty_preference')
    if pref:
        profile['difficulty_preference'] = pref
    style = get_memory_value(user_id, 'learning_preference', 'learning_style')
    if style:
        profile['learning_style'] = style
    profile['missing_fields'] = missing_fields(profile)
    profile['complete'] = not profile['missing_fields']
    return profile


def missing_fields(profile):
    missing = []
    for field in PROFILE_FIELDS:
        value = profile.get(field)
        if field == 'focus_subjects':
            if not value:
                missing.append(field)
        elif field == 'weekly_minutes':
            if not value:
                missing.append(field)
        elif not value:
            missing.append(field)
    return missing


def save_profile_field(user_id, field, value, source='chat'):
    """Persist one profile field in the right memory category."""
    if field == 'career_goal':
        cleaned = value.strip() if isinstance(value, str) else value
        set_memory(user_id, 'career_goal', 'career_goal', cleaned, source=source,
                   topic=knowledge.find_subject(cleaned), confidence=0.9)
        role = derive_target_role(cleaned)
        if role and not get_profile(user_id).get('target_role'):
            set_memory(user_id, 'profile', 'target_role', role, source=source, confidence=0.6)
        return cleaned
    if field == 'focus_subjects':
        subjects = value if isinstance(value, list) else parse_subjects(value)
        set_memory(user_id, 'profile', 'focus_subjects', json.dumps(subjects),
                   topic=subjects[0] if subjects else None, source=source, confidence=0.9)
        return subjects
    if field == 'weekly_minutes':
        minutes = value if isinstance(value, int) else parse_minutes(value)
        set_memory(user_id, 'profile', 'weekly_minutes', str(minutes), source=source, confidence=0.9)
        return minutes
    if field == 'learning_style':
        style = value if isinstance(value, str) and value in ('video', 'practice', 'reading', 'mixed') \
            else parse_learning_style(value)
        set_memory(user_id, 'learning_preference', 'learning_style', style, source=source, confidence=0.8)
        return style
    if field == 'experience_level':
        level = value if isinstance(value, str) and value in DIFFICULTY_LEVEL else parse_experience(value)
        set_memory(user_id, 'skill', 'experience_level', level, source=source, confidence=0.9)
        set_memory(user_id, 'profile', 'experience_level', level, source=source, confidence=0.9)
        return level
    if field == 'target_role':
        role = value.strip() if isinstance(value, str) else value
        if not role:
            return None
        set_memory(user_id, 'profile', 'target_role', role, source=source, confidence=0.9)
        return role
    if field == 'difficulty_preference':
        pref = value if value in DIFFICULTY_LEVEL else parse_difficulty_preference(value)
        if pref:
            set_memory(user_id, 'learning_preference', 'difficulty_preference', pref,
                       source=source, confidence=0.9)
        return pref
    raise ValueError(f'Unknown profile field: {field}')


def update_profile(user_id, payload, source='profile_form'):
    """Bulk profile update from the UI. Returns (profile, changes)."""
    changes = []
    for field, raw in (payload or {}).items():
        if field not in PROFILE_FIELDS:
            continue
        if raw in (None, '', []):
            continue
        before = get_profile(user_id).get(field)
        value = save_profile_field(user_id, field, raw, source=source)
        after = get_profile(user_id).get(field)
        if before != after:
            changes.append({'field': field, 'before': before, 'after': after})
    if changes:
        record_activity(user_id, None, 'profile_update', detail={'changes': changes})
        if get_profile(user_id)['complete'] and not active_plan(user_id):
            generate_plan(user_id, reason='profile_completed')
    db.session.commit()
    return get_profile(user_id), changes


# ---------------------------------------------------------------------------
# Performance analysis
# ---------------------------------------------------------------------------

def topic_performance_rows(user_id, subject=None):
    query = TopicPerformance.query.filter_by(user_id=user_id)
    if subject:
        query = query.filter_by(subject=subject)
    return query.all()


def subject_performance(user_id, subject=None):
    cfg = config()
    rows = topic_performance_rows(user_id, subject)
    result = []
    for row in rows:
        evidence = row.questions_answered or 0
        accuracy = round(row.accuracy or 0, 4)
        status = 'insufficient'
        if evidence >= cfg['min_topic_evidence']:
            if accuracy < cfg['weak_threshold']:
                status = 'weak'
            elif accuracy >= cfg['strong_threshold']:
                status = 'strong'
            else:
                status = 'developing'
        result.append({
            'subject': row.subject,
            'topic': row.topic,
            'questions_answered': evidence,
            'correct_answers': row.correct_answers or 0,
            'attempts': row.attempts or 0,
            'accuracy': accuracy,
            'accuracy_pct': round(accuracy * 100, 1),
            'status': status,
            'last_difficulty': row.last_difficulty,
            'last_attempt_at': row.last_attempt_at.isoformat() if row.last_attempt_at else None,
        })
    result.sort(key=lambda r: (r['accuracy'], -r['questions_answered']))
    return result


def weak_topics(user_id, subject=None, require_evidence=True):
    cfg = config()
    items = subject_performance(user_id, subject)
    weak = [r for r in items if r['status'] == 'weak' or
            (not require_evidence and r['accuracy'] < cfg['weak_threshold'])]
    if require_evidence:
        weak = [r for r in weak if r['questions_answered'] >= cfg['min_topic_evidence']]
    return weak


def strong_topics(user_id, subject=None):
    return [r for r in subject_performance(user_id, subject) if r['status'] == 'strong']


def topic_attempt_history(user_id, subject, topic):
    """Per-attempt accuracy for one topic — the improvement table."""
    rows = (db.session.query(QuizAnswer, Quiz)
            .join(Quiz, QuizAnswer.quiz_id == Quiz.id)
            .filter(QuizAnswer.user_id == user_id, Quiz.subject == subject, QuizAnswer.topic == topic)
            .order_by(Quiz.submitted_at.asc(), Quiz.id.asc())
            .all())
    grouped = {}
    order = []
    for answer, quiz in rows:
        if quiz.id not in grouped:
            grouped[quiz.id] = {
                'quiz_id': quiz.id,
                'date': quiz.submitted_at.isoformat() if quiz.submitted_at else None,
                'subject': quiz.subject,
                'topic': topic,
                'correct': 0,
                'total': 0,
            }
            order.append(quiz.id)
        grouped[quiz.id]['total'] += 1
        if answer.is_correct:
            grouped[quiz.id]['correct'] += 1
    history = [grouped[qid] for qid in order]
    for item in history:
        item['accuracy'] = round(item['correct'] / item['total'], 4) if item['total'] else 0
        item['accuracy_pct'] = round(item['accuracy'] * 100, 1)
    return history


def subject_recent_accuracy(user_id, subject):
    """Accuracy of the most recent submitted quiz for a subject."""
    quiz = (Quiz.query.filter_by(user_id=user_id, subject=subject, status='submitted')
            .order_by(Quiz.submitted_at.desc()).first())
    if not quiz:
        return None, 0
    return (quiz.accuracy or 0), (quiz.question_count or 0)


def difficulty_for_accuracy(accuracy, evidence):
    cfg = config()
    if accuracy is None or evidence < cfg['min_topic_evidence']:
        return 'beginner'
    if accuracy < 0.6:
        return 'beginner'
    if accuracy < cfg['strong_threshold']:
        return 'intermediate'
    return 'advanced'


def band_label(accuracy):
    if accuracy is None:
        return 'starting point'
    if accuracy < 0.4:
        return 'foundation building'
    if accuracy < 0.6:
        return 'focused practice'
    if accuracy < 0.8:
        return 'intermediate'
    return 'advanced'


# ---------------------------------------------------------------------------
# Quiz engine
# ---------------------------------------------------------------------------

def _answered_bank_keys(user_id, subject=None):
    """Bank keys the user already answered, split into correct and incorrect."""
    query = (db.session.query(QuizQuestion.bank_key, QuizAnswer.is_correct)
             .join(QuizAnswer, QuizAnswer.question_id == QuizQuestion.id)
             .filter(QuizQuestion.user_id == user_id))
    correct, incorrect = set(), set()
    for bank_key, is_correct in query.all():
        if not bank_key:
            continue
        (correct if is_correct else incorrect).add(bank_key)
    return correct, incorrect


def _ai_questions(subject, topics, difficulty, count):
    """Optional LLM augmentation. Returns [] when no key is configured."""
    try:
        import agents
    except Exception:
        return []
    if not agents.llm_available():
        return []
    topic_text = ', '.join(topics) if topics else ', '.join(knowledge.all_topics(subject)[:3])
    system = ('You write multiple-choice practice questions for interview preparation. '
              'Return JSON: {"questions": [{"question": str, "options": [4 strings], '
              '"answer": int index of the correct option, "explanation": str, "topic": str, '
              '"difficulty": "beginner|intermediate|advanced"}]}. '
              'Questions must be factually correct and self-contained.')
    prompt = (f'Subject: {subject}. Focus topics: {topic_text}. Difficulty: {difficulty}. '
              f'Create {count} new questions.')
    try:
        data = agents.unified_query(prompt, system, is_json=True)
    except Exception:
        return []
    if not isinstance(data, dict):
        return []
    items = data.get('questions') or []
    valid = []
    for item in items:
        if not isinstance(item, dict):
            continue
        options = item.get('options')
        answer = item.get('answer')
        question = (item.get('question') or '').strip()
        if not question or not isinstance(options, list) or len(options) != 4:
            continue
        if not isinstance(answer, int) or not 0 <= answer <= 3:
            continue
        topic = item.get('topic') if item.get('topic') in knowledge.all_topics(subject) \
            else (topics[0] if topics else knowledge.all_topics(subject)[0])
        diff = item.get('difficulty') if item.get('difficulty') in DIFFICULTY_LEVEL else difficulty
        valid.append({
            'id': 'ai-' + hashlib.sha1(question.encode('utf-8')).hexdigest()[:12],
            'topic': topic,
            'difficulty': diff,
            'question': question,
            'options': [str(o) for o in options],
            'answer': answer,
            'explanation': (item.get('explanation') or '').strip() or 'Review the underlying concept.',
            'marks': DIFFICULTY_MARKS.get(diff, 1),
            'generated': True,
        })
    return valid


def generate_quiz(user_id, subject, question_count=10, difficulty=None, topics=None,
                  session_id=None, source_quiz_id=None, reason=None):
    """Build an adaptive quiz from real performance data."""
    cfg = config()
    subject = subject or ''
    if subject not in knowledge.SUBJECTS:
        raise ValueError(f'Unknown subject: {subject}')
    try:
        question_count = int(question_count or 10)
    except (TypeError, ValueError):
        question_count = 10
    question_count = max(3, min(cfg['max_quiz_questions'], question_count))

    perf = subject_performance(user_id, subject)
    perf_map = {row['topic']: row for row in perf}
    weak = [row for row in weak_topics(user_id, subject)]
    weak_names = [row['topic'] for row in weak]
    requested_topics = [t for t in (topics or []) if t in knowledge.all_topics(subject)]

    target_topics = requested_topics or weak_names[:3]
    if not target_topics:
        profile = get_profile(user_id)
        for topic in knowledge.all_topics(subject):
            if perf_map.get(topic, {}).get('questions_answered', 0) == 0:
                target_topics.append(topic)
            if len(target_topics) >= 2:
                break
    if not target_topics:
        target_topics = knowledge.all_topics(subject)[:2]

    recent_accuracy, recent_evidence = subject_recent_accuracy(user_id, subject)
    if not difficulty:
        if recent_accuracy is None:
            profile = get_profile(user_id)
            level = profile.get('experience_level')
            pref = profile.get('difficulty_preference')
            difficulty = pref or ('beginner' if level in (None, 'beginner') else
                                  'intermediate' if level == 'intermediate' else 'advanced')
        else:
            difficulty = difficulty_for_accuracy(recent_accuracy, recent_evidence)
    difficulty = difficulty if difficulty in DIFFICULTY_LEVEL else 'beginner'

    correct_keys, incorrect_keys = _answered_bank_keys(user_id, subject)
    pool = knowledge.questions_for(subject)
    ai_pool = _ai_questions(subject, target_topics, difficulty, max(4, question_count // 2))
    if ai_pool:
        known = {(q['question'] or '').strip().lower() for q in pool}
        pool = pool + [q for q in ai_pool if (q['question'] or '').strip().lower() not in known]

    def score(question):
        value = 0.0
        if question['topic'] in target_topics:
            value += 6
        if question['difficulty'] == difficulty:
            value += 4
        else:
            value -= abs(DIFFICULTY_LEVEL.get(question['difficulty'], 0) -
                         DIFFICULTY_LEVEL.get(difficulty, 0))
        if question['id'] in incorrect_keys:
            value += 5  # previously answered incorrectly gets priority
        elif question['id'] in correct_keys:
            value -= 8  # avoid unnecessary repetition
        else:
            value += 1
        return value

    ranked = sorted(pool, key=score, reverse=True)
    selected = []
    topic_counts = {}
    per_topic_cap = max(2, int(round(question_count * 0.5)))
    for question in ranked:
        if len(selected) >= question_count:
            break
        topic = question['topic']
        if topic_counts.get(topic, 0) >= per_topic_cap:
            continue
        if any(q['id'] == question['id'] for q in selected):
            continue
        selected.append(question)
        topic_counts[topic] = topic_counts.get(topic, 0) + 1

    # Relax the diversity cap if the subject has too few topics.
    for question in ranked:
        if len(selected) >= question_count:
            break
        if not any(q['id'] == question['id'] for q in selected):
            selected.append(question)

    if len(selected) < question_count:
        # Last resort: reuse least recently answered questions from the bank.
        extra = sorted(pool, key=score, reverse=True)
        for question in extra:
            if len(selected) >= question_count:
                break
            if not any(q['id'] == question['id'] for q in selected):
                selected.append(question)

    if not reason:
        # Every quiz explains itself, including one the user asked for directly.
        if weak_names:
            reason = ('Focused on %s because your recent results there were below target.'
                      % ', '.join(weak_names[:3]))
        else:
            reason = ('Baseline coverage of %s because you have no stored results there yet.'
                      % ', '.join(target_topics[:2]))
        reason += ' Difficulty: %s.' % difficulty

    quiz = Quiz(user_id=user_id, subject=subject, difficulty=difficulty,
                question_count=len(selected), status='active',
                source_quiz_id=source_quiz_id, recommendation_reason=reason)
    db.session.add(quiz)
    db.session.flush()

    for index, question in enumerate(selected):
        db.session.add(QuizQuestion(
            quiz_id=quiz.id, user_id=user_id, order_index=index,
            bank_key=question['id'], question_text=question['question'],
            options=json.dumps(question['options']), correct_index=question['answer'],
            explanation=question['explanation'], topic=question['topic'],
            difficulty=question['difficulty'],
            marks=question.get('marks') or DIFFICULTY_MARKS.get(question['difficulty'], 1),
        ))

    db.session.commit()
    record_activity(user_id, session_id, 'quiz_generated', subject=subject,
                    topic=target_topics[0] if target_topics else None,
                    detail={'quiz_id': quiz.id, 'difficulty': difficulty,
                            'topics': target_topics, 'question_count': quiz.question_count})
    return quiz_payload(user_id, quiz.id)


def _owned_quiz(user_id, quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, user_id=user_id).first()
    if not quiz:
        raise LookupError('Quiz not found')
    return quiz


def quiz_payload(user_id, quiz_id, include_answers=False):
    quiz = _owned_quiz(user_id, quiz_id)
    questions = (QuizQuestion.query.filter_by(quiz_id=quiz.id)
                 .order_by(QuizQuestion.order_index).all())
    submitted = quiz.status == 'submitted'
    payload = {
        'id': quiz.id,
        'subject': quiz.subject,
        'difficulty': quiz.difficulty,
        'status': quiz.status,
        'question_count': quiz.question_count,
        'score': quiz.score,
        'max_score': quiz.max_score,
        'accuracy': quiz.accuracy,
        'time_taken_seconds': quiz.time_taken_seconds,
        'recommendation_reason': quiz.recommendation_reason,
        'created_at': quiz.created_at.isoformat() if quiz.created_at else None,
        'submitted_at': quiz.submitted_at.isoformat() if quiz.submitted_at else None,
        'questions': [],
    }
    answers = {}
    if submitted:
        for answer in QuizAnswer.query.filter_by(quiz_id=quiz.id).all():
            answers[answer.question_id] = answer
    for q in questions:
        item = {
            'id': q.id,
            'question': q.question_text,
            'options': _loads(q.options, []),
            'topic': q.topic,
            'difficulty': q.difficulty,
            'marks': q.marks,
            'order_index': q.order_index,
        }
        if include_answers or submitted:
            item['correct_index'] = q.correct_index
            item['explanation'] = q.explanation
        if q.id in answers:
            item['selected_index'] = answers[q.id].selected_index
            item['is_correct'] = answers[q.id].is_correct
        payload['questions'].append(item)
    return payload


def submit_quiz(user_id, quiz_id, answers, time_taken=None, session_id=None):
    """Grade a quiz, update topic performance + memory, recommend the next quiz."""
    quiz = _owned_quiz(user_id, quiz_id)
    if quiz.status == 'submitted':
        # Duplicate-submission protection: return the stored result unchanged.
        result = quiz_result(user_id, quiz.id)
        result['duplicate'] = True
        return result

    questions = (QuizQuestion.query.filter_by(quiz_id=quiz.id)
                 .order_by(QuizQuestion.order_index).all())
    if not questions:
        raise ValueError('Quiz has no questions')

    answers = answers or {}
    score = 0.0
    max_score = 0.0
    correct_count = 0
    topic_stats = {}
    difficulty_stats = {}

    for question in questions:
        raw = answers.get(str(question.id), answers.get(question.id))
        try:
            selected = int(raw) if raw is not None and raw != '' else None
        except (TypeError, ValueError):
            selected = None
        if selected is not None and not 0 <= selected < len(_loads(question.options, [])):
            selected = None
        is_correct = selected is not None and selected == question.correct_index
        marks = question.marks or DIFFICULTY_MARKS.get(question.difficulty, 1)
        awarded = marks if is_correct else 0
        max_score += marks
        score += awarded
        if is_correct:
            correct_count += 1
        db.session.add(QuizAnswer(
            quiz_id=quiz.id, question_id=question.id, user_id=user_id,
            selected_index=selected, is_correct=is_correct, topic=question.topic,
            difficulty=question.difficulty, marks_awarded=awarded,
        ))
        topic_stats.setdefault(question.topic, {'total': 0, 'correct': 0})
        topic_stats[question.topic]['total'] += 1
        if is_correct:
            topic_stats[question.topic]['correct'] += 1
        difficulty_stats.setdefault(question.difficulty, {'total': 0, 'correct': 0})
        difficulty_stats[question.difficulty]['total'] += 1
        if is_correct:
            difficulty_stats[question.difficulty]['correct'] += 1

    accuracy = round(score / max_score, 4) if max_score else 0.0
    quiz.score = score
    quiz.max_score = max_score
    quiz.accuracy = accuracy
    quiz.status = 'submitted'
    quiz.submitted_at = _now()
    if time_taken is not None:
        try:
            quiz.time_taken_seconds = int(time_taken)
        except (TypeError, ValueError):
            quiz.time_taken_seconds = None
    db.session.flush()

    _update_topic_performance(user_id, quiz.subject, topic_stats, quiz.difficulty)
    _sync_topic_memory(user_id, quiz.subject, source=f'quiz:{quiz.id}')
    recommendation = _create_next_recommendation(user_id, quiz, topic_stats, session_id)

    db.session.commit()
    weak = [name for name, stats in topic_stats.items()
            if stats['total'] >= config()['min_topic_evidence'] and
            stats['correct'] / stats['total'] < config()['weak_threshold']]
    record_activity(user_id, session_id, 'quiz_submitted', subject=quiz.subject,
                    topic=weak[0] if weak else None, score=score, accuracy=accuracy,
                    detail={'quiz_id': quiz.id, 'difficulty': quiz.difficulty,
                            'weak_topics': weak, 'score': score, 'max_score': max_score})
    if weak:
        adjust_plan_for_weakness(user_id, quiz.subject, weak[0],
                                 topic_stats[weak[0]]['correct'] / topic_stats[weak[0]]['total'])
        db.session.commit()
    set_memory(user_id, 'quiz_performance', f'quiz:{quiz.id}',
               json.dumps({'subject': quiz.subject, 'score': score, 'max_score': max_score,
                           'accuracy': accuracy, 'difficulty': quiz.difficulty,
                           'weak_topics': weak, 'date': quiz.submitted_at.isoformat()}),
               topic=quiz.subject, source=f'quiz:{quiz.id}', confidence=0.9)

    db.session.commit()
    return quiz_result(user_id, quiz.id)


def _update_topic_performance(user_id, subject, topic_stats, difficulty):
    for topic, stats in topic_stats.items():
        row = TopicPerformance.query.filter_by(user_id=user_id, subject=subject, topic=topic).first()
        if not row:
            row = TopicPerformance(user_id=user_id, subject=subject, topic=topic,
                                   questions_answered=0, correct_answers=0, attempts=0)
            db.session.add(row)
        row.questions_answered = (row.questions_answered or 0) + stats['total']
        row.correct_answers = (row.correct_answers or 0) + stats['correct']
        row.attempts = (row.attempts or 0) + 1
        row.accuracy = round(row.correct_answers / row.questions_answered, 4) \
            if row.questions_answered else 0
        row.last_difficulty = difficulty
        row.last_attempt_at = _now()
        row.updated_at = _now()


def _sync_topic_memory(user_id, subject, source='quiz'):
    """Keep weak/strong memory in sync with measured topic accuracy."""
    cfg = config()
    for row in subject_performance(user_id, subject):
        key = f'topic:{row["subject"]}:{row["topic"]}'
        if row['status'] == 'weak':
            set_memory(user_id, 'weak_area', key, row['topic'], topic=row['subject'],
                       source=source, confidence=min(0.95, 0.5 + row['accuracy']),
                       evidence=0)
            stale = SidekickMemory.query.filter_by(user_id=user_id, memory_type='strong_area', key=key).first()
            if stale:
                db.session.delete(stale)
        elif row['status'] == 'strong':
            set_memory(user_id, 'strong_area', key, row['topic'], topic=row['subject'],
                       source=source, confidence=min(0.95, 0.5 + row['accuracy']),
                       evidence=0)
            stale = SidekickMemory.query.filter_by(user_id=user_id, memory_type='weak_area', key=key).first()
            if stale:
                db.session.delete(stale)


def _create_next_recommendation(user_id, quiz, topic_stats, session_id=None):
    subject = quiz.subject
    history = []
    for topic in topic_stats:
        history.extend(topic_attempt_history(user_id, subject, topic))
    weakest = None
    for topic, stats in sorted(topic_stats.items(), key=lambda kv: kv[1]['correct'] / kv[1]['total']):
        accuracy = stats['correct'] / stats['total']
        attempts = topic_attempt_history(user_id, subject, topic)
        if attempts:
            latest = attempts[-1]['accuracy']
            previous = attempts[-2]['accuracy'] if len(attempts) > 1 else None
        else:
            latest, previous = accuracy, None
        if weakest is None:
            weakest = {'topic': topic, 'accuracy': latest, 'previous': previous,
                       'total': stats['total'], 'correct': stats['correct']}
    if not weakest:
        return None

    topic = weakest['topic']
    previous_accuracy = weakest['previous']
    evidence = sum(1 for a in QuizAnswer.query.join(Quiz, QuizAnswer.quiz_id == Quiz.id)
                   .filter(QuizAnswer.user_id == user_id, Quiz.subject == subject,
                           QuizAnswer.topic == topic).all())
    difficulty = difficulty_for_accuracy(weakest['accuracy'], evidence)
    improvement = None
    if previous_accuracy is not None:
        improvement = round(weakest['accuracy'] - previous_accuracy, 4)

    reason_bits = [f'Your latest {subject} {topic} result was '
                   f'{round(weakest["accuracy"] * 100)}% ({weakest["correct"]}/{weakest["total"]} correct).']
    if improvement is not None and improvement > 0:
        reason_bits.append(f'That is an improvement of {round(improvement * 100)} points.')
    elif improvement is not None and improvement < 0:
        reason_bits.append(f'That is {abs(round(improvement * 100))} points lower than your previous attempt.')
    if weakest['accuracy'] < 0.4:
        reason_bits.append('Start with beginner questions and read each explanation.')
    reason_bits.append(f'Recommended difficulty: {difficulty}.')
    reason = ' '.join(reason_bits)

    # Close out previous pending recommendations for this user.
    for old in Recommendation.query.filter_by(user_id=user_id, status='pending').all():
        old.status = 'superseded'
        old.resolved_at = _now()

    recommendation = Recommendation(
        user_id=user_id, session_id=session_id, activity_type='quiz', subject=subject,
        topic=topic, difficulty=difficulty, question_count=min(10, max(5, weakest['total'])),
        reason=reason, status='pending',
    )
    db.session.add(recommendation)
    db.session.commit()
    return recommendation


def quiz_result(user_id, quiz_id):
    quiz = _owned_quiz(user_id, quiz_id)
    payload = quiz_payload(user_id, quiz.id, include_answers=True)
    answers = QuizAnswer.query.filter_by(quiz_id=quiz.id).all()
    topic_map = {}
    difficulty_map = {}
    for answer in answers:
        t = topic_map.setdefault(answer.topic, {'topic': answer.topic, 'total': 0, 'correct': 0})
        t['total'] += 1
        t['correct'] += 1 if answer.is_correct else 0
        d = difficulty_map.setdefault(answer.difficulty,
                                      {'difficulty': answer.difficulty, 'total': 0, 'correct': 0})
        d['total'] += 1
        d['correct'] += 1 if answer.is_correct else 0
    cfg = config()
    topic_analysis = []
    for item in sorted(topic_map.values(), key=lambda x: x['correct'] / x['total']):
        accuracy = round(item['correct'] / item['total'], 4) if item['total'] else 0
        status = 'insufficient'
        if item['total'] >= cfg['min_topic_evidence']:
            status = 'weak' if accuracy < cfg['weak_threshold'] else (
                'strong' if accuracy >= cfg['strong_threshold'] else 'developing')
        elif accuracy < cfg['weak_threshold']:
            status = 'needs_more_evidence'
        topic_analysis.append({
            'topic': item['topic'], 'total': item['total'], 'correct': item['correct'],
            'accuracy': accuracy, 'accuracy_pct': round(accuracy * 100, 1),
            'status': status,
        })
    difficulty_analysis = []
    for item in sorted(difficulty_map.values(), key=lambda x: DIFFICULTY_LEVEL.get(x['difficulty'], 0)):
        accuracy = round(item['correct'] / item['total'], 4) if item['total'] else 0
        difficulty_analysis.append({
            'difficulty': item['difficulty'], 'total': item['total'],
            'correct': item['correct'], 'accuracy': accuracy,
            'accuracy_pct': round(accuracy * 100, 1),
        })

    recommendation = Recommendation.query.filter_by(
        user_id=user_id, subject=quiz.subject, status='pending').order_by(
        Recommendation.created_at.desc()).first()
    comparison = []
    seen = set()
    for item in topic_analysis:
        for attempt in topic_attempt_history(user_id, quiz.subject, item['topic']):
            if attempt['quiz_id'] not in seen:
                comparison.append(attempt)
                seen.add(attempt['quiz_id'])

    return {
        'quiz_id': quiz.id,
        'subject': quiz.subject,
        'difficulty': quiz.difficulty,
        'score': quiz.score,
        'max_score': quiz.max_score,
        'accuracy': quiz.accuracy,
        'accuracy_pct': round((quiz.accuracy or 0) * 100, 1),
        'total_questions': quiz.question_count,
        'correct_count': sum(1 for a in answers if a.is_correct),
        'incorrect_count': sum(1 for a in answers if not a.is_correct),
        'time_taken_seconds': quiz.time_taken_seconds,
        'submitted_at': quiz.submitted_at.isoformat() if quiz.submitted_at else None,
        'topic_analysis': topic_analysis,
        'difficulty_analysis': difficulty_analysis,
        'weak_topics': [t['topic'] for t in topic_analysis if t['status'] == 'weak'],
        'strong_topics': [t['topic'] for t in topic_analysis if t['status'] == 'strong'],
        'questions': payload['questions'],
        'recommendation': recommendation_payload(recommendation) if recommendation else None,
        'attempt_history': sorted(comparison, key=lambda x: x['date'] or ''),
        'duplicate': False,
    }


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------

def recommendation_payload(row):
    if not row:
        return None
    return {
        'id': row.id,
        'activity_type': row.activity_type,
        'subject': row.subject,
        'topic': row.topic,
        'difficulty': row.difficulty,
        'question_count': row.question_count,
        'reason': row.reason,
        'status': row.status,
        'quiz_id': row.quiz_id,
        'created_at': row.created_at.isoformat() if row.created_at else None,
    }


def current_recommendation(user_id):
    row = (Recommendation.query.filter_by(user_id=user_id, status='pending')
           .order_by(Recommendation.created_at.desc()).first())
    if row:
        return recommendation_payload(row)
    return build_recommendation(user_id)


def build_recommendation(user_id, subject=None, session_id=None):
    """Explain the next best activity using measured evidence."""
    cfg = config()
    profile = get_profile(user_id)
    if not subject:
        weak = weak_topics(user_id)
        if weak:
            subject = weak[0]['subject']
        elif profile.get('focus_subjects'):
            subject = profile['focus_subjects'][0]
        else:
            subject = 'Python'
    subject = subject if subject in knowledge.SUBJECTS else 'Python'
    weak = weak_topics(user_id, subject)
    recent_accuracy, recent_evidence = subject_recent_accuracy(user_id, subject)

    if weak:
        target = weak[0]
        difficulty = difficulty_for_accuracy(target['accuracy'], target['questions_answered'])
        reason = (f'Your {subject} {target["topic"]} accuracy is '
                  f'{target["accuracy_pct"]}% across {target["questions_answered"]} questions, '
                  f'so this quiz targets {target["topic"]} at {difficulty} level.')
        topic = target['topic']
        count = 10
    elif recent_accuracy is None:
        level = profile.get('experience_level')
        difficulty = 'beginner' if level in (None, 'beginner') else (
            'intermediate' if level == 'intermediate' else 'advanced')
        reason = (f'You have no {subject} attempts yet, so this baseline quiz checks your '
                  f'{subject} level before I plan the next step.')
        topic = knowledge.all_topics(subject)[0]
        count = 10
    else:
        difficulty = difficulty_for_accuracy(recent_accuracy, recent_evidence)
        topic = None
        reason = (f'Your last {subject} quiz scored {round(recent_accuracy * 100)}%, '
                  f'so the next step is {band_label(recent_accuracy)} at {difficulty} level.')
        count = 10

    row = Recommendation(user_id=user_id, session_id=session_id, activity_type='quiz',
                         subject=subject, topic=topic, difficulty=difficulty,
                         question_count=count, reason=reason, status='pending')
    db.session.add(row)
    db.session.commit()
    return recommendation_payload(row)


def accept_recommendation(user_id, recommendation_id, overrides=None):
    row = Recommendation.query.filter_by(id=recommendation_id, user_id=user_id).first()
    if not row:
        raise LookupError('Recommendation not found')
    overrides = overrides or {}
    quiz = generate_quiz(
        user_id,
        subject=overrides.get('subject') or row.subject,
        question_count=overrides.get('question_count') or row.question_count,
        difficulty=overrides.get('difficulty') or row.difficulty,
        topics=overrides.get('topics') or ([row.topic] if row.topic else None),
        session_id=row.session_id,
        reason=row.reason,
    )
    row.status = 'accepted'
    row.quiz_id = quiz['id']
    row.resolved_at = _now()
    db.session.commit()
    quiz['recommendation_id'] = row.id
    return quiz


def dismiss_recommendation(user_id, recommendation_id):
    row = Recommendation.query.filter_by(id=recommendation_id, user_id=user_id).first()
    if not row:
        return False
    row.status = 'dismissed'
    row.resolved_at = _now()
    db.session.commit()
    return True


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------

def active_plan(user_id):
    return (PrepPlan.query.filter_by(user_id=user_id, status='active')
            .order_by(PrepPlan.created_at.desc()).first())


def _pick_topic(subject, perf_map, used, weak_names):
    topics = knowledge.all_topics(subject)
    if not topics:
        return None
    for topic in weak_names:
        if topic not in used:
            return topic
    unseen = [t for t in topics if perf_map.get(t, {}).get('questions_answered', 0) == 0]
    for topic in unseen:
        if topic not in used:
            return topic
    for topic in topics:
        if topic not in used:
            return topic
    return topics[0]


def generate_plan(user_id, reason=None, session_id=None):
    """Create a personalised 7-day plan from confirmed preferences + weaknesses."""
    cfg = config()
    profile = get_profile(user_id)
    missing = profile['missing_fields']
    if missing:
        raise ValueError('Missing profile information: ' + ', '.join(FIELD_LABELS[m] for m in missing))

    for old in PrepPlan.query.filter_by(user_id=user_id, status='active').all():
        old.status = 'archived'
        old.updated_at = _now()

    subjects = profile['focus_subjects'] or [
        knowledge.find_subject(profile['career_goal'] or '') or 'Python']
    weekly_minutes = profile['weekly_minutes'] or 210
    per_day = max(15, min(180, round(weekly_minutes / 7 / 5) * 5))
    style = profile['learning_style'] or 'mixed'
    level = profile['experience_level'] or 'beginner'
    base_difficulty = 'beginner' if level == 'beginner' else (
        'intermediate' if level == 'intermediate' else 'advanced')

    perf_map = {}
    weak_names = []
    for subject in subjects:
        for row in subject_performance(user_id, subject):
            perf_map[(row['subject'], row['topic'])] = row
        weak_names.extend([w['topic'] for w in weak_topics(user_id, subject)])

    plan = PrepPlan(user_id=user_id, title=f'{profile["career_goal"]} – {cfg["plan_days"]}-day plan',
                    goal=profile['career_goal'], target_role=profile['target_role'],
                    experience_level=profile['experience_level'],
                    weekly_minutes=weekly_minutes, learning_style=style, status='active')
    db.session.add(plan)
    db.session.flush()

    used = set()
    days = cfg['plan_days']
    task_templates = ['learn', 'quiz', 'practice', 'quiz', 'interview', 'quiz', 'review']
    for day in range(1, days + 1):
        subject = subjects[(day - 1) % len(subjects)]
        topic = _pick_topic(subject, {k[1]: v for k, v in perf_map.items() if k[0] == subject},
                            used, [w for w in weak_names if w in knowledge.all_topics(subject)])
        used.add(topic)
        kind = task_templates[(day - 1) % len(task_templates)]
        weak_row = perf_map.get((subject, topic))
        topic_difficulty = base_difficulty
        if weak_row and weak_row['status'] == 'weak':
            topic_difficulty = 'beginner'
        if kind == 'learn':
            title = f'{subject}: learn {topic}'
            description = (f'Study the core ideas of {topic}. Write a short summary in your own words, '
                           f'then note two questions you still have.')
            activity_type = 'reading'
        elif kind == 'quiz':
            title = f'{subject}: {topic} quiz'
            description = (f'Take a {topic_difficulty} quiz on {topic}. Read every explanation after '
                           f'submitting so mistakes turn into notes.')
            activity_type = 'quiz'
        elif kind == 'practice':
            title = f'{subject}: hands-on {topic} practice'
            description = (f'Solve 3 coding or query exercises about {topic}. Focus on understanding '
                           f'each step rather than speed.')
            activity_type = 'coding'
        elif kind == 'interview':
            title = f'{subject}: technical interview practice'
            description = (f'Run a short technical interview focused on {topic}. Answer out loud, then '
                           f'review the feedback and note weak concepts.')
            activity_type = 'interview'
        else:
            title = f'Review and consolidate {topic}'
            description = ('Revisit your notes from this week, redo the questions you got wrong, and '
                           'ask the Sidekick for a short revision quiz.')
            activity_type = 'review'
        db.session.add(PlanTask(
            plan_id=plan.id, user_id=user_id, day_number=day, order_index=day,
            title=title, description=description, activity_type=activity_type,
            subject=subject, topic=topic, difficulty=topic_difficulty,
            estimated_minutes=per_day, status='pending',
            adjusted_reason=f'Generated from your goal, {level} level and '
                            f'{weekly_minutes} minutes per week.' if day == 1 else None,
        ))

    db.session.commit()
    set_memory(user_id, 'preparation_plan', 'active_plan',
               json.dumps({'plan_id': plan.id, 'title': plan.title, 'days': days,
                           'created_at': plan.created_at.isoformat()}),
               topic=plan.goal, source=reason or 'plan_generated', confidence=0.9)
    record_activity(user_id, session_id, 'plan_created', detail={'plan_id': plan.id,
                                                                'reason': reason})
    db.session.commit()
    return plan_payload(user_id, plan.id)


def plan_payload(user_id, plan_id=None):
    plan = PrepPlan.query.filter_by(id=plan_id, user_id=user_id).first() if plan_id else active_plan(user_id)
    if not plan:
        return None
    tasks = (PlanTask.query.filter_by(plan_id=plan.id)
             .order_by(PlanTask.day_number, PlanTask.order_index).all())
    completed = sum(1 for t in tasks if t.status == 'completed')
    return {
        'id': plan.id,
        'title': plan.title,
        'goal': plan.goal,
        'target_role': plan.target_role,
        'experience_level': plan.experience_level,
        'weekly_minutes': plan.weekly_minutes,
        'learning_style': plan.learning_style,
        'status': plan.status,
        'adjusted_count': plan.adjusted_count or 0,
        'created_at': plan.created_at.isoformat() if plan.created_at else None,
        'progress': {
            'completed': completed,
            'total': len(tasks),
            'percent': round(completed / len(tasks) * 100, 1) if tasks else 0,
        },
        'tasks': [{
            'id': t.id,
            'day_number': t.day_number,
            'title': t.title,
            'description': t.description,
            'activity_type': t.activity_type,
            'subject': t.subject,
            'topic': t.topic,
            'difficulty': t.difficulty,
            'estimated_minutes': t.estimated_minutes,
            'status': t.status,
            'adjusted_reason': t.adjusted_reason,
            'completed_at': t.completed_at.isoformat() if t.completed_at else None,
        } for t in tasks],
    }


def update_plan_task(user_id, task_id, status=None, payload=None):
    task = PlanTask.query.filter_by(id=task_id, user_id=user_id).first()
    if not task:
        raise LookupError('Task not found')
    if status:
        if status not in ('pending', 'completed', 'skipped'):
            raise ValueError('Invalid task status')
        task.status = status
        task.completed_at = _now() if status == 'completed' else None
    for field in ('title', 'description', 'day_number', 'estimated_minutes', 'difficulty', 'topic'):
        if payload and field in payload and payload[field] not in (None, ''):
            setattr(task, field, payload[field])
    plan = PrepPlan.query.get(task.plan_id)
    if plan:
        plan.updated_at = _now()
    db.session.commit()
    if status == 'completed':
        record_activity(user_id, None, 'task_completed', subject=task.subject, topic=task.topic,
                        detail={'task_id': task.id, 'title': task.title})
        db.session.commit()
    return plan_payload(user_id, task.plan_id)


def adjust_plan_for_weakness(user_id, subject, topic, accuracy, session_id=None):
    """Insert targeted practice when measured performance is weak."""
    cfg = config()
    plan = active_plan(user_id)
    if not plan:
        return []
    adjusted = []
    pending = (PlanTask.query.filter_by(plan_id=plan.id, status='pending')
               .order_by(PlanTask.day_number, PlanTask.order_index).all())
    for task in pending:
        if task.topic == topic and task.activity_type in ('quiz', 'reading', 'review'):
            if accuracy < 0.4:
                task.difficulty = 'beginner'
            task.adjusted_reason = (
                f'Adjusted after your {subject} {topic} accuracy measured '
                f'{round(accuracy * 100)}%.')
            adjusted.append(task)
            if len(adjusted) >= 2:
                break
    last_day = max([t.day_number for t in PlanTask.query.filter_by(plan_id=plan.id).all()] or [1])
    difficulty = difficulty_for_accuracy(accuracy, max(cfg['min_topic_evidence'], 2))
    extra = PlanTask(
        plan_id=plan.id, user_id=user_id, day_number=last_day + 1, order_index=last_day + 1,
        title=f'Extra practice: {subject} {topic}',
        description=(f'Targeted {difficulty} practice on {topic} because your recent accuracy was '
                     f'{round(accuracy * 100)}%. Start with the explanation, then answer slowly.'),
        activity_type='quiz', subject=subject, topic=topic, difficulty=difficulty,
        estimated_minutes=25, status='pending',
        adjusted_reason=f'Added because your latest {topic} accuracy was {round(accuracy * 100)}%.',
    )
    db.session.add(extra)
    plan.adjusted_count = (plan.adjusted_count or 0) + 1
    plan.updated_at = _now()
    db.session.commit()
    record_activity(user_id, session_id, 'plan_adjusted', subject=subject, topic=topic,
                    accuracy=accuracy,
                    detail={'plan_id': plan.id, 'extra_task_id': extra.id,
                            'reason': extra.adjusted_reason})
    db.session.commit()
    return [t.id for t in adjusted] + [extra.id]


# ---------------------------------------------------------------------------
# Feedback
# ---------------------------------------------------------------------------

def record_feedback(user_id, message, session_id=None, topic=None, subject=None,
                    difficulty=None):
    """Store explicit feedback, update preferences and adjust the plan."""
    text = (message or '').strip()
    if not text:
        raise ValueError('Feedback message is required')
    cfg = config()
    subject = subject or knowledge.find_subject(text)
    topic = topic or _detect_topic(text)
    pref = difficulty or parse_difficulty_preference(text)
    before = get_profile(user_id)
    key = 'fb:' + hashlib.sha1(text.lower().encode('utf-8')).hexdigest()[:12]
    set_memory(user_id, 'feedback', key, text, topic=subject or topic,
               source='feedback', confidence=0.9)
    if pref:
        set_memory(user_id, 'learning_preference', 'difficulty_preference', pref,
                   source='feedback', confidence=0.95)
    if subject and topic:
        set_memory(user_id, 'weak_area', f'feedback:{subject}:{topic}', topic,
                   topic=subject, source='feedback', confidence=0.7)
    db.session.commit()

    adjusted = []
    if pref or (subject and topic):
        target_subject = subject or (before['focus_subjects'][0] if before['focus_subjects'] else None)
        target_topic = topic
        if not target_topic:
            weak = weak_topics(user_id, target_subject) if target_subject else weak_topics(user_id)
            target_topic = weak[0]['topic'] if weak else None
        if target_subject and target_topic:
            accuracy = 0.5 if not pref or pref == 'intermediate' else (0.35 if pref == 'beginner' else 0.85)
            adjusted = adjust_plan_for_weakness(user_id, target_subject, target_topic, accuracy,
                                                session_id=session_id)
    record_activity(user_id, session_id, 'feedback', subject=subject, topic=topic,
                    detail={'message': text, 'difficulty_preference': pref,
                            'adjusted_tasks': adjusted})
    db.session.commit()
    after = get_profile(user_id)
    return {
        'saved': True,
        'feedback_key': key,
        'difficulty_preference': after.get('difficulty_preference'),
        'previous_difficulty_preference': before.get('difficulty_preference'),
        'adjusted_task_ids': adjusted,
        'profile': after,
    }


# ---------------------------------------------------------------------------
# Topic detection for interviews
# ---------------------------------------------------------------------------

TOPIC_KEYWORDS = {
    'Python': {
        'Functions': ['function', 'argument', 'lambda', 'return'],
        'Loops': ['loop', 'for ', 'while', 'range'],
        'OOP': ['class', 'inherit', 'object-oriented', 'oop', 'polymorphism'],
        'Variables & Data Types': ['variable', 'data type', 'list', 'tuple', 'dictionary'],
        'Error Handling': ['exception', 'error', 'try', 'except'],
    },
    'Java': {
        'OOP & Inheritance': ['inherit', 'polymorphism', 'abstract', 'override', 'encapsulation'],
        'Collections': ['collection', 'hashmap', 'arraylist', 'set'],
        'Exception Handling': ['exception', 'checked', 'unchecked'],
        'Multithreading': ['thread', 'concurrency', 'synchroniz'],
        'Basics & Syntax': ['jvm', 'syntax', 'static'],
    },
    'SQL': {
        'Joins': ['join'],
        'Aggregation': ['group by', 'aggregate', 'count', 'having'],
        'Subqueries': ['subquery', 'nested query'],
        'Indexes & Performance': ['index', 'performance', 'explain plan'],
        'SELECT & Filtering': ['select', 'where', 'filter'],
    },
    'DBMS': {
        'Normalization': ['normal form', 'normaliz', 'normalis'],
        'Transactions & ACID': ['transaction', 'acid', 'isolation'],
        'Keys & Constraints': ['primary key', 'foreign key', 'constraint'],
        'Indexing': ['clustered', 'index'],
        'ER Modeling': ['er diagram', 'entity relationship'],
    },
    'Data Structures': {
        'Arrays & Strings': ['array', 'string'],
        'Linked Lists': ['linked list'],
        'Stacks & Queues': ['stack', 'queue'],
        'Trees': ['tree', 'bst', 'binary search tree'],
        'Sorting & Searching': ['sort', 'binary search', 'complexity'],
        'Hashing': ['hash'],
    },
    'Aptitude': {},
    'AI and Machine Learning': {
        'ML Fundamentals': ['overfitting', 'underfitting', 'supervised', 'unsupervised'],
        'Model Evaluation': ['precision', 'recall', 'f1', 'accuracy', 'confusion matrix'],
        'Neural Networks': ['neural network', 'activation', 'dropout', 'backpropagation'],
        'Supervised Learning': ['regression', 'classification', 'svm', 'gradient descent'],
        'NLP Basics': ['tokeniz', 'nlp', 'embedding'],
        'Data Preprocessing': ['scaling', 'normalisation of features', 'feature engineering'],
    },
}


def _detect_topic(text):
    t = _normalise(text)
    if not t:
        return None
    for subject, topics in TOPIC_KEYWORDS.items():
        for topic, keywords in topics.items():
            for keyword in keywords:
                if keyword in t:
                    return topic
    return None


def detect_subject_topic(text):
    subject = knowledge.find_subject(text)
    topic = _detect_topic(text)
    if not subject and topic:
        for name, topics in TOPIC_KEYWORDS.items():
            if topic in topics:
                subject = name
                break
    return subject, topic


def interview_focus_topics(user_id, subject=None, limit=3):
    """Weak topics used to steer future interview questions."""
    weak = weak_topics(user_id, subject) if subject else weak_topics(user_id)
    focus = [f'{w["subject"]}: {w["topic"]} ({w["accuracy_pct"]}% accuracy)' for w in weak[:limit]]
    if not focus:
        profile = get_profile(user_id)
        if profile.get('focus_subjects'):
            focus = [f'{profile["focus_subjects"][0]} fundamentals']
    return focus


def record_interview_performance(user_id, interview_session_id, interview_type,
                                 qa_pairs, analysis=None, session_id=None):
    """Bridge an existing interview into the adaptive profile."""
    analysis = analysis or {}
    scored = []
    weak = []
    strong = []
    for pair in qa_pairs:
        question = pair.get('question') or ''
        score = pair.get('score')
        try:
            score = float(score)
        except (TypeError, ValueError):
            score = 0.0
        subject, topic = detect_subject_topic(question)
        if not topic:
            topic = f'{interview_type} fundamentals'
        entry = {'question': question, 'score': score, 'topic': topic, 'subject': subject}
        scored.append(entry)
        accuracy = max(0.0, min(1.0, score / 10.0))
        if subject and subject in knowledge.SUBJECTS:
            row = TopicPerformance.query.filter_by(user_id=user_id, subject=subject, topic=topic).first()
            if not row:
                row = TopicPerformance(user_id=user_id, subject=subject, topic=topic,
                                       questions_answered=0, correct_answers=0, attempts=0)
                db.session.add(row)
            row.questions_answered = (row.questions_answered or 0) + 1
            row.correct_answers = (row.correct_answers or 0) + (1 if accuracy >= 0.6 else 0)
            row.attempts = (row.attempts or 0) + 1
            row.accuracy = round(row.correct_answers / row.questions_answered, 4)
            row.last_difficulty = 'interview'
            row.last_attempt_at = _now()
            row.updated_at = _now()
        if accuracy < 0.6:
            weak.append(topic)
            set_memory(user_id, 'weak_area', f'interview:{subject}:{topic}', topic,
                       topic=subject or interview_type, source=f'interview:{interview_session_id}',
                       confidence=0.7)
        elif accuracy >= 0.8:
            strong.append(topic)
            set_memory(user_id, 'strong_area', f'interview:{subject}:{topic}', topic,
                       topic=subject or interview_type, source=f'interview:{interview_session_id}',
                       confidence=0.7)

    for area in analysis.get('weak_areas') or []:
        if isinstance(area, str) and area.strip():
            set_memory(user_id, 'weak_area', 'interview:' + hashlib.sha1(area.lower().encode()).hexdigest()[:10],
                       area.strip(), topic=interview_type,
                       source=f'interview:{interview_session_id}', confidence=0.6)
            weak.append(area.strip())
    for area in analysis.get('strong_areas') or []:
        if isinstance(area, str) and area.strip():
            set_memory(user_id, 'strong_area', 'interview:' + hashlib.sha1(area.lower().encode()).hexdigest()[:10],
                       area.strip(), topic=interview_type,
                       source=f'interview:{interview_session_id}', confidence=0.6)
            strong.append(area.strip())

    average = round(sum(s['score'] for s in scored) / len(scored), 2) if scored else 0
    set_memory(user_id, 'interview_performance', f'interview:{interview_session_id}',
               json.dumps({'type': interview_type, 'average_score': average,
                           'questions': scored, 'weak_topics': sorted(set(weak)),
                           'strong_topics': sorted(set(strong)),
                           'date': _now().isoformat()}),
               topic=interview_type, source=f'interview:{interview_session_id}', confidence=0.9)
    db.session.commit()
    _sync_topic_memory(user_id, None) if False else None
    record_activity(user_id, session_id, 'interview_completed', subject=None,
                    topic=(weak[0] if weak else None), score=average, accuracy=average / 10,
                    detail={'interview_session_id': interview_session_id,
                            'type': interview_type, 'weak_topics': sorted(set(weak)),
                            'average_score': average})
    db.session.commit()
    recommendation = build_recommendation(user_id, session_id=session_id)
    return {
        'average_score': average,
        'weak_topics': sorted(set(weak)),
        'strong_topics': sorted(set(strong)),
        'topics': scored,
        'recommendation': recommendation,
    }


# ---------------------------------------------------------------------------
# Sessions and the demo comparison view
# ---------------------------------------------------------------------------

def record_activity(user_id, session_id, activity_type, subject=None, topic=None,
                    score=None, accuracy=None, detail=None):
    row = SidekickActivity(user_id=user_id, session_id=session_id, activity_type=activity_type,
                           subject=subject, topic=topic, score=score, accuracy=accuracy,
                           detail=json.dumps(detail) if detail is not None else None)
    db.session.add(row)
    db.session.flush()
    return row


def record_message(user_id, session_id, role, content, intent=None, actions=None):
    row = SidekickMessage(user_id=user_id, session_id=session_id, role=role, content=content,
                          intent=intent, actions=json.dumps(actions) if actions else None)
    db.session.add(row)
    db.session.commit()
    return row


def _profile_snapshot(user_id):
    profile = get_profile(user_id)
    plan = active_plan(user_id)
    return {
        'profile': profile,
        'weak_topics': [{'subject': w['subject'], 'topic': w['topic'],
                         'accuracy_pct': w['accuracy_pct']} for w in weak_topics(user_id)],
        'strong_topics': [{'subject': s['subject'], 'topic': s['topic'],
                           'accuracy_pct': s['accuracy_pct']} for s in strong_topics(user_id)],
        'active_plan_id': plan.id if plan else None,
        'memory_count': SidekickMemory.query.filter_by(user_id=user_id).count(),
    }


def _finalize_session(user_id, session):
    activities = SidekickActivity.query.filter_by(user_id=user_id, session_id=session.id).all()
    quizzes = [json.loads(a.detail) for a in activities
               if a.activity_type == 'quiz_submitted' and a.detail]
    summary = {
        'activity_count': len(activities),
        'activities': [{'activity_type': a.activity_type, 'subject': a.subject,
                        'topic': a.topic, 'accuracy': a.accuracy,
                        'created_at': a.created_at.isoformat() if a.created_at else None}
                       for a in activities],
        'quiz_scores': quizzes,
        'weak_areas': [{'subject': w['subject'], 'topic': w['topic'],
                        'accuracy_pct': w['accuracy_pct']} for w in weak_topics(user_id)],
        'profile': get_profile(user_id),
        'recommendation': current_recommendation(user_id),
    }
    session.summary = json.dumps(summary)
    session.ended_at = _now()


def start_session(user_id):
    previous = (SidekickSession.query.filter_by(user_id=user_id)
                .order_by(SidekickSession.session_number.desc()).first())
    if previous and not previous.ended_at:
        _finalize_session(user_id, previous)
        db.session.commit()
    number = (previous.session_number + 1) if previous else 1
    session = SidekickSession(user_id=user_id, session_number=number,
                              memory_snapshot=json.dumps(_profile_snapshot(user_id)))
    db.session.add(session)
    db.session.commit()
    record_activity(user_id, session.id, 'session_start',
                    detail={'session_number': number})
    db.session.commit()
    return session_payload(user_id, session)


def session_payload(user_id, session):
    if isinstance(session, dict):
        session = SidekickSession.query.filter_by(user_id=user_id, id=session.get('id')).first()
    if session is None:
        return None
    snapshot = _loads(session.memory_snapshot, {})
    return {
        'id': session.id,
        'session_number': session.session_number,
        'started_at': session.started_at.isoformat() if session.started_at else None,
        'ended_at': session.ended_at.isoformat() if session.ended_at else None,
        'is_open': session.ended_at is None,
        'snapshot': snapshot,
        'summary': _loads(session.summary, None),
    }


def latest_session(user_id):
    return (SidekickSession.query.filter_by(user_id=user_id)
            .order_by(SidekickSession.session_number.desc()).first())


def chat_history(user_id, session_id=None, limit=100):
    query = SidekickMessage.query.filter_by(user_id=user_id)
    if session_id:
        query = query.filter_by(session_id=session_id)
    rows = query.order_by(SidekickMessage.id.asc()).all()[-limit:]
    return [{
        'id': r.id,
        'role': r.role,
        'content': r.content,
        'intent': r.intent,
        'actions': _loads(r.actions, []),
        'created_at': r.created_at.isoformat() if r.created_at else None,
    } for r in rows]


def session_comparison(user_id):
    sessions = (SidekickSession.query.filter_by(user_id=user_id)
                .order_by(SidekickSession.session_number.asc()).all())
    now = _now()
    entries = []
    for session in sessions:
        start = session.started_at or now
        end = session.ended_at or now
        activities = (SidekickActivity.query
                      .filter(SidekickActivity.user_id == user_id,
                              SidekickActivity.session_id == session.id)
                      .order_by(SidekickActivity.created_at).all())
        snapshot = _loads(session.memory_snapshot, {})
        summary = _loads(session.summary, None)
        quiz_scores = []
        for activity in activities:
            detail = _loads(activity.detail, {}) or {}
            if activity.activity_type == 'quiz_submitted':
                quiz_scores.append({
                    'quiz_id': detail.get('quiz_id'),
                    'subject': activity.subject,
                    'score': activity.score,
                    'max_score': detail.get('max_score'),
                    'accuracy_pct': round((activity.accuracy or 0) * 100, 1),
                })
        recommendations = Recommendation.query.filter(
            Recommendation.user_id == user_id,
            Recommendation.created_at >= start,
            Recommendation.created_at <= end).all()
        memory_changes = SidekickMemory.query.filter(
            SidekickMemory.user_id == user_id,
            SidekickMemory.updated_at >= start,
            SidekickMemory.updated_at <= end).count()
        entries.append({
            'id': session.id,
            'session_number': session.session_number,
            'started_at': session.started_at.isoformat() if session.started_at else None,
            'ended_at': session.ended_at.isoformat() if session.ended_at else None,
            'is_open': session.ended_at is None,
            'activities': [{'activity_type': a.activity_type, 'subject': a.subject,
                            'topic': a.topic,
                            'accuracy_pct': round((a.accuracy or 0) * 100, 1) if a.accuracy is not None else None,
                            'created_at': a.created_at.isoformat() if a.created_at else None}
                           for a in activities],
            'activity_count': len([a for a in activities if a.activity_type != 'session_start']),
            'quiz_scores': quiz_scores,
            'weak_areas_start': snapshot.get('weak_topics', []),
            'weak_areas_end': (summary or {}).get('weak_areas', []),
            'goal_at_start': (snapshot.get('profile') or {}).get('career_goal'),
            'difficulty_preference': (snapshot.get('profile') or {}).get('difficulty_preference'),
            'recommendations': [{'subject': r.subject, 'topic': r.topic,
                                 'difficulty': r.difficulty, 'reason': r.reason,
                                 'status': r.status} for r in recommendations],
            'memory_changes': memory_changes,
        })

    first = entries[0] if entries else None
    latest = entries[-1] if entries else None
    improvement = None
    if first and latest and first['quiz_scores'] and latest['quiz_scores']:
        first_avg = sum(q['accuracy_pct'] for q in first['quiz_scores']) / len(first['quiz_scores'])
        latest_avg = sum(q['accuracy_pct'] for q in latest['quiz_scores']) / len(latest['quiz_scores'])
        improvement = {
            'first_session_accuracy_pct': round(first_avg, 1),
            'latest_session_accuracy_pct': round(latest_avg, 1),
            'delta_pct': round(latest_avg - first_avg, 1),
        }

    return {
        'sessions': entries,
        'improvement': improvement,
        'memory_count': SidekickMemory.query.filter_by(user_id=user_id).count(),
        'total_quiz_attempts': Quiz.query.filter_by(user_id=user_id, status='submitted').count(),
    }


# ---------------------------------------------------------------------------
# Sidekick controller (chat)
# ---------------------------------------------------------------------------

def _greeting(user_id, session):
    profile = get_profile(user_id)
    weak = weak_topics(user_id)
    number = session.session_number
    if not profile['career_goal']:
        return (
            f"Hi! I'm your Sidekick. I'll ask a few questions before building your plan, "
            f"so nothing is assumed. {FIELD_QUESTIONS['career_goal']}",
            FIELD_QUICK_REPLIES['career_goal'],
        )
    if profile['missing_fields']:
        field = profile['missing_fields'][0]
        return (
            f"Welcome back! I remember you are preparing for {profile['career_goal']}. "
            f"{FIELD_QUESTIONS[field]}",
            FIELD_QUICK_REPLIES[field],
        )
    if weak:
        first = weak[0]
        return (
            f"Welcome back! Last time your {first['subject']} {first['topic']} accuracy was "
            f"{first['accuracy_pct']}% ({first['correct_answers']}/{first['questions_answered']} correct). "
            f"Would you like to continue practising {first['topic']}, or work on another topic? "
            f"(This is session {number}, so I'm using everything you have told me so far.)",
            [f'Practise {first["topic"]}', 'Show my plan', 'Give me a quiz', 'What do you remember?'],
        )
    return (
        f"Welcome back! Your plan for {profile['career_goal']} is ready and you have no weak "
        f"topics recorded yet. Shall we start with a baseline quiz, or review your plan?",
        ['Give me a quiz', 'Show my plan', 'Update my preferences'],
    )


def _next_question_reply(user_id, prefix=''):
    profile = get_profile(user_id)
    missing = profile['missing_fields']
    if not missing:
        plan = active_plan(user_id)
        recommendation = current_recommendation(user_id)
        parts = [f"{prefix}Thanks — I've saved that.".strip()]
        if plan:
            parts.append(f"Your plan \u201c{plan.title}\u201d has {plan_payload(user_id, plan.id)['progress']['total']} tasks.")
        if recommendation:
            parts.append(f"Next step: {recommendation['reason']}")
        return {
            'reply': ' '.join(parts),
            'quick_replies': ['Show my plan', 'Start recommended quiz', 'Update my preferences'],
            'field': None,
        }
    field = missing[0]
    label = FIELD_LABELS[field]
    return {
        'reply': f"{prefix}Got it. I still need your {label}. {FIELD_QUESTIONS[field]}".strip(),
        'quick_replies': FIELD_QUICK_REPLIES[field],
        'field': field,
    }


def _plan_summary_text(plan):
    if not plan:
        return 'You do not have a plan yet.'
    lines = [f"\u201c{plan['title']}\u201d ({plan['progress']['completed']}/{plan['progress']['total']} tasks done):"]
    for task in plan['tasks'][:7]:
        lines.append(f"Day {task['day_number']}: {task['title']} ({task['activity_type']}, "
                     f"{task['estimated_minutes']} min)")
    if plan['adjusted_count']:
        lines.append(f"I have adjusted this plan {plan['adjusted_count']} time(s) based on your results.")
    return '\n'.join(lines)


def _memory_summary_text(user_id):
    profile = get_profile(user_id)
    weak = weak_topics(user_id)
    strong = strong_topics(user_id)
    lines = [
        f"Goal: {profile['career_goal'] or 'not set'}",
        f"Role: {profile['target_role'] or 'not set'}",
        f"Level: {profile['experience_level'] or 'not set'}",
        f"Focus: {', '.join(profile['focus_subjects']) or 'not set'}",
        f"Weekly practice: {profile['weekly_minutes'] or 'not set'} minutes",
        f"Learning style: {profile['learning_style'] or 'not set'}",
        f"Difficulty preference: {profile['difficulty_preference'] or 'not set'}",
    ]
    if weak:
        lines.append('Weak areas: ' + ', '.join(f"{w['subject']} {w['topic']} ({w['accuracy_pct']}%)"
                                                for w in weak[:4]))
    if strong:
        lines.append('Strong areas: ' + ', '.join(f"{s['subject']} {s['topic']} ({s['accuracy_pct']}%)"
                                                  for s in strong[:4]))
    lines.append(f"Stored memories: {SidekickMemory.query.filter_by(user_id=user_id).count()}")
    return '\n'.join(lines)


def _progress_text(user_id):
    performance = subject_performance(user_id)
    if not performance:
        return ("I don't have any quiz data for you yet. Start a baseline quiz and I'll track "
                "topic-level accuracy from your answers.")
    lines = ['Here is what your answers show:']
    for row in performance[:8]:
        lines.append(f"- {row['subject']} {row['topic']}: {row['accuracy_pct']}% "
                     f"({row['correct_answers']}/{row['questions_answered']}) — {row['status']}")
    weak = weak_topics(user_id)
    if weak:
        lines.append(f"Priority: {weak[0]['subject']} {weak[0]['topic']}.")
    return '\n'.join(lines)


def _extract_correction(text):
    """Detect explicit corrections like 'actually my goal is Java'."""
    t = _normalise(text)
    if not any(w in t for w in ['actually', 'correction', 'i meant', 'change my', 'update my',
                                'instead', 'not ', 'rather']):
        return None, None
    if any(w in t for w in ['goal', 'prepare for', 'targeting']):
        return 'career_goal', text
    if 'role' in t:
        return 'target_role', text
    if any(w in t for w in ['level', 'fresher', 'experience']):
        return 'experience_level', text
    if any(w in t for w in ['time', 'hours', 'minutes', 'week', 'daily']):
        return 'weekly_minutes', text
    if any(w in t for w in ['learn', 'style', 'video', 'reading', 'practice']):
        return 'learning_style', text
    subjects = parse_subjects(text)
    if subjects:
        return 'focus_subjects', subjects
    return None, None


def handle_chat(user_id, message, session_id=None, lang='en'):
    """Sidekick controller: understand -> recall -> clarify -> act -> remember."""
    text = (message or '').strip()
    if not text:
        raise ValueError('Message is required')

    session = None
    if session_id:
        session = SidekickSession.query.filter_by(id=session_id, user_id=user_id).first()
    if not session:
        session = latest_session(user_id)
    if not session or session.ended_at:
        started = start_session(user_id)
        session = SidekickSession.query.filter_by(id=started['id'], user_id=user_id).first()

    record_message(user_id, session.id, 'user', text)
    profile_before = get_profile(user_id)
    memory_updates = []
    actions = []
    recommendation = None
    plan = None
    intent = 'chat'
    t = _normalise(text)

    # 1) Explicit commands first.
    if any(w in t for w in ['show my plan', 'my plan', 'view plan', 'what is my plan']) or t == 'plan':
        intent = 'show_plan'
        plan = plan_payload(user_id)
        if not plan and not profile_before['missing_fields']:
            plan = generate_plan(user_id, reason='chat_request', session_id=session.id)
        reply = _plan_summary_text(plan) if plan else (
            'I need a few details before building your plan. ' + FIELD_QUESTIONS[profile_before['missing_fields'][0]])
        quick = ['Start recommended quiz', 'Update my preferences', 'My progress']
        actions = [{'type': 'navigate', 'label': 'Open plan', 'path': '/plan'}]
    elif any(w in t for w in ['what do you remember', 'my memory', 'what do you know', 'preferences']):
        intent = 'memory'
        reply = _memory_summary_text(user_id)
        quick = ['Show my plan', 'My progress', 'Update my preferences']
        actions = [{'type': 'navigate', 'label': 'Review memory', 'path': '/profile'}]
    elif any(w in t for w in ['progress', 'how am i doing', 'my performance', 'improve']):
        intent = 'progress'
        reply = _progress_text(user_id)
        recommendation = current_recommendation(user_id)
        quick = ['Start recommended quiz', 'Show my plan']
        actions = [{'type': 'navigate', 'label': 'Performance history', 'path': '/sessions'}]
    elif any(w in t for w in ['quiz', 'test me', 'practice questions']):
        intent = 'quiz'
        subject = knowledge.find_subject(t)
        if subject:
            quiz = generate_quiz(user_id, subject, question_count=10, session_id=session.id)
            reply = (f"I've built a {quiz['difficulty']} {subject} quiz with {quiz['question_count']} "
                     f"questions, focused on what you need next. Ready?")
            actions = [{'type': 'start_quiz', 'label': f"Start {subject} quiz", 'quiz_id': quiz['id'],
                        'path': f"/quiz/{quiz['id']}"}]
            quick = ['Show my plan', 'My progress']
            recommendation = current_recommendation(user_id)
        else:
            recommendation = current_recommendation(user_id)
            reply = ('Here is what I recommend next. ' + recommendation['reason'] +
                     ' You can accept it or change the subject.')
            actions = [{'type': 'recommendation', 'label': 'Review recommendation',
                        'recommendation_id': recommendation['id'], 'path': '/quizzes'}]
            quick = ['Start recommended quiz', 'Python quiz', 'SQL quiz']
    # 2) Feedback / corrections.
    else:
        correction_field, correction_value = _extract_correction(text)
        feedback_words = ['difficult', 'hard', 'struggl', 'too easy', 'easier', 'beginner questions',
                          'more practice', 'i find', 'i feel', 'prefer']
        is_feedback = any(w in t for w in feedback_words)
        pending = profile_before['missing_fields'][0] if profile_before['missing_fields'] else None

        if is_feedback and (correction_field is None or correction_field == 'career_goal'):
            intent = 'feedback'
            subject = knowledge.find_subject(t)
            topic = _detect_topic(t)
            result = record_feedback(user_id, text, session_id=session.id,
                                     subject=subject, topic=topic)
            pref = result['difficulty_preference']
            bits = ["I've saved that feedback and updated your learning profile."]
            if topic:
                bits.append(f'I noted that {topic} needs more practice.')
            if pref:
                bits.append(f'Future quizzes will use {pref}-level questions first.')
            if result['adjusted_task_ids']:
                bits.append(f'I also adjusted {len(result["adjusted_task_ids"])} plan task(s) '
                            f'to include more targeted practice.')
            recommendation = current_recommendation(user_id)
            bits.append('Next step: ' + recommendation['reason'])
            reply = ' '.join(bits)
            quick = ['Start recommended quiz', 'Show my plan', 'My progress']
            actions = [{'type': 'recommendation', 'label': 'Review recommendation',
                        'recommendation_id': recommendation['id'], 'path': '/quizzes'}]
            memory_updates.append({'type': 'feedback', 'content': text,
                                   'difficulty_preference': pref})
        elif correction_field:
            intent = 'correction'
            before = profile_before.get(correction_field)
            saved = save_profile_field(user_id, correction_field, correction_value, source='chat_correction')
            after = get_profile(user_id).get(correction_field)
            memory_updates.append({'type': correction_field, 'before': before, 'after': after})
            set_memory(user_id, 'feedback', 'fb:' + hashlib.sha1(text.lower().encode()).hexdigest()[:12],
                       f'Correction: {text}', source='chat_correction', confidence=0.9)
            db.session.commit()
            if correction_field in ('career_goal', 'focus_subjects') and get_profile(user_id)['complete']:
                plan = generate_plan(user_id, reason='preference_correction', session_id=session.id)
            next_q = _next_question_reply(
                user_id,
                prefix=f"Thanks for the correction — I updated your {FIELD_LABELS[correction_field]} to "
                       f"{after if not isinstance(after, list) else ', '.join(after)}.")
            reply = next_q['reply']
            quick = next_q['quick_replies']
            recommendation = current_recommendation(user_id)
        elif pending:
            intent = 'profile_answer'
            # Ask-before-assume: an answer is attributed to the field it actually
            # matches, not blindly to the question that happened to be pending.
            detected = _detect_answer_slot(text, pending)
            field = detected or pending
            before = profile_before.get(field)
            parsed_ok = True
            if field == 'career_goal':
                saved = save_profile_field(user_id, 'career_goal', text, source='chat')
                parsed_ok = bool(saved)
            elif field == 'target_role':
                saved = save_profile_field(user_id, 'target_role', text, source='chat')
                parsed_ok = bool(saved)
            elif field == 'experience_level':
                saved = save_profile_field(user_id, 'experience_level', text, source='chat')
                parsed_ok = bool(saved)
            elif field == 'focus_subjects':
                saved = save_profile_field(user_id, 'focus_subjects', text, source='chat')
                parsed_ok = bool(saved)
            elif field == 'weekly_minutes':
                saved = save_profile_field(user_id, 'weekly_minutes', text, source='chat')
                parsed_ok = bool(saved)
            elif field == 'learning_style':
                saved = save_profile_field(user_id, 'learning_style', text, source='chat')
                parsed_ok = bool(saved)
            else:
                saved, parsed_ok = None, False

            if not parsed_ok:
                reply = (f"I couldn't use that for {FIELD_LABELS[field]}. "
                         f"{FIELD_QUESTIONS[field]}")
                quick = FIELD_QUICK_REPLIES[field]
            else:
                db.session.commit()
                after = get_profile(user_id).get(field)
                memory_updates.append({'type': field, 'before': before, 'after': after})
                next_q = _next_question_reply(user_id)
                reply = next_q['reply']
                quick = next_q['quick_replies']
                if not get_profile(user_id)['missing_fields']:
                    plan = generate_plan(user_id, reason='profile_completed', session_id=session.id)
                    recommendation = current_recommendation(user_id)
                    reply = ('Perfect — I have everything I need. I created your plan: \n'
                             + _plan_summary_text(plan)
                             + '\n\nNext step: ' + recommendation['reason'])
                    quick = ['Start recommended quiz', 'Show my plan', 'Update my preferences']
                    actions = [{'type': 'navigate', 'label': 'Open plan', 'path': '/plan'},
                               {'type': 'recommendation', 'label': 'Review recommendation',
                                'recommendation_id': recommendation['id'], 'path': '/quizzes'}]
        elif any(w in t for w in ['prepare for', 'i want to', 'my goal']) or knowledge.find_subject(text):
            intent = 'goal'
            before = profile_before.get('career_goal')
            save_profile_field(user_id, 'career_goal', text, source='chat')
            db.session.commit()
            after = get_profile(user_id).get('career_goal')
            memory_updates.append({'type': 'career_goal', 'before': before, 'after': after})
            next_q = _next_question_reply(user_id, prefix='Understood.')
            reply = next_q['reply']
            quick = next_q['quick_replies']
        else:
            intent = 'chat'
            recommendation = current_recommendation(user_id)
            reply = ("I can help with your preparation plan, quizzes, interviews and progress. "
                     "I can also update anything I remember about you. " + recommendation['reason'])
            quick = ['Show my plan', 'Give me a quiz', 'My progress', 'What do you remember?']

    record_message(user_id, session.id, 'assistant', reply, intent=intent, actions=actions)
    profile_after = get_profile(user_id)
    if memory_updates:
        record_activity(user_id, session.id, 'memory_update',
                        detail={'updates': memory_updates})
        db.session.commit()

    return {
        'session_id': session.id,
        'session_number': session.session_number,
        'intent': intent,
        'reply': reply,
        'quick_replies': quick,
        'actions': actions,
        'memory_updates': memory_updates,
        'profile': profile_after,
        'missing_fields': profile_after['missing_fields'],
        'plan': plan,
        'recommendation': recommendation,
        'used_llm': False,
    }


# ---------------------------------------------------------------------------
# Dashboard aggregate
# ---------------------------------------------------------------------------

def dashboard(user_id):
    profile = get_profile(user_id)
    subjects = []
    for name, entry in knowledge.SUBJECTS.items():
        performance = subject_performance(user_id, name)
        answered = sum(p['questions_answered'] for p in performance)
        correct = sum(p['correct_answers'] for p in performance)
        subjects.append({
            'name': name,
            'description': entry['description'],
            'topics': entry['topics'],
            'questions_available': len(entry['questions']),
            'questions_answered': answered,
            'accuracy': round(correct / answered, 4) if answered else None,
            'accuracy_pct': round(correct / answered * 100, 1) if answered else None,
        })
    history = (Quiz.query.filter_by(user_id=user_id, status='submitted')
               .order_by(Quiz.submitted_at.desc()).limit(20).all())
    active = (Quiz.query.filter_by(user_id=user_id, status='active')
              .order_by(Quiz.created_at.desc()).limit(5).all())
    return {
        'profile': profile,
        'subjects': subjects,
        'topic_performance': subject_performance(user_id),
        'weak_areas': weak_topics(user_id),
        'strong_areas': strong_topics(user_id),
        'history': [{
            'id': q.id, 'subject': q.subject, 'difficulty': q.difficulty,
            'score': q.score, 'max_score': q.max_score,
            'accuracy_pct': round((q.accuracy or 0) * 100, 1),
            'question_count': q.question_count,
            'submitted_at': q.submitted_at.isoformat() if q.submitted_at else None,
            'time_taken_seconds': q.time_taken_seconds,
        } for q in history],
        'in_progress': [{
            'id': q.id, 'subject': q.subject, 'difficulty': q.difficulty,
            'question_count': q.question_count,
            'created_at': q.created_at.isoformat() if q.created_at else None,
        } for q in active],
        'recommendation': current_recommendation(user_id),
        'plan': plan_payload(user_id),
        'stats': {
            'quizzes_taken': len(history),
            'average_accuracy_pct': round(
                sum((q.accuracy or 0) for q in history) / len(history) * 100, 1) if history else 0,
            'weak_topic_count': len(weak_topics(user_id)),
            'memories': SidekickMemory.query.filter_by(user_id=user_id).count(),
        },
    }
