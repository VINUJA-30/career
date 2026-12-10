"""REST API for the four Career Connect interview rounds.

Round 1 (assessment MCQs) reuses the existing adaptive quiz engine in
``sidekick``; Round 2 (coding) uses the real execution sandbox in ``coding``;
Rounds 3 and 4 (technical, HR) use the conversational engines in ``interviews``.
The routes stay thin: validate input, delegate, return the service payload, and
always scope every read/write to the JWT identity.
"""

import logging

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

import coding
import interviews
import knowledge
import knowledge_rounds
import sidekick
from code_runner import SandboxUnavailable, language_availability
from models import db, Quiz, CodingSubmission
from sidekick_api import _limited

log = logging.getLogger(__name__)

bp = Blueprint('rounds', __name__, url_prefix='/api/rounds')

DIFFICULTIES = ['beginner', 'intermediate', 'advanced', 'mixed']

# Maps resume technologies to the assessment subjects that exist in the bank.
RESUME_SUBJECT_MAP = {
    'python': 'Python', 'java': 'Java', 'sql': 'SQL', 'mysql': 'SQL',
    'postgresql': 'SQL', 'dbms': 'DBMS', 'mongodb': 'DBMS', 'oop': 'OOP',
    'data structures': 'Data Structures', 'algorithms': 'Algorithms',
    'operating systems': 'Operating Systems', 'linux': 'Operating Systems',
    'computer networks': 'Computer Networks',
    'machine learning': 'AI and Machine Learning',
    'deep learning': 'AI and Machine Learning',
    'nlp': 'AI and Machine Learning', 'tensorflow': 'AI and Machine Learning',
    'pytorch': 'AI and Machine Learning', 'pandas': 'AI and Machine Learning',
    'numpy': 'AI and Machine Learning', 'c': 'C Programming',
    'c++': 'C Programming', 'c#': 'C Programming',
}


def user_id():
    return int(get_jwt_identity())


def body():
    return request.get_json(silent=True) or {}


def fail(message, code=400):
    return jsonify({'error': message}), code


def _int(value, default, minimum, maximum):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


def resume_subjects(uid):
    subjects = []
    for skill in interviews.resume_skills(uid):
        subject = RESUME_SUBJECT_MAP.get(skill)
        if subject and subject in knowledge.SUBJECTS and subject not in subjects:
            subjects.append(subject)
    return subjects


# --------------------------------------------------------------------------- #
# Round 1 - quiz / aptitude assessment
# --------------------------------------------------------------------------- #
@bp.route('/quiz/config', methods=['GET'])
@jwt_required()
def quiz_config():
    uid = user_id()
    subjects = [name for name in knowledge.SUBJECTS]
    return jsonify({
        'categories': {
            'aptitude': knowledge_rounds.APTITUDE_SUBJECTS,
            'technical': knowledge_rounds.TECHNICAL_SUBJECTS,
            'resume': resume_subjects(uid),
        },
        'subjects': subjects,
        'topics': {name: knowledge.all_topics(name) for name in subjects},
        'difficulties': DIFFICULTIES,
        'question_counts': [5, 10, 15, 20],
        'durations': [0, 300, 600, 900, 1200, 1800],
        'resume': {
            'available': interviews.has_resume(uid),
            'skills': interviews.resume_skills(uid),
            'subjects': resume_subjects(uid),
        },
        'weak_topics': sidekick.weak_topics(uid),
        'recommendation': sidekick.current_recommendation(uid),
    })


