"""Live check that quiz scoring is objective MCQ and coding is real execution.

Drives the deployed HTTP API only (no local app, no mocks):

    register -> 10-question quiz -> submit -> verify 1-mark-per-question
    scoring, accuracy formula, unanswered = 0 marks, question-wise review,
    no AI/Mock-Mode feedback -> coding accepted / wrong answer / compilation
    error / runtime error with real execution output

Usage: python3 scripts/live_assessment.py https://<deployed-host>
"""

import json
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else '').rstrip('/')
if not BASE:
    raise SystemExit('usage: live_assessment.py <base-url>')

failures = []


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    request.add_header('Content-Type', 'application/json')
    request.add_header('Accept', 'application/json')
    request.add_header('User-Agent', 'career-connect-live-assessment/1.0')
    if token:
        request.add_header('Authorization', 'Bearer ' + token)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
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
    check('register', status in (200, 201) and body.get('access_token'), status)
    return body.get('access_token')


PY_SUM = (
    'import sys\n'
    'data = sys.stdin.read().split()\n'
    'n = int(data[0])\n'
    'print(sum(int(v) for v in data[1:1 + n]))\n'
)
PY_WRONG = 'print(0)\n'
PY_SYNTAX = 'def solve(:\n    return 1\n'
PY_RUNTIME = 'raise ValueError("boom")\n'

token = register('assessment')

# --- Round 1: objective MCQ scoring ---------------------------------------
status, quiz = call('POST', '/api/rounds/quiz/start', {
    'category': 'technical', 'mode': 'general', 'subject': 'Python',
    'difficulty': 'mixed', 'question_count': 10, 'duration_seconds': 600,
}, token=token)
questions = quiz.get('questions', [])
check('quiz start returns 10 questions', status == 200 and len(questions) == 10,
      {'status': status, 'count': len(questions)})
check('answer key hidden before submission',
      all('correct_index' not in q for q in questions))
check('every question carries 1 mark', all(q.get('marks') == 1 for q in questions),
      [q.get('marks') for q in questions][:10])

# Answer option 0 everywhere; after submission the API reveals the key so the
# expected mark total can be derived independently of the server's own count.
answers = {str(q['id']): 0 for q in questions}
status, result = call('POST', '/api/rounds/quiz/%s/submit' % quiz['id'], {
    'answers': answers, 'time_taken_seconds': 240,
}, token=token)
check('quiz submit accepted', status == 200, status)

review = result.get('questions') or []
expected_correct = sum(1 for q in review if q.get('correct_index') == 0)
check('score equals number of correct answers',
      result.get('score') == expected_correct,
      {'score': result.get('score'), 'expected': expected_correct})
check('max_score equals question count', result.get('max_score') == 10,
      result.get('max_score'))
check('accuracy = correct / total * 100',
      abs((result.get('accuracy_pct') or 0) - round(expected_correct / 10.0 * 100, 1)) < 0.11,
      {'accuracy_pct': result.get('accuracy_pct'), 'expected': expected_correct * 10})
check('marks label is "x/10"', result.get('marks_label') == '%d/10' % expected_correct,
      result.get('marks_label'))
check('evaluation is objective_mcq', result.get('evaluation') == 'objective_mcq',
      result.get('evaluation'))
check('counts add up (correct + incorrect + unanswered == total)',
      (result.get('correct_count', 0) + result.get('incorrect_count', 0)
       + result.get('unanswered_count', 0)) == 10,
      {'correct': result.get('correct_count'), 'incorrect': result.get('incorrect_count'),
       'unanswered': result.get('unanswered_count')})
check('question-wise review present',
      len(review) == 10 and all(q.get('status') in ('correct', 'incorrect', 'unanswered')
                                for q in review))
check('one mark awarded only for correct answers',
      all((q.get('marks_awarded') == 1) == (q.get('status') == 'correct') for q in review))
check('no AI / Mock Mode feedback in quiz result',
      'Mock Mode' not in json.dumps(result) and 'feedback' not in json.dumps(result).lower())

# Unanswered questions must score zero.
status, quiz2 = call('POST', '/api/rounds/quiz/start', {
    'category': 'aptitude', 'mode': 'general', 'difficulty': 'beginner',
    'question_count': 5, 'duration_seconds': 300,
}, token=token)
status, result2 = call('POST', '/api/rounds/quiz/%s/submit' % quiz2['id'], {
    'answers': {}, 'time_taken_seconds': 30,
}, token=token)
check('blank submission scores 0',
      status == 200 and result2.get('score') == 0 and result2.get('accuracy_pct') == 0.0,
      {'score': result2.get('score'), 'accuracy': result2.get('accuracy_pct')})
check('blank submission counts as unanswered',
      result2.get('unanswered_count') == 5 and result2.get('max_score') == 5,
      {'unanswered': result2.get('unanswered_count'), 'max': result2.get('max_score')})

# --- Round 2: real execution verdicts -------------------------------------
status, languages = call('GET', '/api/rounds/coding/languages', token=token)
check('language availability reported', status == 200 and 'python' in languages, status)


def coding(endpoint, code):
    status, body = call('POST', '/api/rounds/coding/%s' % endpoint, {
        'problem_key': 'array-sum', 'language': 'python', 'code': code,
    }, token=token)
    return status, body


status, accepted = coding('submit', PY_SUM)
check('correct solution is accepted',
      status == 200 and accepted.get('status') == 'accepted'
      and accepted.get('passed') == accepted.get('total'),
      {'status': status, 'verdict': accepted.get('status'),
       'passed': accepted.get('passed'), 'total': accepted.get('total')})
check('accepted result has no subjective score',
      'max_score' not in accepted and 'score' not in accepted,
      list(accepted.keys()))
check('accepted result reports runtime and memory',
      (accepted.get('runtime_ms') or 0) > 0 and (accepted.get('memory_kb') or 0) > 0,
      {'runtime_ms': accepted.get('runtime_ms'), 'memory_kb': accepted.get('memory_kb')})

status, wrong = coding('submit', PY_WRONG)
check('incorrect solution is wrong answer with real failing cases',
      status == 200 and wrong.get('status') == 'wrong_answer'
      and wrong.get('failed', 0) >= 1
      and (wrong.get('passed') or 0) + (wrong.get('failed') or 0) == wrong.get('total'),
      {'verdict': wrong.get('status'), 'passed': wrong.get('passed'),
       'failed': wrong.get('failed'), 'total': wrong.get('total')})

status, compile_err = coding('submit', PY_SYNTAX)
check('syntax error is a compilation error',
      status == 200 and compile_err.get('status') == 'compilation_error',
      {'verdict': compile_err.get('status')})
check('compilation error exposes the compiler message',
      bool(compile_err.get('error') or compile_err.get('compile_output')),
      str(compile_err.get('error'))[:120])

status, runtime_err = coding('submit', PY_RUNTIME)
check('failing program is a runtime error',
      status == 200 and runtime_err.get('status') == 'runtime_error',
      {'verdict': runtime_err.get('status')})
check('runtime error exposes the program error output',
      bool(runtime_err.get('error')), str(runtime_err.get('error'))[:120])

status, run = coding('run', PY_SUM)
check('run code executes samples without scoring',
      status == 200 and run.get('status') in ('accepted', 'ran')
      and 'max_score' not in run,
      {'verdict': run.get('status')})

print()
if failures:
    print('%d check(s) failed: %s' % (len(failures), ', '.join(failures)))
    raise SystemExit(1)
print('All live assessment checks passed.')
