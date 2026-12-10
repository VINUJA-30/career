"""Live end-to-end check of the deployed Career Connect Sidekick.

Drives the real deployed HTTP API (no local app, no mocks) and asserts the
adaptive behaviour comes from stored rows:

    register -> chat slot filling -> plan -> quiz -> submit -> result
    -> recommendation -> feedback -> profile -> sessions -> isolation

Usage: python3 scripts/live_e2e.py https://<deployed-host>
"""

import json
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else '').rstrip('/')
if not BASE:
    raise SystemExit('usage: live_e2e.py <base-url>')


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    request.add_header('Content-Type', 'application/json')
    request.add_header('Accept', 'application/json')
    request.add_header('User-Agent', 'career-connect-live-e2e/1.0')
    if token:
        request.add_header('Authorization', 'Bearer ' + token)
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return response.status, json.loads(response.read().decode() or '{}')
    except urllib.error.HTTPError as error:
        raw = error.read().decode(errors='replace')
        try:
            return error.code, json.loads(raw or '{}')
        except ValueError:
            return error.code, {'_raw': raw[:400]}


def check(label, condition, detail=''):
    print(('PASS ' if condition else 'FAIL ') + label + ((' :: ' + str(detail)) if detail else ''))
    if not condition:
        failures.append(label)


failures = []

stamp = int(time.time())
email = 'live.e2e.%d@example.com' % stamp

status, registered = call('POST', '/api/auth/register',
                          {'name': 'Live E2E', 'email': email, 'password': 'Passw0rd!23'})
check('register', status in (200, 201), status)
token = registered.get('access_token')
check('register returns token', bool(token))

status, health = call('GET', '/health')
check('health', status == 200 and health.get('status') == 'ok', health)

status, session_body = call('POST', '/api/sidekick/session', {}, token)
session = session_body.get('session') or {}
session_id = session.get('id')
check('first session number is 1', session.get('session_number') == 1, session.get('session_number'))

# --- A. Ask before assuming ------------------------------------------------
turns = []
for message in ['I want to prepare for a Python developer interview.', 'Fresher', 'Python',
                '30 minutes daily', 'hands-on practice']:
    status, turn = call('POST', '/api/sidekick/chat',
                        {'message': message, 'session_id': session_id}, token)
    turns.append(turn if status == 200 else {})
    if status != 200:
        check('chat turn: ' + message, False, (status, turn))
        break

first = turns[0] if turns else {}
check('first turn asks instead of assuming', bool(first.get('missing_fields')), first.get('reply', '')[:80])
check('first turn asks about experience level',
      'experience level' in (first.get('reply') or '').lower())
profile = (turns[-1] or {}).get('profile') or {}
check('goal stored in profile', 'Python' in (profile.get('career_goal') or ''),
      profile.get('career_goal'))
check('experience level stored in the profile',
      (profile.get('experience_level') or '') in ('beginner', 'fresher'),
      profile.get('experience_level'))
check('no slot left missing', not (turns[-1] or {}).get('missing_fields'),
      (turns[-1] or {}).get('missing_fields'))

# --- B. Guide step by step -------------------------------------------------
status, plan_body = call('POST', '/api/sidekick/plan', {}, token)
plan = plan_body.get('plan') or {}
tasks = plan.get('tasks') or []
check('plan generated', status == 200 and len(tasks) >= 5, 'status=%s tasks=%s' % (status, len(tasks)))
check('plan tasks carry status', all('status' in task for task in tasks), tasks[0] if tasks else None)

if tasks:
    status, patched = call('PATCH', '/api/sidekick/plan/tasks/%s' % tasks[0]['id'],
                           {'status': 'completed'}, token)
    completed = (patched.get('task') or patched.get('plan') or {})
    check('task completion recorded', status == 200, status)

# --- C. Adaptive quiz ------------------------------------------------------
status, quiz_body = call('POST', '/api/sidekick/quiz',
                         {'subject': 'Python', 'question_count': 8, 'difficulty': 'adaptive',
                          'session_id': session_id}, token)
quiz = quiz_body.get('quiz') or {}
quiz_id = quiz.get('id')
check('quiz generated', status == 201 and bool(quiz_id), status)
check('quiz has a stored recommendation reason', bool(quiz.get('recommendation_reason')),
      quiz.get('recommendation_reason'))

status, full_body = call('GET', '/api/sidekick/quiz/%s' % quiz_id, None, token)
questions = (full_body.get('quiz') or {}).get('questions') or []
check('quiz exposes 8 questions', len(questions) == 8, len(questions))
check('questions are topic tagged', all(q.get('topic') for q in questions),
      sorted({q.get('topic') for q in questions}))
