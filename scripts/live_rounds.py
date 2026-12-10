"""Live check of the four interview rounds against a deployed Career Connect.

Drives the real deployed HTTP API (no local app, no mocks):

    register -> round 1 quiz start/submit -> round 2 run/submit with real
    execution -> round 3 technical conversation + report -> round 4 HR
    conversation + rubric report -> cross-user isolation

Usage: python3 scripts/live_rounds.py https://<deployed-host>
"""

import json
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else '').rstrip('/')
if not BASE:
    raise SystemExit('usage: live_rounds.py <base-url>')

failures = []


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    request.add_header('Content-Type', 'application/json')
    request.add_header('Accept', 'application/json')
    request.add_header('User-Agent', 'career-connect-live-rounds/1.0')
    if token:
        request.add_header('Authorization', 'Bearer ' + token)
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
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


def register(tag):
    email = 'live-%s-%d@example.com' % (tag, int(time.time() * 1000))
    status, body = call('POST', '/api/auth/register', {
        'name': 'Live ' + tag, 'email': email, 'password': 'LiveDemo#2026',
    })
    check('register %s' % tag, status in (200, 201) and body.get('access_token'), status)
    return body.get('access_token')


PY_SUM = (
    'import sys\n'
    'data = sys.stdin.read().split()\n'
    'n = int(data[0])\n'
    'print(sum(int(v) for v in data[1:1 + n]))\n'
)

token = register('rounds')

# --- Round 1: assessment ---------------------------------------------------
status, config = call('GET', '/api/rounds/quiz/config', token=token)
check('round 1 config', status == 200 and config.get('categories', {}).get('aptitude'), status)

status, quiz = call('POST', '/api/rounds/quiz/start', {
    'category': 'technical', 'mode': 'general', 'subject': 'Python',
    'difficulty': 'beginner', 'question_count': 5, 'duration_seconds': 600,
}, token=token)
check('round 1 start', status == 200 and len(quiz.get('questions', [])) == 5, status)
check('round 1 hides answer key',
      all('correct_index' not in q for q in quiz.get('questions', [])))

answers = {str(q['id']): 0 for q in quiz.get('questions', [])[:4]}
status, result = call('POST', '/api/rounds/quiz/%s/submit' % quiz['id'], {
    'answers': answers, 'time_taken_seconds': 300, 'marked_count': 2,
    'auto_submitted': True,
}, token=token)
check('round 1 submit', status == 200 and 'correct_count' in result, status)
check('round 1 topic analysis', bool(result.get('topic_analysis')), result.get('topic_analysis'))
check('round 1 auto-submit metadata',
      result.get('auto_submitted') is True and result.get('marked_count') == 2)
check('round 1 unanswered tracked', result.get('unanswered_count') == 1)

# --- Round 2: coding with real execution -----------------------------------
status, languages = call('GET', '/api/rounds/coding/languages', token=token)
available = [name for name, info in (languages or {}).items()
             if isinstance(info, dict) and info.get('available')]
check('round 2 languages', status == 200 and bool(available), available)

status, problems = call('GET', '/api/rounds/coding/problems', token=token)
check('round 2 catalogue', status == 200 and any(p['key'] == 'array-sum'
                                                for p in problems.get('problems', [])))

status, run = call('POST', '/api/rounds/coding/run', {
    'problem_key': 'array-sum', 'language': 'python', 'code': PY_SUM,
}, token=token)
check('round 2 run executes real code',
      status == 200 and run.get('status') == 'accepted' and run.get('passed') == run.get('total'),
      {'status': status, 'verdict': run.get('status'), 'passed': run.get('passed')})

status, submitted = call('POST', '/api/rounds/coding/submit', {
    'problem_key': 'array-sum', 'language': 'python', 'code': PY_SUM,
}, token=token)
check('round 2 submit accepted', status == 200 and submitted.get('status') == 'accepted',
      submitted.get('status'))
check('round 2 stores submission', bool(submitted.get('submission', {}).get('id')))
check('round 2 reports runtime', isinstance(submitted.get('runtime_ms'), (int, float)))

