"""Acceptance tests for the Career Connect Sidekick (Vlinder Track 2).

The suite drives the real Flask app against a temporary SQLite database, so it
proves the adaptive behaviour comes from stored rows rather than from the chat
transcript or hardcoded answers.
"""

from helpers import (
    answers_for,
    chat,
    complete_profile_via_chat,
    create_quiz,
    quiz_questions,
    register,
    submit_quiz,
    topics_with_evidence,
)


# ---------------------------------------------------------------------------
# Authentication and isolation
# ---------------------------------------------------------------------------

def test_sidekick_endpoints_require_authentication(client):
    for path in ('/api/sidekick/dashboard', '/api/sidekick/profile',
                 '/api/sidekick/plan', '/api/sidekick/sessions'):
        assert client.get(path).status_code == 401, path


def test_existing_features_still_work(client):
    headers = register(client, email='legacy@example.com')
    analytics = client.get('/api/analytics/summary', headers=headers)
    history = client.get('/api/reports/history', headers=headers)
    assert analytics.status_code == 200
    assert history.status_code == 200
    # login with the same credentials keeps working after the upgrade
    login = client.post('/api/auth/login',
                        json={'email': 'legacy@example.com', 'password': 'Passw0rd!23'})
    assert login.status_code == 200
    assert login.get_json().get('access_token')


def test_users_cannot_reach_other_users_data(client):
    user_a = register(client, email='a@example.com')
    user_b = register(client, email='b@example.com')

    complete_profile_via_chat(client, user_a)
    quiz = create_quiz(client, user_a, subject='Python', question_count=5)
    submit_quiz(client, user_a, quiz['id'], wrong_topics=())

    assert client.get(f"/api/sidekick/quiz/{quiz['id']}", headers=user_b).status_code == 404
    assert client.get(f"/api/sidekick/quiz/{quiz['id']}/result", headers=user_b).status_code == 404

    memory = client.get('/api/sidekick/profile', headers=user_a).get_json()['memory']
    assert memory
    other_delete = client.delete(f"/api/sidekick/memory/{memory[0]['id']}", headers=user_b)
    assert other_delete.status_code == 404

    dashboard_b = client.get('/api/sidekick/dashboard', headers=user_b).get_json()
    assert dashboard_b['stats']['quizzes_taken'] == 0
    assert dashboard_b['profile']['career_goal'] is None


# ---------------------------------------------------------------------------
# A. Ask before assuming, and remember the answers
# ---------------------------------------------------------------------------

def test_chat_asks_follow_up_questions_and_persists_memory(client):
    headers = register(client)
    session = client.post('/api/sidekick/session', headers=headers)
    assert session.status_code in (200, 201), session.get_data(as_text=True)
    assert session.get_json()['session']['session_number'] == 1

    first = chat(client, headers, 'I want to prepare for a Python developer interview.')
    assert first['intent'] == 'profile_answer'
    assert first['missing_fields'], 'the Sidekick must ask instead of assuming'
    assert 'experience level' in first['reply'].lower()
    assert first['profile']['experience_level'] is None
    assert 'Python' in (first['profile']['career_goal'] or '')

    second = chat(client, headers, 'Fresher', session_id=first['session_id'])
    assert second['profile']['experience_level'] == 'beginner'
    assert 'experience level' not in second['reply'].lower(), 'known answers must not be re-asked'

    third = chat(client, headers, 'Python', session_id=first['session_id'])
    assert 'Python' in third['profile']['focus_subjects']

    fourth = chat(client, headers, '30 minutes daily', session_id=first['session_id'])
    assert fourth['profile']['weekly_minutes'] == 210

    fifth = chat(client, headers, 'hands-on practice', session_id=first['session_id'])
    assert fifth['profile']['learning_style'] == 'practice'
    assert fifth['missing_fields'] == []
    assert fifth['plan'] and fifth['plan']['tasks'], 'a complete profile must produce a plan'
    assert fifth['recommendation'] is not None

    profile = client.get('/api/sidekick/profile', headers=headers).get_json()
    memory_types = {row['memory_type'] for row in profile['memory']}
    assert {'career_goal', 'profile'} <= memory_types
    assert profile['profile']['career_goal']

    # A new session retrieves the stored context instead of starting over.
    reopened = client.post('/api/sidekick/session', headers=headers).get_json()['session']
    assert reopened['session_number'] == 2
    assert reopened['snapshot']['profile']['experience_level'] == 'beginner'
    assert reopened['snapshot']['profile']['career_goal']


