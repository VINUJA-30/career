"""Objective MCQ assessment engine (Round 1 - quiz / aptitude).

Quiz questions are objective multiple-choice items: exactly one option is
correct and every question carries exactly one mark. This module is a pure
grader - no AI call, no interview rubric, no explanation-length heuristic and
no partial credit. The verdict for each question is a direct comparison
between the submitted option index and the correct index stored with the
question.

Round separation (do not mix these evaluators):

* Round 1 quiz  -> ``assessment.grade`` (objective MCQ, 1 mark per question)
* Round 2 coding -> ``coding.judge`` (real sandboxed execution, test cases)
* Round 3 technical / Round 4 HR -> ``interviews`` (AI rubric evaluation)

The technical-interview evaluator must never be used for MCQ quizzes or
coding submissions.
"""

import json

MARKS_PER_QUESTION = 1
EVALUATION = 'objective_mcq'

STATUS_CORRECT = 'correct'
STATUS_INCORRECT = 'incorrect'
STATUS_UNANSWERED = 'unanswered'


def _loads(raw, default):
    if raw is None:
        return default
    if isinstance(raw, (list, tuple)):
        return list(raw)
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return default
    return value if isinstance(value, list) else default


def _field(item, name, default=None):
    """Read a field from a SQLAlchemy row or a plain dict."""
    if isinstance(item, dict):
        return item.get(name, default)
    return getattr(item, name, default)


def _normalise_index(raw, option_count):
    """Return a valid option index or None when the answer is blank/invalid."""
    if raw is None or raw == '':
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    if option_count and not 0 <= value < option_count:
        return None
    return value


def grade(questions, answers):
    """Grade an MCQ attempt objectively.

    ``questions`` is an iterable of quiz question rows (or dicts with the same
    keys: ``id``, ``question_text``, ``options``, ``correct_index``, ``topic``,
    ``difficulty``, ``explanation``). ``answers`` maps question id (as string
    or int) to the selected option index.

    Score is the number of correct answers - never a weighted or fractional
    value - and accuracy is ``correct / total``. Unanswered and incorrect
    questions both earn zero marks.
    """
    answers = answers if isinstance(answers, dict) else {}
    review = []
    topic_stats = {}
    difficulty_stats = {}
    correct_count = 0
    unanswered_count = 0

    for order, question in enumerate(questions, start=1):
        options = _loads(_field(question, 'options'), [])
        correct_index = _field(question, 'correct_index')
        try:
            correct_index = int(correct_index)
        except (TypeError, ValueError):
            correct_index = None

        question_id = _field(question, 'id')
        raw = answers.get(str(question_id), answers.get(question_id))
        selected_index = _normalise_index(raw, len(options))
        if selected_index is None:
            status = STATUS_UNANSWERED
            unanswered_count += 1
        elif selected_index == correct_index:
            status = STATUS_CORRECT
            correct_count += 1
        else:
            status = STATUS_INCORRECT

        marks = MARKS_PER_QUESTION if status == STATUS_CORRECT else 0
        topic = _field(question, 'topic') or 'General'
        difficulty = _field(question, 'difficulty') or 'beginner'

        review.append({
            'question_id': question_id,
            'order': order,
            'question': _field(question, 'question_text') or _field(question, 'question'),
            'topic': topic,
            'difficulty': difficulty,
            'options': options,
            'selected_index': selected_index,
            'correct_index': correct_index,
            'is_correct': status == STATUS_CORRECT,
            'status': status,
            'marks_awarded': marks,
            'marks_available': MARKS_PER_QUESTION,
            'explanation': _field(question, 'explanation'),
        })

        topic_stats.setdefault(topic, {'total': 0, 'correct': 0})
        topic_stats[topic]['total'] += 1
        difficulty_stats.setdefault(difficulty, {'total': 0, 'correct': 0})
        difficulty_stats[difficulty]['total'] += 1
        if status == STATUS_CORRECT:
            topic_stats[topic]['correct'] += 1
            difficulty_stats[difficulty]['correct'] += 1

    total = len(review)
    incorrect_count = total - correct_count - unanswered_count
    accuracy = round(correct_count / total, 4) if total else 0.0

    return {
        'evaluation': EVALUATION,
        'marks_per_question': MARKS_PER_QUESTION,
        'total_questions': total,
        'correct_count': correct_count,
        'incorrect_count': incorrect_count,
        'unanswered_count': unanswered_count,
        'score': correct_count,
        'max_score': total,
        'accuracy': accuracy,
        'accuracy_pct': round(accuracy * 100, 1),
        'topic_stats': topic_stats,
        'difficulty_stats': difficulty_stats,
        'review': review,
    }


def format_marks(result):
    """Human readable marks label, e.g. ``8/10``."""
    return '%s/%s' % (result.get('score', 0), result.get('max_score', 0))