check('correct answers are not exposed before submit',
      all('correct_index' not in q for q in questions))

answers = {str(q['id']): 0 for q in questions}
status, result = call('POST', '/api/sidekick/quiz/%s/submit' % quiz_id,
                      {'answers': answers, 'time_taken': 120, 'session_id': session_id}, token)
check('quiz submitted', status == 200, status)
analysis = result.get('topic_analysis') or []
check('topic-wise analysis produced', bool(analysis),
      [(item['topic'], item['accuracy_pct'], item['status']) for item in analysis])
submitted_questions = result.get('questions') or []
check('every question carries an explanation after submit',
      bool(submitted_questions) and all(q.get('explanation') for q in submitted_questions),
      'questions=%s' % len(submitted_questions))
check('correct answers revealed after submit',
      bool(submitted_questions) and all('correct_index' in q for q in submitted_questions))

status, duplicate = call('POST', '/api/sidekick/quiz/%s/submit' % quiz_id,
                         {'answers': answers, 'session_id': session_id}, token)
check('duplicate submission is idempotent, never re-scored',
      status == 200 and duplicate.get('duplicate') is True
      and duplicate.get('score') == result.get('score'),
      (status, duplicate.get('duplicate'), duplicate.get('score'), result.get('score')))

status, result_body = call('GET', '/api/sidekick/quiz/%s/result' % quiz_id, None, token)
check('result readable', status == 200 and result_body.get('score') is not None,
      result_body.get('score'))

# --- D. Recommendation from stored results ---------------------------------
status, recommendation_body = call('GET', '/api/sidekick/recommendation', None, token)
recommendation = recommendation_body.get('recommendation') or {}
check('recommendation generated', status == 200 and bool(recommendation.get('subject')),
      recommendation.get('subject'))
reason = recommendation.get('reason') or ''
check('recommendation explains itself from results', bool(reason), reason[:120])

# --- E. Learn from feedback ------------------------------------------------
status, feedback = call('POST', '/api/sidekick/feedback',
                        {'message': 'I find functions difficult, give me easier questions.',
                         'subject': 'Python', 'topic': 'Functions'}, token)
check('feedback accepted', status == 200, status)
check('feedback reports the memory it updated', bool(feedback.get('memory') or feedback.get('saved')),
      str(feedback)[:140])

status, profile_body = call('GET', '/api/sidekick/profile', None, token)
learned = profile_body.get('profile') or {}
check('difficulty preference lowered to beginner',
      (learned.get('difficulty_preference') or '') == 'beginner', learned.get('difficulty_preference'))
weak_areas = [item.get('topic') for item in (profile_body.get('weak_areas') or [])]
check('weak areas derived from stored topic performance', bool(weak_areas), weak_areas)
check('memory contains stored entries', bool(profile_body.get('memory')),
      str(profile_body.get('memory'))[:120])

# --- F. Session comparison -------------------------------------------------
status, sessions_body = call('GET', '/api/sidekick/sessions', None, token)
sessions = sessions_body.get('sessions') or []
check('sessions listed', status == 200 and len(sessions) >= 1, len(sessions))
first_session = sessions[0] if sessions else {}
check('session records its activities', first_session.get('activity_count', 0) > 0,
      first_session.get('activity_count'))
check('session records the quiz score', bool(first_session.get('quiz_scores')),
      first_session.get('quiz_scores'))

status, dashboard = call('GET', '/api/sidekick/dashboard', None, token)
stats = (dashboard or {}).get('stats') or {}
check('dashboard reflects the attempt', stats.get('quizzes_taken') == 1, stats)

# --- G. User isolation -----------------------------------------------------
other_email = 'live.e2e.other.%d@example.com' % stamp
status, other = call('POST', '/api/auth/register',
                     {'name': 'Other', 'email': other_email, 'password': 'Passw0rd!23'})
other_token = other.get('access_token')
status, _ = call('GET', '/api/sidekick/quiz/%s' % quiz_id, None, other_token)
check('other user cannot read the quiz', status == 404, status)
status, other_dashboard = call('GET', '/api/sidekick/dashboard', None, other_token)
other_stats = (other_dashboard or {}).get('stats') or {}
check('other user has an empty dashboard', other_stats.get('quizzes_taken') == 0, other_stats)

print('\n%s' % ('ALL LIVE CHECKS PASSED' if not failures else 'FAILURES: %s' % failures))
sys.exit(1 if failures else 0)