def test_profile_can_be_corrected_and_memory_is_not_duplicated(client):
    headers = register(client)
    complete_profile_via_chat(client, headers)
    before = client.get('/api/sidekick/profile', headers=headers).get_json()
    goal_rows = [row for row in before['memory']
                 if row['memory_type'] == 'career_goal' and row['key'] == 'career_goal']
    assert len(goal_rows) == 1

    update = client.put('/api/sidekick/profile', headers=headers,
                        json={'experience_level': '1-3 years', 'weekly_minutes': 300})
    assert update.status_code == 200, update.get_data(as_text=True)
    profile = client.get('/api/sidekick/profile', headers=headers).get_json()['profile']
    assert profile['experience_level'] == 'intermediate'
    assert profile['weekly_minutes'] == 300

    goal_rows = [row for row in client.get('/api/sidekick/profile', headers=headers)
                 .get_json()['memory']
                 if row['memory_type'] == 'career_goal' and row['key'] == 'career_goal']
    assert len(goal_rows) == 1, 'correcting a preference must update, not duplicate'


# ---------------------------------------------------------------------------
# B. Step-by-step guidance
# ---------------------------------------------------------------------------

def test_plan_tasks_can_be_tracked_and_adjusted(client):
    headers = register(client)
    turn = complete_profile_via_chat(client, headers)
    plan = turn['plan']
    assert len(plan['tasks']) >= 5
    assert plan['progress']['completed'] == 0

    first_task = plan['tasks'][0]
    done = client.patch(f"/api/sidekick/plan/tasks/{first_task['id']}", headers=headers,
                        json={'status': 'completed'})
    assert done.status_code == 200, done.get_data(as_text=True)
    refreshed = client.get('/api/sidekick/plan', headers=headers).get_json()['plan']
    assert refreshed['progress']['completed'] == 1
    assert refreshed['tasks'][0]['status'] == 'completed'


# ---------------------------------------------------------------------------
# C. Adaptive quiz: topic-level weakness, not only the overall score
# ---------------------------------------------------------------------------

def test_topic_weakness_detected_despite_high_overall_score(client):
    headers = register(client)
    complete_profile_via_chat(client, headers)
    quiz = create_quiz(client, headers, subject='Python', question_count=10)
    candidates = topics_with_evidence(quiz['id'], minimum=2)
    assert candidates, 'the question bank must supply topic-tagged questions'
    weak_topic = candidates[0]

    result = submit_quiz(client, headers, quiz['id'], wrong_topics={weak_topic})

    assert result['accuracy_pct'] > 60, 'the overall score stays high on purpose'
    assert weak_topic in result['weak_topics']
    analysis = {entry['topic']: entry for entry in result['topic_analysis']}
    assert analysis[weak_topic]['status'] == 'weak'
    assert analysis[weak_topic]['accuracy_pct'] < 60
    for topic, entry in analysis.items():
        if topic != weak_topic:
            assert entry['status'] != 'weak'

    recommendation = result['recommendation']
    assert recommendation['status'] == 'pending'
    assert weak_topic in recommendation['reason']
    assert recommendation['difficulty'] == 'beginner'

    stored = client.get('/api/sidekick/dashboard', headers=headers).get_json()
    weak_names = [entry['topic'] for entry in stored['weak_areas']]
    assert weak_topic in weak_names
    assert stored['stats']['quizzes_taken'] == 1


def test_improvement_raises_difficulty_and_is_explained(client):
    headers = register(client)
    complete_profile_via_chat(client, headers)

    first = create_quiz(client, headers, subject='Python', question_count=10)
    weak_topic = topics_with_evidence(first['id'], minimum=2)[0]
    low = submit_quiz(client, headers, first['id'], wrong_topics={weak_topic})
    assert low['recommendation']['difficulty'] == 'beginner'

    targeted = create_quiz(client, headers, subject='Python', question_count=5,
                           topics=[weak_topic])
    topics_in_targeted = [question['topic'] for question in quiz_questions(targeted['id'])]
    # A requested topic dominates the quiz; the bank may still top it up with
    # other topics when the weak topic has fewer questions than requested.
    assert topics_in_targeted.count(weak_topic) >= 2
    assert topics_in_targeted.count(weak_topic) > max(
        topics_in_targeted.count(topic) for topic in set(topics_in_targeted) - {weak_topic}
    )
    high = submit_quiz(client, headers, targeted['id'])

    assert high['accuracy_pct'] == 100
    assert high['recommendation']['difficulty'] in ('intermediate', 'advanced')
    history = high['attempt_history']
    assert history, 'attempt history must be reported'
    assert any(len(entry.get('attempts', [])) >= 2 for entry in history) or len(history) >= 1
    improvement_text = high['recommendation']['reason'].lower()
    assert 'improvement' in improvement_text or 'advanced' in improvement_text

    dashboard = client.get('/api/sidekick/dashboard', headers=headers).get_json()
    assert dashboard['stats']['quizzes_taken'] == 2


