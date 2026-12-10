"""Regression tests for objective assessment scoring.

Round 1 quizzes must be graded like an MCQ examination (exactly one mark per
correct option, zero for incorrect or unanswered, no AI and no
explanation-length scoring) and Round 2 coding must report verdicts produced by
real sandboxed execution of the submitted code.
"""

import json

from app import app
from models import Quiz, QuizAnswer, QuizQuestion, db
from helpers import quiz_questions, register

PY_SUM_OK = (
    "import sys\n"
    "data = sys.stdin.read().split()\n"
    "n = int(data[0])\n"
    "print(sum(int(v) for v in data[1:1 + n]))\n"
)
PY_SUM_WRONG = "import sys\nsys.stdin.read()\nprint(-999999)\n"
PY_SYNTAX_ERROR = "def solve(:\n    pass\n"
PY_RUNTIME_ERROR = "import sys\nsys.stdin.read()\nraise ValueError('boom')\n"


def start_quiz(client, headers, count=10, subject='Python', category='technical'):
    response = client.post('/api/rounds/quiz/start', headers=headers, json={
        'category': category, 'mode': 'general', 'subject': subject,
        'question_count': count, 'duration_seconds': 600,
    })
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


def answer_paper(questions, wrong=0, skip=0):
    """Correct answers, with the last ``wrong`` answered wrongly and the first
    ``skip`` left unanswered."""
    answers = {}
    for index, question in enumerate(questions):
        if index < skip:
            continue
        correct = question['correct_index']
        if index >= len(questions) - wrong:
            answers[str(question['id'])] = (correct + 1) % len(question['options'])
        else:
            answers[str(question['id'])] = correct
    return answers


def submit(client, headers, quiz_id, answers, **extra):
    payload = {'answers': answers, 'time_taken_seconds': 300}
    payload.update(extra)
    response = client.post(f'/api/rounds/quiz/{quiz_id}/submit', headers=headers,
                           json=payload)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


# ---------------------------------------------------------------------------
# Round 1 - objective MCQ scoring
# ---------------------------------------------------------------------------

def test_quiz_awards_exactly_one_mark_per_correct_answer(client):
    headers = register(client, email='marks-8of10@example.com')
    quiz = start_quiz(client, headers, count=10)
    assert len(quiz['questions']) == 10
    questions = quiz_questions(quiz['id'])

    result = submit(client, headers, quiz['id'], answer_paper(questions, wrong=2))

    assert result['evaluation'] == 'objective_mcq'
    assert result['marks_per_question'] == 1
    assert result['total_questions'] == 10
    assert result['correct_count'] == 8
    assert result['incorrect_count'] == 2
    assert result['unanswered_count'] == 0
    assert result['score'] == 8
    assert result['max_score'] == 10
    assert result['marks_label'] == '8/10'
    assert result['accuracy_pct'] == 80.0
    # A mark is never weighted by difficulty: score is the correct-answer count.
    assert result['score'] == result['correct_count']


def test_unanswered_questions_earn_zero_marks(client):
    headers = register(client, email='marks-unanswered@example.com')
    quiz = start_quiz(client, headers, count=10)
    questions = quiz_questions(quiz['id'])

    result = submit(client, headers, quiz['id'], answer_paper(questions, skip=2))

    assert result['correct_count'] == 8
    assert result['incorrect_count'] == 0
    assert result['unanswered_count'] == 2
    assert result['score'] == 8
    assert result['max_score'] == 10
    assert result['accuracy_pct'] == 80.0


def test_explanation_length_does_not_affect_the_score(client):
    headers = register(client, email='marks-explanations@example.com')
    quiz = start_quiz(client, headers, count=10)
    with app.app_context():
        rows = (QuizQuestion.query.filter_by(quiz_id=quiz['id'])
                .order_by(QuizQuestion.order_index).all())
        rows[0].explanation = 'x' * 6000      # very long explanation
        rows[1].explanation = ''              # no explanation at all
        db.session.commit()

    questions = quiz_questions(quiz['id'])
    result = submit(client, headers, quiz['id'], answer_paper(questions))

    assert result['score'] == 10
    assert result['max_score'] == 10
    assert result['accuracy_pct'] == 100.0
    assert result['incorrect_count'] == 0

    # The wrong answers of a second attempt are graded the same way, whatever
    # the explanations look like.
    quiz2 = start_quiz(client, headers, count=10)
    with app.app_context():
        rows = QuizQuestion.query.filter_by(quiz_id=quiz2['id']).all()
        rows[0].explanation = 'y' * 4000
        db.session.commit()
    result2 = submit(client, headers, quiz2['id'],
                     answer_paper(quiz_questions(quiz2['id']), wrong=3))
    assert result2['score'] == 7
    assert result2['incorrect_count'] == 3


def test_question_wise_review_reports_status_and_marks(client):
    headers = register(client, email='marks-review@example.com')
    quiz = start_quiz(client, headers, count=10)
    questions = quiz_questions(quiz['id'])

    result = submit(client, headers, quiz['id'], answer_paper(questions, wrong=2))

    review = result['questions']
    assert len(review) == 10
    assert sum(1 for item in review if item['status'] == 'correct') == 8
    assert sum(1 for item in review if item['status'] == 'incorrect') == 2
    for item in review:
        assert item['marks_available'] == 1
        assert item['marks_awarded'] == (1 if item['is_correct'] else 0)
        assert item['correct_index'] is not None
        assert item['explanation'] is not None
        assert item['selected_index'] is not None

    wrong = [item for item in review if not item['is_correct']][0]
    assert wrong['selected_index'] != wrong['correct_index']

    # No technical-interview evaluation leaks into the MCQ review.
    blob = json.dumps(result).lower()
    assert 'mock mode' not in blob
    assert 'explanation length' not in blob