@bp.route('/quiz/start', methods=['POST'])
@jwt_required()
def quiz_start():
    uid = user_id()
    data = body()
    if _limited('quiz', uid):
        return fail('Too many quiz requests. Please wait a moment.', 429)

    category = str(data.get('category') or 'technical').lower()
    mode = str(data.get('mode') or ('resume' if category == 'resume' else 'general')).lower()
    if category not in ('aptitude', 'technical', 'resume', 'mixed'):
        return fail('category must be aptitude, technical, resume or mixed')
    if mode not in ('general', 'resume'):
        return fail('mode must be general or resume')
    if category == 'resume' or mode == 'resume':
        if not interviews.has_resume(uid):
            return fail('Resume-based mode needs an uploaded resume. Upload one first '
                        'or switch to General mode.', 409)
        mode = 'resume'

    count = _int(data.get('question_count'), 10, 3, 30)
    duration = _int(data.get('duration_seconds'), 0, 0, 3600)
    difficulty = str(data.get('difficulty') or '').lower()
    if difficulty and difficulty not in DIFFICULTIES:
        return fail('difficulty must be beginner, intermediate, advanced or mixed')
    difficulty = None if difficulty in ('', 'mixed') else difficulty
    subject = data.get('subject')
    topic = data.get('topic')

    reason_parts = []
    if mode == 'resume':
        candidates = resume_subjects(uid)
        if not candidates:
            return fail('Your resume does not mention a supported technology yet. '
                        'Add skills to the resume or switch to General mode.', 409)
        if subject not in candidates:
            subject = candidates[0]
        reason_parts.append('Questions follow the technologies detected on your resume '
                            '(%s).' % ', '.join(candidates[:4]))
    elif category == 'aptitude':
        subject = subject if subject in knowledge_rounds.APTITUDE_SUBJECTS else 'Aptitude'
    elif category == 'technical':
        if subject not in knowledge_rounds.TECHNICAL_SUBJECTS:
            subject = 'Python'
    else:  # mixed: pick the weakest subject that has evidence
        pool = list(knowledge_rounds.TECHNICAL_SUBJECTS) + list(knowledge_rounds.APTITUDE_SUBJECTS)
        if subject in pool:
            pool = [subject]
        rows = [r for r in sidekick.subject_performance(uid)
                if r.get('subject') in pool and (r.get('questions_answered') or 0) > 0]
        subject = min(rows, key=lambda r: r.get('accuracy') or 0)['subject'] if rows else 'Python'
        reason_parts.append('Mixed assessment: starting with %s because it currently has the '
                            'weakest stored accuracy in the selected set.' % subject)

    if subject not in knowledge.SUBJECTS:
        return fail('Unknown subject: %s' % subject)

    topics = None
    if topic:
        if topic not in knowledge.all_topics(subject):
            return fail('Unknown topic for %s: %s' % (subject, topic))
        topics = [topic]

    if reason_parts:
        reason_parts.append('Difficulty: %s.' % (difficulty or 'adaptive'))
    reason = ' '.join(reason_parts) or None

    try:
        quiz = sidekick.generate_quiz(uid, subject, question_count=count,
                                      difficulty=difficulty, topics=topics, reason=reason)
    except ValueError as exc:
        return fail(str(exc))

    row = Quiz.query.filter_by(id=quiz['id'], user_id=uid).first()
    if row is not None:
        row.category = category
        row.mode = mode
        row.duration_seconds = duration or None
        row.unanswered_count = 0
        row.marked_count = 0
        db.session.commit()

    quiz.update({
        'category': category,
        'mode': mode,
        'duration_seconds': duration or None,
        'resume_subjects': resume_subjects(uid) if mode == 'resume' else [],
        'server_time': sidekick._now().isoformat(),
    })
    return jsonify(quiz)


@bp.route('/quiz/<int:quiz_id>', methods=['GET'])
@jwt_required()
def quiz_get(quiz_id):
    uid = user_id()
    try:
        quiz = sidekick.quiz_payload(uid, quiz_id)
    except LookupError:
        return fail('Quiz not found', 404)
    row = Quiz.query.filter_by(id=quiz_id, user_id=uid).first()
    if row is not None:
        quiz['category'] = row.category
        quiz['mode'] = row.mode
        quiz['duration_seconds'] = row.duration_seconds
    return jsonify(quiz)