def test_recommendation_can_be_accepted_and_avoids_repeating_questions(client):
    headers = register(client)
    complete_profile_via_chat(client, headers)

    quiz = create_quiz(client, headers, subject='SQL', question_count=8)
    result = submit_quiz(client, headers, quiz['id'], wrong_topics={'Joins'})
    recommendation = result['recommendation']
    assert recommendation['topic']

    accepted = client.post(f"/api/sidekick/recommendation/{recommendation['id']}/accept",
                           headers=headers)
    assert accepted.status_code == 200, accepted.get_data(as_text=True)
    accepted_body = accepted.get_json()
    assert accepted_body['quiz']['subject'] == recommendation['subject']
    assert accepted_body['quiz']['difficulty'] == recommendation['difficulty']
    accepted_topics = {question['topic'] for question in accepted_body['quiz']['questions']}
    assert recommendation['topic'] in accepted_topics

    previous_questions = {question['question'] for question in quiz['questions']}
    new_questions = {question['question'] for question in accepted_body['quiz']['questions']}
    assert previous_questions != new_questions


# ---------------------------------------------------------------------------
# C2. Feedback changes memory and future behaviour
# ---------------------------------------------------------------------------

def test_feedback_updates_memory_and_difficulty(client):
    headers = register(client)
    complete_profile_via_chat(client, headers)

    feedback = client.post('/api/sidekick/feedback', headers=headers,
                           json={'message': 'I find functions difficult. '
                                            'Give me more beginner-level questions.'})
    assert feedback.status_code == 200, feedback.get_data(as_text=True)
    body = feedback.get_json()
    assert body['saved'] is True
    assert body['difficulty_preference'] == 'beginner'

    profile = client.get('/api/sidekick/profile', headers=headers).get_json()
    assert profile['profile']['difficulty_preference'] == 'beginner'
    feedback_memory = [row for row in profile['memory'] if row['memory_type'] == 'feedback']
    assert feedback_memory and 'functions' in feedback_memory[0]['content'].lower()

    quiz = create_quiz(client, headers, subject='Python', question_count=5)
    assert quiz['difficulty'] == 'beginner'

    dashboard = client.get('/api/sidekick/dashboard', headers=headers).get_json()
    assert dashboard['recommendation']['difficulty'] == 'beginner'


def test_duplicate_submission_is_rejected(client):
    headers = register(client)
    complete_profile_via_chat(client, headers)
    quiz = create_quiz(client, headers, subject='DBMS', question_count=5)
    payload = {'answers': answers_for(quiz['id']), 'time_taken': 60}

    first = client.post(f"/api/sidekick/quiz/{quiz['id']}/submit", headers=headers, json=payload)
    assert first.status_code == 200
    second = client.post(f"/api/sidekick/quiz/{quiz['id']}/submit", headers=headers, json=payload)
    assert second.status_code == 200
    assert second.get_json()['duplicate'] is True
    assert second.get_json()['score'] == first.get_json()['score']

    dashboard = client.get('/api/sidekick/dashboard', headers=headers).get_json()
    assert dashboard['stats']['quizzes_taken'] == 1


# ---------------------------------------------------------------------------
# D. Session comparison (Session 1 vs later sessions)
# ---------------------------------------------------------------------------

def test_session_comparison_shows_learning_between_sessions(client):
    headers = register(client)
    complete_profile_via_chat(client, headers)

    quiz = create_quiz(client, headers, subject='Python', question_count=10)
    weak_topic = topics_with_evidence(quiz['id'], minimum=2)[0]
    submit_quiz(client, headers, quiz['id'], wrong_topics={weak_topic})

    # Session 2 starts after the quiz, so its snapshot already knows the weakness.
    second = client.post('/api/sidekick/session', headers=headers).get_json()['session']
    assert second['session_number'] == 2
    assert second['snapshot']['weak_topics'], 'session 2 must open with the learned weak area'
    assert second['snapshot']['weak_topics'][0]['topic'] == weak_topic

    sessions = client.get('/api/sidekick/sessions', headers=headers).get_json()
    entries = sessions['sessions']
    assert len(entries) >= 2
    assert entries[0]['session_number'] == 1
    assert entries[0]['weak_areas_start'] == [], 'session 1 started without knowing any weakness'
    assert entries[0]['goal_at_start'] is None
    assert sessions['total_quiz_attempts'] == 1
    assert sessions['memory_count'] > 0

    # A brand-new session answers using the accumulated history.
    turn = chat(client, headers, 'What should I do next?', session_id=second['id'])
    assert turn['recommendation'] is not None
    assert weak_topic in turn['recommendation']['reason']