def test_client_supplied_score_is_ignored(client):
    headers = register(client, email='marks-tamper@example.com')
    quiz = start_quiz(client, headers, count=10)
    questions = quiz_questions(quiz['id'])

    result = submit(client, headers, quiz['id'], answer_paper(questions, wrong=2),
                    score=10, max_score=10, correct_count=10, accuracy=100)

    assert result['score'] == 8
    assert result['correct_count'] == 8
    assert result['accuracy_pct'] == 80.0


def test_score_and_topic_results_are_persisted_and_not_duplicated(client):
    headers = register(client, email='marks-persist@example.com')
    quiz = start_quiz(client, headers, count=10)
    questions = quiz_questions(quiz['id'])

    first = submit(client, headers, quiz['id'], answer_paper(questions, wrong=2))
    assert first['score'] == 8

    with app.app_context():
        row = db.session.get(Quiz, quiz['id'])
        assert row.score == 8
        assert row.max_score == 10
        assert round(row.accuracy, 4) == 0.8
        answers = QuizAnswer.query.filter_by(quiz_id=quiz['id']).all()
        assert len(answers) == 10
        assert sum(1 for a in answers if a.is_correct) == 8
        assert sum(a.marks_awarded or 0 for a in answers) == 8
        assert all((a.marks_awarded or 0) in (0, 1) for a in answers)

    stored = client.get(f'/api/sidekick/quiz/{quiz["id"]}/result', headers=headers)
    assert stored.status_code == 200
    stored_body = stored.get_json()
    assert stored_body['score'] == 8
    assert stored_body['max_score'] == 10
    assert stored_body['marks_label'] == '8/10'

    # A duplicate submission must not award marks twice.
    submit(client, headers, quiz['id'], answer_paper(questions))
    with app.app_context():
        row = db.session.get(Quiz, quiz['id'])
        assert row.score == 8
        assert QuizAnswer.query.filter_by(quiz_id=quiz['id']).count() == 10


def test_unknown_question_ids_are_rejected_by_the_grader(client):
    headers = register(client, email='marks-foreign-ids@example.com')
    quiz = start_quiz(client, headers, count=5)
    questions = quiz_questions(quiz['id'])

    result = submit(client, headers, quiz['id'],
                    {'999999': 0, str(questions[0]['id']): questions[0]['correct_index']})

    assert result['correct_count'] == 1
    assert result['unanswered_count'] == 4
    assert result['score'] == 1
    assert result['max_score'] == 5


# ---------------------------------------------------------------------------
# Round 2 - coding verdicts come from real execution
# ---------------------------------------------------------------------------

def coding(client, headers, path, code, language='python', problem='array-sum'):
    return client.post(f'/api/rounds/coding/{path}', headers=headers, json={
        'problem_key': problem, 'language': language, 'code': code,
    })


def test_run_code_executes_without_awarding_a_score(client):
    headers = register(client, email='coding-run@example.com')
    before = client.get('/api/rounds/coding/submissions', headers=headers).get_json()

    run = coding(client, headers, 'run', PY_SUM_OK)
    assert run.status_code == 200, run.get_data(as_text=True)
    body = run.get_json()
    assert body['status'] == 'accepted', body
    assert body['passed'] == body['total'] > 0
    assert body['failed'] == 0
    assert body.get('score') in (None, 0)

    after = client.get('/api/rounds/coding/submissions', headers=headers).get_json()
    assert len(after) == len(before)  # running code records no submission


def test_accepted_and_wrong_answer_reflect_real_test_cases(client):
    headers = register(client, email='coding-verdicts@example.com')

    accepted = coding(client, headers, 'submit', PY_SUM_OK).get_json()
    assert accepted['status'] == 'accepted', accepted
    assert accepted['passed'] == accepted['total'] > 0
    assert accepted['failed'] == 0
    assert accepted['submission']['status'] == 'accepted'

    wrong = coding(client, headers, 'submit', PY_SUM_WRONG).get_json()
    assert wrong['status'] == 'wrong_answer', wrong
    assert wrong['passed'] == 0
    assert wrong['failed'] == wrong['total'] > 0

    # Verdicts are execution outcomes, never a subjective out-of-ten score.
    assert 'max_score' not in accepted
    assert accepted.get('evaluation') in (None, 'code_execution')


def test_syntax_error_is_a_compilation_error(client):
    headers = register(client, email='coding-compile@example.com')
    result = coding(client, headers, 'submit', PY_SYNTAX_ERROR)
    assert result.status_code == 200, result.get_data(as_text=True)
    body = result.get_json()
    assert body['status'] == 'compilation_error', body
    assert body['passed'] == 0
    assert body.get('error') or body.get('stderr')


def test_runtime_error_is_reported_from_the_sandbox(client):
    headers = register(client, email='coding-runtime@example.com')
    result = coding(client, headers, 'submit', PY_RUNTIME_ERROR)
    assert result.status_code == 200, result.get_data(as_text=True)
    body = result.get_json()
    assert body['status'] == 'runtime_error', body
    assert body['passed'] == 0
    assert body.get('error') or body.get('stderr')
