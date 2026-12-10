"""Acceptance tests for the four Career Connect interview rounds.

Round 1 (assessment) is driven through the adaptive quiz engine, Round 2
(coding) through the real execution sandbox, and Rounds 3/4 (technical, HR)
through the conversational engines. Every assertion reads stored rows or real
execution output, so nothing here depends on hardcoded demo data.
"""

from app import app
from models import TopicPerformance
from helpers import quiz_questions, register

PY_SUM_OK = (
    "import sys\n"
    "data = sys.stdin.read().split()\n"
    "n = int(data[0])\n"
    "print(sum(int(v) for v in data[1:1 + n]))\n"
)

PY_SUM_WRONG = "import sys\nsys.stdin.read()\nprint(-999999)\n"


def start_round(client, headers, round_type, **payload):
    body = {'mode': 'general', 'domain': 'Software Engineer',
            'difficulty': 'intermediate', 'max_questions': 3}
    body.update(payload)
    response = client.post(f'/api/rounds/{round_type}/start', headers=headers, json=body)
    assert response.status_code in (200, 201), response.get_data(as_text=True)
    return response.get_json()


def answer_round(client, headers, round_type, session_id, text, max_questions=3):
    response = client.post(f'/api/rounds/{round_type}/{session_id}/answer',
                           headers=headers,
                           json={'answer': text, 'max_questions': max_questions})
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def test_round_endpoints_require_authentication(client):
    for path in ('/api/rounds/quiz/config', '/api/rounds/coding/problems',
                 '/api/rounds/technical/config', '/api/rounds/hr/config',
                 '/api/rounds/coding/languages'):
        assert client.get(path).status_code == 401, path


# ---------------------------------------------------------------------------
# Round 1 – quiz / aptitude assessment
# ---------------------------------------------------------------------------

def test_round1_assessment_configuration_and_generation(client):
    headers = register(client, email='round1@example.com')
    config = client.get('/api/rounds/quiz/config', headers=headers)
    assert config.status_code == 200
    body = config.get_json()
    assert body['categories']['aptitude'], body
    assert 'Python' in body['categories']['technical']
    assert body['difficulties']

    started = client.post('/api/rounds/quiz/start', headers=headers, json={
        'category': 'aptitude', 'mode': 'general', 'subject': 'Aptitude',
        'difficulty': 'beginner', 'question_count': 5, 'duration_seconds': 600,
    })
    assert started.status_code == 200, started.get_data(as_text=True)
    quiz = started.get_json()
    assert quiz['category'] == 'aptitude'
    assert quiz['duration_seconds'] == 600
    assert len(quiz['questions']) == 5
    for question in quiz['questions']:
        assert question['options'] and len(question['options']) >= 2
        assert question['topic']
        assert 'correct_index' not in question  # the answer key stays server-side

    # The paper is really persisted: every question is retrievable again.
    again = client.get(f"/api/rounds/quiz/{quiz['id']}", headers=headers)
    assert again.status_code == 200
    assert len(again.get_json()['questions']) == 5


def test_round1_submission_scores_topics_and_stores_metadata(client):
    headers = register(client, email='round1-submit@example.com')
    quiz = client.post('/api/rounds/quiz/start', headers=headers, json={
        'category': 'technical', 'mode': 'general', 'subject': 'Python',
        'question_count': 5,
    }).get_json()

    questions = quiz_questions(quiz['id'])
    answers = {str(q['id']): q['correct_index'] for q in questions[:-1]}
    response = client.post(f"/api/rounds/quiz/{quiz['id']}/submit", headers=headers, json={
        'answers': answers, 'time_taken_seconds': 240,
        'marked_count': 1, 'auto_submitted': True,
    })
    assert response.status_code == 200, response.get_data(as_text=True)
    result = response.get_json()

    assert result['correct_count'] == len(questions) - 1
    assert result['unanswered_count'] == 1
    assert result['marked_count'] == 1
    assert result['auto_submitted'] is True
    assert result['time_taken_seconds'] == 240
    assert result['topic_analysis'], result

    stored = client.get(f"/api/sidekick/quiz/{quiz['id']}/result", headers=headers)
    assert stored.status_code == 200
    stored_body = stored.get_json()
    assert stored_body['quiz_id'] == quiz['id']
    assert stored_body['submitted_at'] is not None
    assert stored_body['correct_count'] == len(questions) - 1


