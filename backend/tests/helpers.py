"""Small helpers shared by the Sidekick acceptance tests."""

import json

from app import app
from models import QuizQuestion


def register(client, email='learner@example.com', password='Passw0rd!23', name='Learner'):
    response = client.post('/api/auth/register',
                           json={'name': name, 'email': email, 'password': password})
    assert response.status_code in (200, 201), response.get_data(as_text=True)
    token = response.get_json().get('access_token')
    assert token, response.get_json()
    return {'Authorization': f'Bearer {token}'}


def chat(client, headers, message, session_id=None):
    payload = {'message': message}
    if session_id:
        payload['session_id'] = session_id
    response = client.post('/api/sidekick/chat', headers=headers, json=payload)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


def complete_profile_via_chat(client, headers):
    """Answer every slot the Sidekick asks for and return the final turn."""
    answers = [
        'I want to prepare for a Python developer interview.',
        'Fresher',
        'Python',
        '30 minutes daily',
        'hands-on practice',
    ]
    session_id = None
    turn = None
    for answer in answers:
        turn = chat(client, headers, answer, session_id=session_id)
        session_id = turn['session_id']
    return turn


def create_quiz(client, headers, **payload):
    response = client.post('/api/sidekick/quiz', headers=headers, json=payload)
    assert response.status_code in (200, 201), response.get_data(as_text=True)
    body = response.get_json()
    assert 'quiz' in body, body
    return body['quiz']


def quiz_questions(quiz_id):
    with app.app_context():
        rows = (QuizQuestion.query.filter_by(quiz_id=quiz_id)
                .order_by(QuizQuestion.order_index).all())
        return [{
            'id': row.id,
            'topic': row.topic,
            'difficulty': row.difficulty,
            'correct_index': row.correct_index,
            'options': json.loads(row.options),
            'question': row.question_text,
        } for row in rows]


def answers_for(quiz_id, wrong_topics=()):
    """Return {question_id: index}; questions in ``wrong_topics`` are answered wrongly."""
    wrong_topics = set(wrong_topics)
    answers = {}
    for question in quiz_questions(quiz_id):
        correct = question['correct_index']
        if question['topic'] in wrong_topics:
            answers[str(question['id'])] = (correct + 1) % len(question['options'])
        else:
            answers[str(question['id'])] = correct
    return answers


def submit_quiz(client, headers, quiz_id, wrong_topics=(), time_taken=90):
    response = client.post(f'/api/sidekick/quiz/{quiz_id}/submit', headers=headers,
                           json={'answers': answers_for(quiz_id, wrong_topics),
                                 'time_taken': time_taken})
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


def topics_with_evidence(quiz_id, minimum=2):
    counts = {}
    for question in quiz_questions(quiz_id):
        counts[question['topic']] = counts.get(question['topic'], 0) + 1
    return [topic for topic, count in counts.items() if count >= minimum]
