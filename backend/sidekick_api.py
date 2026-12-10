"""REST API for the Career Connect Sidekick (Vlinder Track 2).

Every route is authenticated and scoped to the JWT identity so one user can
never read or mutate another user's memory, plan, quizzes or sessions. The
routes are thin: they validate input, delegate to ``sidekick`` services and
return the service payload, which keeps the adaptive logic in one tested place.
"""

import logging
import os
import time
from collections import defaultdict, deque

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

import agents
import knowledge
import sidekick

log = logging.getLogger(__name__)

bp = Blueprint('sidekick', __name__, url_prefix='/api/sidekick')

# Small in-process limiter: protects the expensive chat/quiz endpoints from
# accidental loops in the UI. Keyed per user+route. Limits are configurable and
# a value of 0 disables the bucket (used by the test suite).
_WINDOW_SECONDS = 60


def _limits():
    return {
        'chat': int(os.environ.get('SIDEKICK_RATE_LIMIT_CHAT', '40')),
        'quiz': int(os.environ.get('SIDEKICK_RATE_LIMIT_QUIZ', '20')),
        'default': int(os.environ.get('SIDEKICK_RATE_LIMIT_DEFAULT', '120')),
    }


_hits = defaultdict(lambda: deque())


def _limited(bucket, user_id):
    limits = _limits()
    limit = limits.get(bucket, limits['default'])
    if limit <= 0:
        return False
    key = (bucket, user_id)
    now = time.time()
    queue = _hits[key]
    while queue and now - queue[0] > _WINDOW_SECONDS:
        queue.popleft()
    if len(queue) >= limit:
        return True
    queue.append(now)
    return False


def user_id():
    """JWT identity is stored as a string by the existing auth routes."""
    return int(get_jwt_identity())


def body():
    return request.get_json(silent=True) or {}


def fail(message, code=400):
    return jsonify({'error': message}), code


def guarded(fn):
    """Translate unexpected service errors into a JSON response + log."""
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            return fail(str(exc), 400)
        except LookupError as exc:
            return fail(str(exc), 404)
        except Exception:  # pragma: no cover - defensive
            log.exception('Sidekick request failed: %s', request.path)
            return fail('The Sidekick could not complete that request.', 500)
    wrapper.__name__ = fn.__name__
    return wrapper


# --------------------------------------------------------------------------- #
# Status / meta
# --------------------------------------------------------------------------- #
@bp.route('/status', methods=['GET'])
@jwt_required()
@guarded
def status():
    return jsonify({
        'ai_enabled': agents.llm_available(),
        'subjects': [{
            'name': name,
            'description': entry['description'],
            'topics': entry['topics'],
        } for name, entry in knowledge.SUBJECTS.items()],
        'config': sidekick.config(),
    })


# --------------------------------------------------------------------------- #
# Sessions and chat
# --------------------------------------------------------------------------- #
@bp.route('/session', methods=['POST'])
@jwt_required()
@guarded
def open_session():
    session = sidekick.start_session(user_id())
    return jsonify({
        'session': sidekick.session_payload(user_id(), session),
        'messages': sidekick.chat_history(user_id(), session['id'])
        if isinstance(session, dict) else [],
    })


@bp.route('/session/latest', methods=['GET'])
@jwt_required()
@guarded
def latest_session():
    return jsonify(sidekick.latest_session(user_id()))


@bp.route('/sessions', methods=['GET'])
@jwt_required()
@guarded
def sessions():
    return jsonify(sidekick.session_comparison(user_id()))


@bp.route('/chat', methods=['POST'])
@jwt_required()
@guarded
def chat():
    uid = user_id()
    if _limited('chat', uid):
        return fail('Too many messages, please wait a moment.', 429)
    message = (body().get('message') or '').strip()
    if not message:
        return fail('message is required')
    if len(message) > 2000:
        return fail('message is too long (2000 characters maximum)')
    result = sidekick.handle_chat(
        uid, message,
        session_id=body().get('session_id'),
        lang=body().get('lang', 'en'),
    )
    return jsonify(result)


@bp.route('/chat/history', methods=['GET'])
@jwt_required()
@guarded
def chat_history():
    session_id = request.args.get('session_id', type=int)
    return jsonify({'messages': sidekick.chat_history(user_id(), session_id)})