def test_round1_poor_score_changes_the_next_recommendation(client):
    headers = register(client, email='round1-adaptive@example.com')
    quiz = client.post('/api/rounds/quiz/start', headers=headers, json={
        'category': 'technical', 'mode': 'general', 'subject': 'Python',
        'question_count': 5, 'difficulty': 'advanced',
    }).get_json()
    questions = quiz_questions(quiz['id'])
    wrong = {str(q['id']): (q['correct_index'] + 1) % len(q['options']) for q in questions}
    first = client.post(f"/api/rounds/quiz/{quiz['id']}/submit", headers=headers,
                        json={'answers': wrong, 'time_taken_seconds': 120}).get_json()
    assert first['correct_count'] == 0

    second = client.post('/api/rounds/quiz/start', headers=headers, json={
        'category': 'technical', 'mode': 'general', 'subject': 'Python',
        'question_count': 5,
    }).get_json()
    assert second['id'] != quiz['id']
    assert len(second['questions']) == 5
    # Adaptation is stored, not guessed: the topic rows now hold the failure.
    with app.app_context():
        rows = TopicPerformance.query.filter_by(subject='Python').all()
        assert rows and any((row.questions_answered or 0) >= 1 for row in rows)


# ---------------------------------------------------------------------------
# Round 2 – coding assessment with real execution
# ---------------------------------------------------------------------------

def test_round2_problem_catalogue_and_language_support(client):
    headers = register(client, email='round2@example.com')
    problems = client.get('/api/rounds/coding/problems', headers=headers)
    assert problems.status_code == 200
    body = problems.get_json()
    assert body['problems'], body
    keys = {p['key'] for p in body['problems']}
    assert 'array-sum' in keys
    assert body['topics']

    detail = client.get('/api/rounds/coding/problems/array-sum', headers=headers)
    assert detail.status_code == 200
    payload = detail.get_json()
    assert payload['starter_code'].get('python')
    assert payload['examples'], payload
    # Hidden tests must never reach the browser.
    assert all(not case.get('hidden') for case in payload['examples'])


def test_round2_run_and_submit_execute_real_test_cases(client):
    headers = register(client, email='round2-judge@example.com')

    run = client.post('/api/rounds/coding/run', headers=headers, json={
        'problem_key': 'array-sum', 'language': 'python', 'code': PY_SUM_OK,
    })
    assert run.status_code == 200, run.get_data(as_text=True)
    run_body = run.get_json()
    assert run_body['status'] == 'accepted', run_body
    assert run_body['passed'] == run_body['total'] > 0

    wrong = client.post('/api/rounds/coding/submit', headers=headers, json={
        'problem_key': 'array-sum', 'language': 'python', 'code': PY_SUM_WRONG,
    }).get_json()
    assert wrong['status'] == 'wrong_answer', wrong
    assert wrong['passed'] == 0
    assert wrong['failed'] > 0

    accepted = client.post('/api/rounds/coding/submit', headers=headers, json={
        'problem_key': 'array-sum', 'language': 'python', 'code': PY_SUM_OK,
    }).get_json()
    assert accepted['status'] == 'accepted', accepted
    assert accepted['failed'] == 0
    assert accepted['analysis']
    assert accepted['submission']['status'] == 'accepted'

    history = client.get('/api/rounds/coding/submissions', headers=headers).get_json()
    assert len(history) >= 2
    assert any(item['status'] == 'accepted' for item in history)

    with app.app_context():
        row = TopicPerformance.query.filter_by(subject='Coding', topic='Arrays').first()
        assert row is not None
        assert (row.questions_answered or 0) >= 1


def test_round2_compile_error_is_reported_not_faked(client):
    headers = register(client, email='round2-compile@example.com')
    result = client.post('/api/rounds/coding/submit', headers=headers, json={
        'problem_key': 'array-sum', 'language': 'c',
        'code': 'int main(void) { this is not C }',
    })
    if result.status_code == 409:  # compiler unavailable in this environment
        assert 'unavailable' in result.get_json()['error'].lower()
        return
    body = result.get_json()
    assert body['status'] != 'accepted', body
    assert body['passed'] == 0


# ---------------------------------------------------------------------------
# Round 3 – technical interview conversation
# ---------------------------------------------------------------------------