@bp.route('/quiz/<int:quiz_id>/submit', methods=['POST'])
@jwt_required()
def quiz_submit(quiz_id):
    uid = user_id()
    data = body()
    answers = data.get('answers') or {}
    if not isinstance(answers, dict):
        return fail('answers must be an object of question_id -> selected index')

    row = Quiz.query.filter_by(id=quiz_id, user_id=uid).first()
    if row is None:
        return fail('Quiz not found', 404)

    time_taken = data.get('time_taken_seconds')
    try:
        time_taken = int(time_taken) if time_taken is not None else None
    except (TypeError, ValueError):
        time_taken = None

    try:
        result = sidekick.submit_quiz(uid, quiz_id, answers, time_taken=time_taken)
    except LookupError:
        return fail('Quiz not found', 404)
    except ValueError as exc:
        return fail(str(exc))

    answered = sum(1 for value in answers.values() if value is not None and value != '')
    row = Quiz.query.filter_by(id=quiz_id, user_id=uid).first()
    if row is not None:
        row.unanswered_count = max(0, (row.question_count or 0) - answered)
        row.marked_count = _int(data.get('marked_count'), 0, 0, 100)
        row.auto_submitted = bool(data.get('auto_submitted'))
        db.session.commit()
        result['unanswered_count'] = row.unanswered_count
        result['marked_count'] = row.marked_count
        result['auto_submitted'] = row.auto_submitted
        result['category'] = row.category
        result['duration_seconds'] = row.duration_seconds

    result['recommendation'] = result.get('recommendation') or sidekick.current_recommendation(uid)
    return jsonify(result)


@bp.route('/quiz/history', methods=['GET'])
@jwt_required()
def quiz_history():
    uid = user_id()
    rows = (Quiz.query.filter_by(user_id=uid)
            .order_by(Quiz.created_at.desc()).limit(25).all())
    return jsonify([{
        'id': r.id,
        'subject': r.subject,
        'category': r.category,
        'mode': r.mode,
        'difficulty': r.difficulty,
        'status': r.status,
        'score': r.score,
        'max_score': r.max_score,
        'accuracy_pct': round((r.accuracy or 0) * 100, 1),
        'question_count': r.question_count,
        'time_taken_seconds': r.time_taken_seconds,
        'duration_seconds': r.duration_seconds,
        'created_at': r.created_at.isoformat() if r.created_at else None,
    } for r in rows])


# --------------------------------------------------------------------------- #
# Round 2 - coding assessment
# --------------------------------------------------------------------------- #
def _problem(key):
    for problem in coding.PROBLEMS:
        if problem['key'] == key:
            return problem
    return None


def _submission_index(uid):
    rows = CodingSubmission.query.filter_by(user_id=uid).all()
    best = {}
    for row in rows:
        entry = best.setdefault(row.problem_key, {'attempts': 0, 'status': row.status})
        entry['attempts'] += 1
        if row.status == 'accepted':
            entry['status'] = 'accepted'
    return best


@bp.route('/coding/languages', methods=['GET'])
@jwt_required()
def coding_languages():
    return jsonify(language_availability())


@bp.route('/coding/problems', methods=['GET'])
@jwt_required()
def coding_problems():
    uid = user_id()
    mode = (request.args.get('mode') or 'general').lower()
    topic = request.args.get('topic')
    difficulty = (request.args.get('difficulty') or '').lower()
    history = _submission_index(uid)

    problems = coding.problem_list()
    if mode == 'resume':
        if not interviews.has_resume(uid):
            return fail('Resume-based mode needs an uploaded resume.', 409)
        skills = interviews.resume_skills(uid)
        topics, _languages = coding.topics_from_skills(skills)
        if topics:
            problems = [p for p in problems if p['topic'] in topics]
        if not problems:
            return fail('No coding problems match the topics on your resume yet. '
                        'Switch to General mode.', 409)
    if topic:
        problems = [p for p in problems if p['topic'].lower() == topic.lower()]
    if difficulty in ('easy', 'medium', 'hard'):
        problems = [p for p in problems if p['difficulty'].lower() == difficulty]

    for problem in problems:
        entry = history.get(problem['key'])
        problem['attempts'] = entry['attempts'] if entry else 0
        problem['best_status'] = entry['status'] if entry else None
        problem['solved'] = bool(entry and entry['status'] == 'accepted')

    return jsonify({
        'mode': mode,
        'topics': coding.TOPIC_TAGS,
        'problems': problems,
        'recommended': coding.recommend_problems(uid, limit=3),
        'languages': language_availability(),
    })


@bp.route('/coding/problems/<key>', methods=['GET'])
@jwt_required()
def coding_problem_detail(key):
    uid = user_id()
    problem = _problem(key)
    if problem is None:
        return fail('Problem not found', 404)
    payload = coding.public_problem(problem, include_tests=True)
    payload['starter_code'] = {lang: coding.starters_for(lang) if hasattr(coding, 'starters_for')
                               else None for lang in ('python', 'java', 'c')}
    payload['starter_code'] = {k: v for k, v in payload['starter_code'].items() if v}
    payload['languages'] = language_availability()
    payload['submissions'] = [coding.submission_payload(r, include_code=True)
                              for r in (CodingSubmission.query
                                        .filter_by(user_id=uid, problem_key=key)
                                        .order_by(CodingSubmission.created_at.desc())
                                        .limit(10).all())]
    return jsonify(payload)


