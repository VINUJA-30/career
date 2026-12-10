"""Regression tests: the Quiz round must never use interview evaluation.

The live bug was that a quiz session could be created through the interview
engine and every MCQ answer was scored by ``agents.evaluate_answer`` (the
"Mock Mode / explanation length" evaluator). These tests lock the separation:

* quiz sessions cannot be created through the interview engine,
* a quiz session can never be scored per answer by the AI evaluator,
* Technical/HR sessions keep their original AI evaluation.
"""

from app import app
from models import db, InterviewSession, User
from helpers import register

QUIZ_EMAIL = 'quiz-isolation@example.com'


def quiz_session_id_for(email):
    with app.app_context():
        user = User.query.filter_by(email=email).first()
        assert user is not None
        session = InterviewSession(user_id=user.id, interview_type='Quiz',
                                   interview_mode='general')
        db.session.add(session)
        db.session.commit()
        return session.id


def test_interview_engine_refuses_to_start_a_quiz(client):
    headers = register(client, email='quiz-isolation-start@example.com')
    response = client.post('/api/interview/start', headers=headers,
                           json={'type': 'Quiz', 'mode': 'general'})
    assert response.status_code == 400, response.get_data(as_text=True)
    body = response.get_json()
    assert body['use'] == '/api/rounds/quiz/start', body


def test_interview_engine_never_scores_quiz_answers(client):
    headers = register(client, email=QUIZ_EMAIL)
    session_id = quiz_session_id_for(QUIZ_EMAIL)

    response = client.post('/api/interview/answer', headers=headers,
                           json={'session_id': session_id,
                                 'question': 'What is the time complexity of array index access?',
                                 'answer': 'A'})
    assert response.status_code == 400, response.get_data(as_text=True)

    payload = response.get_json()
    # No subjective score and no explanation-length feedback may come back.
    assert 'score' not in payload, payload
    assert 'Mock Mode' not in str(payload)
    assert 'explanation length' not in str(payload)


def test_technical_and_hr_sessions_keep_ai_evaluation(client):
    headers = register(client, email='quiz-isolation-tech@example.com')
    for round_type in ('Technical', 'HR'):
        start = client.post('/api/interview/start', headers=headers,
                            json={'type': round_type, 'mode': 'general'})
        assert start.status_code == 200, start.get_data(as_text=True)

        answer = client.post('/api/interview/answer', headers=headers,
                             json={'session_id': start.get_json()['session_id'],
                                   'question': 'Tell me about yourself.' if round_type == 'HR'
                                   else 'Explain polymorphism.',
                                   'answer': 'I explain my background and strengths clearly.'})
        assert answer.status_code == 200, answer.get_data(as_text=True)
        body = answer.get_json()
        assert body.get('feedback'), body
        assert body.get('score') is not None, body


def test_rounds_quiz_flow_scores_objectively_without_ai_feedback(client):
    """The real Round 1 endpoint path stays objective end to end."""
    headers = register(client, email='quiz-isolation-flow@example.com')
    start = client.post('/api/rounds/quiz/start', headers=headers,
                        json={'category': 'technical', 'subject': 'Python',
                              'difficulty': 'beginner', 'count': 5, 'mode': 'general'})
    assert start.status_code in (200, 201), start.get_data(as_text=True)
    body = start.get_json()
    quiz_id = body.get('quiz_id') or body.get('session_id') or body.get('id')
    assert quiz_id, body
    questions = body['questions']
    total = len(questions)
    assert total >= 1, body
    assert all(q.get('marks') == 1 for q in questions), questions

    submit = client.post(f'/api/rounds/quiz/{quiz_id}/submit', headers=headers,
                         json={'answers': {}})
    assert submit.status_code == 200, submit.get_data(as_text=True)
    result = submit.get_json()
    assert result['score'] == 0, result
    assert result['max_score'] == total, result
    assert result['unanswered_count'] == total, result
    assert 'Mock Mode' not in str(result)


def test_eight_correct_of_ten_scores_exactly_eight_marks():
    """8 correct + 2 incorrect must be exactly 8/10 marks and 80% accuracy."""
    from assessment import format_marks, grade

    questions = [
        {
            'id': index + 1,
            'question_text': 'Question %d' % (index + 1),
            'options': ['a', 'b', 'c', 'd'],
            'correct_index': index % 4,
            'topic': 'Functions' if index < 4 else 'Loops',
            'difficulty': 'beginner',
            'explanation': 'because',
        }
        for index in range(10)
    ]
    answers = {str(question['id']): question['correct_index'] for question in questions[:8]}
    answers[str(questions[8]['id'])] = (questions[8]['correct_index'] + 1) % 4
    answers[str(questions[9]['id'])] = (questions[9]['correct_index'] + 2) % 4

    result = grade(questions, answers)

    assert result['score'] == 8, result
    assert result['max_score'] == 10, result
    assert result['correct_count'] == 8, result
    assert result['incorrect_count'] == 2, result
    assert result['unanswered_count'] == 0, result
    assert result['accuracy'] == 0.8, result
    assert result['accuracy_pct'] == 80.0, result
    assert format_marks(result) == '8/10', result
    assert result['evaluation'] == 'objective_mcq', result
    assert 'Mock Mode' not in str(result)