# --------------------------------------------------------------------------- #
# Dashboard, profile and memory
# --------------------------------------------------------------------------- #
@bp.route('/dashboard', methods=['GET'])
@jwt_required()
@guarded
def dashboard():
    return jsonify(sidekick.dashboard(user_id()))


@bp.route('/profile', methods=['GET'])
@jwt_required()
@guarded
def get_profile():
    uid = user_id()
    return jsonify({
        'profile': sidekick.get_profile(uid),
        'memory': sidekick.memory_payload(uid),
        'weak_areas': sidekick.weak_topics(uid),
        'strong_areas': sidekick.strong_topics(uid),
    })


@bp.route('/profile', methods=['PUT'])
@jwt_required()
@guarded
def put_profile():
    payload = body()
    if not isinstance(payload, dict) or not payload:
        return fail('A non-empty profile object is required')
    uid = user_id()
    profile = sidekick.update_profile(uid, payload, source='profile_form')
    return jsonify({
        'profile': profile,
        'memory': sidekick.memory_payload(uid),
        'weak_areas': sidekick.weak_topics(uid),
        'strong_areas': sidekick.strong_topics(uid),
    })


@bp.route('/memory', methods=['GET'])
@jwt_required()
@guarded
def memory():
    return jsonify(sidekick.memory_payload(user_id()))


@bp.route('/memory/<int:memory_id>', methods=['DELETE'])
@jwt_required()
@guarded
def forget(memory_id):
    uid = user_id()
    if not sidekick.delete_memory(uid, memory_id):
        return fail('Memory not found', 404)
    return jsonify({'deleted': memory_id, 'memory': sidekick.memory_payload(uid)})


@bp.route('/feedback', methods=['POST'])
@jwt_required()
@guarded
def feedback():
    message = (body().get('message') or '').strip()
    if not message:
        return fail('message is required')
    result = sidekick.record_feedback(
        user_id(), message,
        session_id=body().get('session_id'),
        subject=body().get('subject'),
        topic=body().get('topic'),
    )
    return jsonify(result)


# --------------------------------------------------------------------------- #
# Preparation plan
# --------------------------------------------------------------------------- #
@bp.route('/plan', methods=['GET'])
@jwt_required()
@guarded
def get_plan():
    return jsonify({'plan': sidekick.plan_payload(user_id())})


@bp.route('/plan', methods=['POST'])
@jwt_required()
@guarded
def post_plan():
    uid = user_id()
    profile = sidekick.get_profile(uid)
    missing = sidekick.missing_fields(profile)
    if missing and not body().get('force'):
        return jsonify({
            'error': 'The Sidekick needs a little more information first.',
            'missing': missing,
            'questions': [sidekick.next_question(profile)] if hasattr(sidekick, 'next_question') else [],
        }), 400
    plan = sidekick.generate_plan(uid, reason=body().get('reason'),
                                  session_id=body().get('session_id'))
    return jsonify({'plan': plan})


@bp.route('/plan/tasks/<int:task_id>', methods=['PATCH'])
@jwt_required()
@guarded
def patch_task(task_id):
    payload = body()
    status_value = payload.get('status')
    if status_value not in (None, 'pending', 'in_progress', 'completed', 'skipped'):
        return fail('status must be pending, in_progress, completed or skipped')
    result = sidekick.update_plan_task(
        user_id(), task_id,
        status=status_value,
        payload={k: v for k, v in payload.items() if k != 'status'} or None,
    )
    if not result:
        return fail('Task not found', 404)
    return jsonify(result)


# --------------------------------------------------------------------------- #
# Adaptive quizzes
# --------------------------------------------------------------------------- #
@bp.route('/subjects', methods=['GET'])
@jwt_required()
@guarded
def subjects():
    uid = user_id()
    out = []
    for name, entry in knowledge.SUBJECTS.items():
        performance = sidekick.subject_performance(uid, name)
        answered = sum(p['questions_answered'] for p in performance)
        correct = sum(p['correct_answers'] for p in performance)
        out.append({
            'name': name,
            'description': entry['description'],
            'topics': entry['topics'],
            'questions_available': len(entry['questions']),
            'questions_answered': answered,
            'accuracy_pct': round(correct / answered * 100, 1) if answered else None,
        })
    return jsonify({'subjects': out})