status, wrong = call('POST', '/api/rounds/coding/submit', {
    'problem_key': 'array-sum', 'language': 'python',
    'code': 'import sys\nsys.stdin.read()\nprint(-999999)\n',
}, token=token)
check('round 2 wrong answer detected',
      status == 200 and wrong.get('status') == 'wrong_answer' and wrong.get('passed') == 0,
      wrong.get('status'))

# --- Round 3: technical interview ------------------------------------------
status, tech = call('POST', '/api/rounds/technical/start', {
    'mode': 'general', 'domain': 'Software Engineer', 'difficulty': 'intermediate',
    'max_questions': 3,
}, token=token)
check('round 3 start', status in (200, 201) and tech.get('current_question', {}).get('question'),
      status)
tech_id = tech.get('session_id')
check('round 3 no mcq options', 'options' not in (tech.get('current_question') or {}))

status, weak = call('POST', '/api/rounds/technical/%s/answer' % tech_id,
                    {'answer': 'I am not sure.'}, token=token)
check('round 3 evaluates weak answer',
      status == 200 and weak.get('history') and weak['history'][0].get('score') is not None,
      status)
check('round 3 follow-up asked',
      bool(weak.get('current_question')) and
      (weak['current_question'].get('is_follow_up')
       or weak['current_question']['id'] != tech['current_question']['id']))

payload = weak
for _ in range(6):
    if not payload.get('current_question'):
        break
    status, payload = call('POST', '/api/rounds/technical/%s/answer' % tech_id, {
        'answer': ('An array stores contiguous elements with O(1) indexing; a linked list '
                   'uses nodes and pointers so insertion is O(1) but lookup is O(n).'),
    }, token=token)
    if status != 200:
        break

status, tech_done = call('POST', '/api/rounds/technical/%s/finish' % tech_id, {}, token=token)
check('round 3 report', status == 200 and tech_done.get('report', {}).get('overall_score') is not None,
      status)
check('round 3 per-question feedback',
      bool(tech_done.get('report', {}).get('per_question')))

status, tech_history = call('GET', '/api/rounds/technical/history', token=token)
rows = tech_history if isinstance(tech_history, list) else tech_history.get('history', [])
check('round 3 history stored', status == 200 and any(item.get('id') == tech_id for item in rows),
      status)

# --- Round 4: HR interview -------------------------------------------------
status, hr = call('POST', '/api/rounds/hr/start', {
    'mode': 'general', 'domain': 'Software Engineer', 'max_questions': 3,
}, token=token)
check('round 4 start', status in (200, 201) and hr.get('current_question', {}).get('question'), status)
hr_id = hr.get('session_id')

story = ('Situation: our final year team missed a deadline. Task: I owned the release plan. '
         'Action: I split work into daily goals, ran short stand-ups and paired with the '
         'teammate who was blocked. Result: we shipped with all tests passing.')
status, hr_payload = call('POST', '/api/rounds/hr/%s/answer' % hr_id,
                          {'answer': story}, token=token)
check('round 4 evaluates behavioural answer',
      status == 200 and hr_payload.get('history') and
      hr_payload['history'][0].get('score') is not None, status)

for _ in range(5):
    if not hr_payload.get('current_question'):
        break
    status, hr_payload = call('POST', '/api/rounds/hr/%s/answer' % hr_id,
                              {'answer': story}, token=token)
    if status != 200:
        break

status, hr_done = call('POST', '/api/rounds/hr/%s/finish' % hr_id, {}, token=token)
check('round 4 rubric report',
      status == 200 and hr_done.get('report', {}).get('rubric') and
      hr_done['report'].get('overall_score') is not None, status)
check('round 4 states its limits', 'disclaimer' in hr_done.get('report', {}))

# --- Isolation -------------------------------------------------------------
other = register('other')
status, _ = call('GET', '/api/rounds/quiz/%s' % quiz['id'], token=other)
check('round 1 isolated per user', status == 404, status)
status, _ = call('GET', '/api/rounds/hr/%s' % hr_id, token=other)
check('round 4 isolated per user', status == 404, status)
status, _ = call('GET', '/api/rounds/quiz/config')
check('round endpoints require auth', status == 401, status)

print('\n%d checks failed' % len(failures))
sys.exit(1 if failures else 0)