@bp.route('/coding/run', methods=['POST'])
@jwt_required()
def coding_run():
    uid = user_id()
    data = body()
    if _limited('coding', uid):
        return fail('Too many execution requests. Please wait a moment.', 429)
    problem = _problem(data.get('problem_key') or '')
    if problem is None:
        return fail('Problem not found', 404)
    language = str(data.get('language') or 'python').lower()
    code = data.get('code') or ''
    if not code.strip():
        return fail('Write some code before running it.')
    if len(code) > 20000:
        return fail('Code is too long (limit 20000 characters).')
    custom_input = data.get('custom_input')
    if custom_input is not None:
        custom_input = str(custom_input)[:4000]

    try:
        result = coding.judge(problem, language, code, mode='run', custom_input=custom_input)
    except SandboxUnavailable as exc:
        return fail(str(exc), 503)
    except ValueError as exc:
        return fail(str(exc))

    result['mode'] = 'run'
    result['language'] = language
    result['analysis'] = coding.analyze_code(code, language)
    return jsonify(result)


@bp.route('/coding/submit', methods=['POST'])
@jwt_required()
def coding_submit():
    uid = user_id()
    data = body()
    if _limited('coding', uid):
        return fail('Too many execution requests. Please wait a moment.', 429)
    problem = _problem(data.get('problem_key') or '')
    if problem is None:
        return fail('Problem not found', 404)
    language = str(data.get('language') or 'python').lower()
    code = data.get('code') or ''
    if not code.strip():
        return fail('Write some code before submitting it.')
    if len(code) > 20000:
        return fail('Code is too long (limit 20000 characters).')

    try:
        result = coding.judge(problem, language, code, mode='submit')
    except SandboxUnavailable as exc:
        return fail(str(exc), 503)
    except ValueError as exc:
        return fail(str(exc))

    row = coding.record_submission(uid, problem, language, code, result, mode='submit')
    coding.record_topic_performance(uid, problem, result)

    sidekick.record_activity(
        uid, None, 'coding_submitted', subject='Coding', topic=problem['topic'],
        score=result['passed'], accuracy=round(result['passed'] / max(result['total'], 1), 4),
        detail={'problem': problem['key'], 'status': result['status'],
                'passed': result['passed'], 'total': result['total'],
                'language': language, 'difficulty': problem['difficulty']})
    if result['status'] != 'accepted':
        sidekick.set_memory(
            uid, 'weak_area', 'coding:%s' % problem['topic'],
            'Coding practice on %s is still failing (%d/%d tests, status %s).'
            % (problem['topic'], result['passed'], result['total'], result['status']),
            topic=problem['topic'], source='coding', confidence=0.7)

    result['mode'] = 'submit'
    result['language'] = language
    result['analysis'] = coding.analyze_code(code, language)
    result['submission'] = coding.submission_payload(row, include_code=False)
    result['recommended'] = coding.recommend_problems(uid, limit=3)
    return jsonify(result)


@bp.route('/coding/submissions', methods=['GET'])
@jwt_required()
def coding_submissions():
    uid = user_id()
    rows = (CodingSubmission.query.filter_by(user_id=uid)
            .order_by(CodingSubmission.created_at.desc()).limit(40).all())
    return jsonify([coding.submission_payload(r, include_code=True) for r in rows])


@bp.route('/coding/recommendations', methods=['GET'])
@jwt_required()
def coding_recommendations():
    uid = user_id()
    mode = (request.args.get('mode') or 'general').lower()
    topics = None
    if mode == 'resume':
        if not interviews.has_resume(uid):
            return fail('Resume-based mode needs an uploaded resume.', 409)
        topics, _ = coding.topics_from_skills(interviews.resume_skills(uid))
        topics = topics or None
    return jsonify({
        'mode': mode,
        'recommended': coding.recommend_problems(uid, topics=topics, limit=5),
        'weak_topics': sidekick.weak_topics(uid, 'Coding'),
    })