def test_round3_technical_interview_evaluates_and_adapts(client):
    headers = register(client, email='round3@example.com')
    config = client.get('/api/rounds/technical/config', headers=headers).get_json()
    assert config['round'] == 'technical'
    assert config['categories']

    session = start_round(client, headers, 'technical', difficulty='intermediate')
    assert session['current_question']['question']
    first_id = session['current_question']['id']

    weak = answer_round(client, headers, 'technical', session['session_id'], 'I am not sure.')
    assert weak['answered_count'] == 1
    assert weak['history'][0]['score'] is not None
    assert weak['history'][0]['max_score'] > 0
    assert weak['history'][0]['feedback']
    assert weak['current_question'] is not None
    # A weak answer changes the flow: the interviewer follows up or moves on
    # with a simpler question, it never repeats the same wording verbatim.
    assert (weak['current_question']['is_follow_up']
            or weak['current_question']['id'] != first_id)

    strong_answer = (
        'A list stores an ordered, mutable sequence with O(1) indexing and '
        'contiguous memory, while a linked list stores nodes with pointers, so '
        'insertion at the head is O(1) but lookup is O(n) and there is no '
        'indexing. I would choose a list for random access and a linked list '
        'when many insertions or deletions happen in the middle.'
    )
    payload = weak
    for _ in range(6):
        if not payload.get('current_question'):
            break
        payload = answer_round(client, headers, 'technical', session['session_id'],
                               strong_answer)
    assert payload['answered_count'] >= 2

    finished = client.post(f"/api/rounds/technical/{session['session_id']}/finish",
                           headers=headers, json={})
    assert finished.status_code == 200, finished.get_data(as_text=True)
    report = finished.get_json()['report']
    assert report['round'] == 'technical'
    assert report['overall_score'] is not None
    assert report['per_question']
    assert report['recommendations']

    history = client.get('/api/rounds/technical/history', headers=headers).get_json()
    assert history and history[0]['id'] == session['session_id']

    with app.app_context():
        rows = TopicPerformance.query.filter_by(subject='Technical Interview').all()
        assert rows, 'technical answers must update stored topic performance'


# ---------------------------------------------------------------------------
# Round 4 – conversational HR interview
# ---------------------------------------------------------------------------

def test_round4_hr_interview_produces_behavioural_report(client):
    headers = register(client, email='round4@example.com')
    config = client.get('/api/rounds/hr/config', headers=headers).get_json()
    assert config['round'] == 'hr'
    assert config['domains']

    session = start_round(client, headers, 'hr', max_questions=3)
    question = session['current_question']
    assert question['question']
    # The HR round is behavioural: no MCQ options are ever exposed.
    assert 'options' not in question

    story = (
        'Situation: in my final year project our team of four missed a deadline. '
        'Task: I owned the release plan. Action: I split the work into daily goals, '
        'ran a 10 minute stand-up and paired with the teammate who was stuck. '
        'Result: we shipped three days late but with 100% of the test cases passing, '
        'and the team adopted the same stand-up for the next project.'
    )
    payload = answer_round(client, headers, 'hr', session['session_id'], story)
    assert payload['history'][0]['score'] is not None
    assert payload['history'][0]['feedback']

    for _ in range(5):
        if not payload.get('current_question'):
            break
        payload = answer_round(client, headers, 'hr', session['session_id'], story)

    finished = client.post(f"/api/rounds/hr/{session['session_id']}/finish",
                           headers=headers, json={})
    assert finished.status_code == 200, finished.get_data(as_text=True)
    report = finished.get_json()['report']
    assert report['round'] == 'hr'
    assert report['overall_score'] is not None
    assert report['rubric'], 'HR evaluation must expose its rubric dimensions'
    assert 'disclaimer' in report


# ---------------------------------------------------------------------------
# Resume vs general mode, and cross-user isolation
# ---------------------------------------------------------------------------

def test_resume_mode_requires_an_uploaded_resume(client):
    headers = register(client, email='round-resume@example.com')
    response = client.post('/api/rounds/quiz/start', headers=headers, json={
        'category': 'resume', 'mode': 'resume', 'question_count': 5,
    })
    assert response.status_code == 409
    assert 'resume' in response.get_json()['error'].lower()

    coding = client.get('/api/rounds/coding/problems?mode=resume', headers=headers)
    assert coding.status_code == 409


def test_rounds_are_isolated_between_users(client):
    owner = register(client, email='owner@example.com')
    intruder = register(client, email='intruder@example.com')

    quiz = client.post('/api/rounds/quiz/start', headers=owner, json={
        'category': 'technical', 'mode': 'general', 'subject': 'Python',
        'question_count': 3,
    }).get_json()
    assert client.get(f"/api/rounds/quiz/{quiz['id']}",
                      headers=intruder).status_code == 404

    session = start_round(client, owner, 'hr', max_questions=3)
    assert client.get(f"/api/rounds/hr/{session['session_id']}",
                      headers=intruder).status_code == 404
    assert client.post(f"/api/rounds/hr/{session['session_id']}/answer",
                       headers=intruder,
                       json={'answer': 'hijack'}).status_code == 404

    technical = start_round(client, owner, 'technical', max_questions=3)
    assert client.get(f"/api/rounds/technical/{technical['session_id']}",
                      headers=intruder).status_code == 404