@bp.route('/quiz', methods=['POST'])
@jwt_required()
@guarded
def create_quiz():
    uid = user_id()
    if _limited('quiz', uid):
        return fail('Too many quiz requests, please wait a moment.', 429)
    data = body()
    subject = data.get('subject')
    if not subject:
        return fail('subject is required')
    if subject not in knowledge.SUBJECTS:
        return fail('Unknown subject: %s' % subject)
    try:
        count = int(data.get('question_count') or 10)
    except (TypeError, ValueError):
        return fail('question_count must be a number')
    if not 3 <= count <= 20:
        return fail('question_count must be between 3 and 20')
    difficulty = data.get('difficulty')
    if difficulty not in (None, '', 'beginner', 'intermediate', 'advanced', 'adaptive'):
        return fail('difficulty must be beginner, intermediate, advanced or adaptive')
    topics = data.get('topics')
    if topics is not None and not isinstance(topics, list):
        return fail('topics must be a list')
    quiz = sidekick.generate_quiz(
        uid, subject, question_count=count,
        difficulty=None if difficulty in (None, '', 'adaptive') else difficulty,
        topics=topics,
        session_id=data.get('session_id'),
    )
    return jsonify({'quiz': quiz}), 201


@bp.route('/quiz/<int:quiz_id>', methods=['GET'])
@jwt_required()
@guarded
def get_quiz(quiz_id):
    return jsonify({'quiz': sidekick.quiz_payload(user_id(), quiz_id)})


@bp.route('/quiz/<int:quiz_id>/submit', methods=['POST'])
@jwt_required()
@guarded
def submit(quiz_id):
    data = body()
    answers = data.get('answers')
    if not isinstance(answers, dict) or not answers:
        return fail('answers must be an object of question_id -> option index')
    result = sidekick.submit_quiz(
        user_id(), quiz_id, answers,
        time_taken=data.get('time_taken'),
        session_id=data.get('session_id'),
    )
    return jsonify(result)


@bp.route('/quiz/<int:quiz_id>/result', methods=['GET'])
@jwt_required()
@guarded
def quiz_result(quiz_id):
    return jsonify(sidekick.quiz_result(user_id(), quiz_id))


@bp.route('/quizzes', methods=['GET'])
@jwt_required()
@guarded
def quizzes():
    uid = user_id()
    data = sidekick.dashboard(uid)
    return jsonify({
        'history': data['history'],
        'in_progress': data['in_progress'],
        'stats': data['stats'],
    })


# --------------------------------------------------------------------------- #
# Performance and recommendations
# --------------------------------------------------------------------------- #
@bp.route('/performance', methods=['GET'])
@jwt_required()
@guarded
def performance():
    uid = user_id()
    subject = request.args.get('subject')
    if subject and subject not in knowledge.SUBJECTS:
        return fail('Unknown subject: %s' % subject)
    return jsonify({
        'topics': sidekick.subject_performance(uid, subject),
        'weak_areas': sidekick.weak_topics(uid, subject),
        'strong_areas': sidekick.strong_topics(uid, subject),
        'profile': sidekick.get_profile(uid),
    })


@bp.route('/performance/topic', methods=['GET'])
@jwt_required()
@guarded
def topic_history():
    subject = request.args.get('subject')
    topic = request.args.get('topic')
    if not subject or not topic:
        return fail('subject and topic are required')
    return jsonify({
        'attempts': sidekick.topic_attempt_history(user_id(), subject, topic),
    })


@bp.route('/recommendation', methods=['GET'])
@jwt_required()
@guarded
def get_recommendation():
    uid = user_id()
    current = sidekick.current_recommendation(uid)
    if current:
        return jsonify({'recommendation': current, 'created': False})
    return jsonify({'recommendation': sidekick.build_recommendation(uid), 'created': True})


@bp.route('/recommendation', methods=['POST'])
@jwt_required()
@guarded
def post_recommendation():
    uid = user_id()
    return jsonify({'recommendation': sidekick.build_recommendation(
        uid, subject=body().get('subject'), session_id=body().get('session_id'))})


@bp.route('/recommendation/<int:rec_id>/accept', methods=['POST'])
@jwt_required()
@guarded
def accept(rec_id):
    quiz = sidekick.accept_recommendation(user_id(), rec_id, overrides=body() or None)
    return jsonify({'quiz': quiz})


@bp.route('/recommendation/<int:rec_id>/dismiss', methods=['POST'])
@jwt_required()
@guarded
def dismiss(rec_id):
    if not sidekick.dismiss_recommendation(user_id(), rec_id):
        return fail('Recommendation not found', 404)
    return jsonify({'dismissed': rec_id})