# --------------------------------------------------------------------------- #
# Rounds 3 and 4 - conversational technical and HR interviews
# --------------------------------------------------------------------------- #
ROUNDS = {'technical': 'technical', 'hr': 'hr'}


def _round_or_404(round_type):
    return round_type if round_type in ROUNDS else None


@bp.route('/<round_type>/config', methods=['GET'])
@jwt_required()
def interview_config(round_type):
    if _round_or_404(round_type) is None:
        return fail('Unknown round', 404)
    uid = user_id()
    if round_type == 'technical':
        topics = sorted({q['topic'] for q in interviews.TECH_BANK})
        categories = sorted({q['category'] for q in interviews.TECH_BANK})
    else:
        topics = sorted({q['category'] for q in interviews.HR_BANK})
        categories = topics
    return jsonify({
        'round': round_type,
        'modes': ['general', 'resume'],
        'resume': {'available': interviews.has_resume(uid),
                   'skills': interviews.resume_skills(uid)},
        'domains': topics,
        'categories': categories,
        'difficulties': ['beginner', 'intermediate', 'advanced'],
        'max_questions': [4, 6, 8, 10],
        'weak_topics': sidekick.weak_topics(
            uid, 'Technical Interview' if round_type == 'technical' else 'HR Interview'),
        'history': interviews.session_list(uid, round_type),
    })


@bp.route('/<round_type>/start', methods=['POST'])
@jwt_required()
def interview_start(round_type):
    if _round_or_404(round_type) is None:
        return fail('Unknown round', 404)
    uid = user_id()
    data = body()
    mode = str(data.get('mode') or 'general').lower()
    if mode not in ('general', 'resume'):
        return fail('mode must be general or resume')
    domain = data.get('domain') or None
    difficulty = str(data.get('difficulty') or '').lower() or None
    if difficulty and difficulty not in ('beginner', 'intermediate', 'advanced'):
        return fail('difficulty must be beginner, intermediate or advanced')
    max_questions = _int(data.get('max_questions'), 8, 4, 12)

    try:
        payload = interviews.start_session(uid, round_type, mode=mode, domain=domain,
                                           difficulty=difficulty,
                                           max_questions=max_questions)
    except ValueError as exc:
        return fail(str(exc), 409 if 'resume' in str(exc).lower() else 400)
    return jsonify(payload)


@bp.route('/<round_type>/<int:session_id>', methods=['GET'])
@jwt_required()
def interview_get(round_type, session_id):
    if _round_or_404(round_type) is None:
        return fail('Unknown round', 404)
    uid = user_id()
    max_questions = _int(request.args.get('max_questions'), 8, 4, 12)
    try:
        return jsonify(interviews.payload(uid, session_id, round_type,
                                         max_questions=max_questions))
    except ValueError as exc:
        return fail(str(exc), 404)


@bp.route('/<round_type>/<int:session_id>/answer', methods=['POST'])
@jwt_required()
def interview_answer(round_type, session_id):
    if _round_or_404(round_type) is None:
        return fail('Unknown round', 404)
    uid = user_id()
    data = body()
    max_questions = _int(data.get('max_questions'), 8, 4, 12)
    try:
        payload = interviews.answer(uid, session_id, round_type,
                                    data.get('answer') or '', max_questions=max_questions)
    except ValueError as exc:
        message = str(exc)
        code = 404 if 'not found' in message.lower() or 'does not belong' in message.lower() else 400
        return fail(message, code)
    return jsonify(payload)


@bp.route('/<round_type>/<int:session_id>/finish', methods=['POST'])
@jwt_required()
def interview_finish(round_type, session_id):
    if _round_or_404(round_type) is None:
        return fail('Unknown round', 404)
    uid = user_id()
    try:
        report = interviews.finalize(uid, session_id, round_type)
    except ValueError as exc:
        return fail(str(exc), 400)
    return jsonify({'report': report,
                    'session': interviews.payload(uid, session_id, round_type)})


@bp.route('/<round_type>/history', methods=['GET'])
@jwt_required()
def interview_history(round_type):
    if _round_or_404(round_type) is None:
        return fail('Unknown round', 404)
    return jsonify(interviews.session_list(user_id(), round_type))
