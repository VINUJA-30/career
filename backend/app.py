import os
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, ResumeData, InterviewSession, QuestionLog, ensure_schema
from datetime import datetime
import json

load_dotenv()

import sidekick

FRONTEND_DIST = os.environ.get('FRONTEND_DIST') or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'frontend', 'dist')
# static_url_path must NOT be '' : that registers a catch-all /<path:filename> static
# route which shadows SPA deep links (/sidekick, /quizzes, ...) and answers them with 404.
# All frontend files are served by serve_frontend() below, which falls back to index.html.
app = Flask(__name__, static_folder=FRONTEND_DIST, static_url_path='/__static')

# Production CORS
allowed_origin = os.environ.get('ALLOWED_ORIGIN', '*')
CORS(app, resources={r"/api/*": {"origins": allowed_origin}})

# Database Configuration
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL') or \
    'sqlite:///' + os.path.join(basedir, 'instance', 'career_connect.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'default-dev-key')
jwt = JWTManager(app)

db.init_app(app)

with app.app_context():
    db.create_all()
    # Additive migration for the four-round upgrade (ALTER TABLE ADD COLUMN only).
    ensure_schema()

# Sidekick (Vlinder Track 2): memory, plans, adaptive quizzes, sessions
from sidekick_api import bp as sidekick_bp  # noqa: E402  (needs db/models ready)

app.register_blueprint(sidekick_bp)

# Four interview rounds: assessment, coding, technical, HR
from rounds_api import bp as rounds_bp  # noqa: E402  (needs db/models ready)

app.register_blueprint(rounds_bp)

@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({"status": "ok"})

# 1. Authentication
@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.json
    if not data or not data.get('email') or not data.get('password') or not data.get('name'):
        return jsonify({"message": "Missing required fields"}), 400

    if User.query.filter_by(email=data.get('email')).first():
        return jsonify({"message": "User already exists"}), 400
    
    hashed_pw = generate_password_hash(data.get('password'))
    new_user = User(
        name=data.get('name'),
        email=data.get('email'),
        password_hash=hashed_pw
    )
    db.session.add(new_user)
    db.session.commit()
    
    access_token = create_access_token(identity=str(new_user.id))
    return jsonify({"message": "User registered successfully", "access_token": access_token, "user_id": new_user.id, "name": new_user.name})

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({"message": "Missing credentials"}), 400

    user = User.query.filter_by(email=data.get('email')).first()
    if user and check_password_hash(user.password_hash, data.get('password')):
        access_token = create_access_token(identity=str(user.id))
        return jsonify({"message": "Login successful", "access_token": access_token, "user_id": user.id, "name": user.name})
    return jsonify({"message": "Invalid credentials"}), 401

try:  # pypdf is the maintained successor of PyPDF2
    import pypdf as PdfLib
    _PDF_LIB_NAME = 'pypdf'
except ImportError:  # pragma: no cover - fallback for older environments
    import PyPDF2 as PdfLib
    _PDF_LIB_NAME = 'PyPDF2'

# 2. Resume Upload
@app.route('/api/resume/upload', methods=['POST'])
@jwt_required()
def upload_resume():
    if 'file' not in request.files:
        return jsonify({"message": "No file part"}), 400
    file = request.files['file']
    user_id = get_jwt_identity()
    
    text = ""
    try:
        reader = PdfLib.PdfReader(file)
        for page in reader.pages:
            text += page.extract_text() + "\n"
    except Exception as e:
        return jsonify({"message": "Failed to read PDF"}), 400
        
    try:
        parsed_data = parse_resume(text, 'en')
    except Exception as e:
        parsed_data = {
            "skills": ["General IT"],
            "experience_level": "Beginner",
            "domain": "Unknown"
        }
    
    resume = ResumeData(
        user_id=user_id,
        skills=json.dumps(parsed_data.get('skills', [])),
        experience_level=parsed_data.get('experience_level', 'Beginner'),
        domain=parsed_data.get('domain', 'Unknown'),
        parsed_text=text
    )
    db.session.add(resume)
    db.session.commit()
    
    return jsonify({"message": "Resume processed", "data": parsed_data})

from agents import parse_resume, generate_question, evaluate_answer, summarize_session
import subprocess
import tempfile
import time

# 3. AI Interview Endpoints
@app.route('/api/interview/start', methods=['POST'])
@jwt_required()
def start_interview():
    data = request.json
    user_id = get_jwt_identity()

    # The Quiz round is an objective MCQ assessment. It must never be created as
    # an interview session, because interview sessions are scored per answer by
    # the AI evaluator (explanation-length feedback), which is wrong for MCQs.
    if (data.get('type') or '').strip().lower() == 'quiz':
        return jsonify({
            "message": "The Quiz round is an objective MCQ assessment and is not run by the interview engine.",
            "use": "/api/rounds/quiz/start"
        }), 400

    session = InterviewSession(
        user_id=user_id,
        interview_type=data.get('type'),
        interview_mode=data.get('mode', 'resume'),
        domain=data.get('domain'),
        difficulty=data.get('difficulty'),
        language_preference=data.get('language', 'en')
    )
    db.session.add(session)
    db.session.commit()
    return jsonify({"session_id": session.id})

@app.route('/api/interview/question', methods=['GET'])
@jwt_required()
def get_question():
    session_id = request.args.get('session_id')
    session = InterviewSession.query.get(session_id)
    if not session or str(session.user_id) != str(get_jwt_identity()):
        return jsonify({"message": "Session not found"}), 404

    # Adaptive focus: previous weak topics steer the interviewer's questions
    focus_topics = sidekick.interview_focus_topics(int(session.user_id), limit=3)

    # Get user skills if resume mode
    skills = []
    if session.interview_mode == 'resume':
        resume = ResumeData.query.filter_by(user_id=session.user_id).first()
        skills = json.loads(resume.skills) if resume and resume.skills else ["General IT"]

    for item in focus_topics:
        if isinstance(item, dict):
            topic = item.get('topic') or item.get('name')
            subject = item.get('subject')
            if topic:
                skills.append("%s (%s) - weak area from previous attempts" % (topic, subject or 'practice'))
        elif item:
            skills.append(str(item))

    # Get previous questions
    logs = QuestionLog.query.filter_by(session_id=session_id).all()
    prev_questions = [l.question_text for l in logs]
    
    try:
        new_q = generate_question(
            session.interview_type, 
            prev_questions, 
            skills, 
            session.language_preference,
            domain=session.domain,
            difficulty=session.difficulty
        )
        return jsonify({
            "question": new_q, 
            "type": "code" if session.interview_type == "Coding" else "text",
            "interview_type": session.interview_type,
            "question_number": len(prev_questions) + 1
        })
    except Exception as e:
        return jsonify({"message": str(e)}), 500

@app.route('/api/interview/answer', methods=['POST'])
@jwt_required()
def submit_answer():
    data = request.json
    session_id = data.get('session_id')
    question = data.get('question')
    answer = data.get('answer')
    response_time = data.get('response_time', 0)
    
    session = InterviewSession.query.get(session_id)
    if not session or str(session.user_id) != str(get_jwt_identity()):
        return jsonify({"message": "Session not found"}), 404

    # Guard: quiz answers are graded objectively when the whole quiz is submitted.
    # Per-answer AI evaluation (and its explanation-length feedback) is only valid
    # for the Technical and HR rounds.
    if (session.interview_type or '').strip().lower() == 'quiz':
        return jsonify({
            "message": "Quiz answers are graded objectively when the quiz is submitted, not per answer.",
            "use": "/api/rounds/quiz/<id>/submit"
        }), 400

    try:
        eval_result = evaluate_answer(question, answer, session.interview_type, session.language_preference)
        
        log = QuestionLog(
            session_id=session_id,
            question_text=question,
            user_answer=answer,
            evaluation_score=eval_result.get('score'),
            feedback=eval_result.get('feedback'),
            response_time_seconds=response_time
        )
        db.session.add(log)
        db.session.commit()
        
        return jsonify({"feedback": eval_result.get('feedback'), "score": eval_result.get('score')})
    except Exception as e:
        return jsonify({"message": str(e)}), 500

@app.route('/api/interview/execute', methods=['POST'])
@jwt_required()
def execute_code():
    data = request.json
    code = data.get('code')
    lang = data.get('language')
    
    if not code:
        return jsonify({"output": "No code provided", "error": True}), 400
        
    try:
        if lang == 'python':
            with tempfile.NamedTemporaryFile(suffix=".py", delete=False) as f:
                f.write(code.encode('utf-8'))
                temp_name = f.name
                
            start_time = time.time()
            process = subprocess.run(['python', temp_name], capture_output=True, text=True, timeout=5)
            os.remove(temp_name)
            
            output = process.stdout if process.returncode == 0 else process.stderr
            return jsonify({"output": output, "error": process.returncode != 0, "execution_time": time.time() - start_time})
        else:
            return jsonify({"output": f"Language {lang} not supported yet", "error": True})
    except Exception as e:
        return jsonify({"output": str(e), "error": True})

@app.route('/api/interview/complete', methods=['POST'])
@jwt_required()
def complete_interview():
    data = request.json
    session_id = data.get('session_id')
    session = InterviewSession.query.get(session_id)
    if not session or str(session.user_id) != str(get_jwt_identity()):
        return jsonify({"message": "Session not found"}), 404

    logs = QuestionLog.query.filter_by(session_id=session_id).all()
    qa_pairs = [{"question": l.question_text, "answer": l.user_answer, "score": l.evaluation_score} for l in logs]
    
    analysis = summarize_session(qa_pairs, session.interview_type, session.language_preference)
    
    session.completed_at = datetime.utcnow()
    session.performance_class = analysis.get('performance_class')
    session.feedback = analysis.get('feedback')
    session.weak_areas = json.dumps(analysis.get('weak_areas', []))
    session.strong_areas = json.dumps(analysis.get('strong_areas', []))
    session.performance_score = sum([l.evaluation_score for l in logs]) / len(logs) if logs else 0
    
    db.session.commit()
    return jsonify({"message": "Session finalized", "report_id": session.id})

# 4. Analytics & Reports
@app.route('/api/analytics/summary', methods=['GET'])
@jwt_required()
def get_analytics():
    user_id = get_jwt_identity()
    sessions = InterviewSession.query.filter_by(user_id=user_id).filter(InterviewSession.completed_at != None).all()
    
    if not sessions:
        return jsonify({
            "total_interviews": 0,
            "latest_score": 0,
            "weak_areas": [],
            "strong_areas": [],
            "score_trend": []
        })
    
    latest = sessions[-1]
    
    # Aggregate weak/strong areas
    all_weak = []
    all_strong = []
    for s in sessions:
        all_weak.extend(json.loads(s.weak_areas or '[]'))
        all_strong.extend(json.loads(s.strong_areas or '[]'))
        
    return jsonify({
        "total_interviews": len(sessions),
        "latest_score": latest.performance_score,
        "weak_areas": list(set(all_weak))[:5],
        "strong_areas": list(set(all_strong))[:5],
        "score_trend": [{"date": s.completed_at.strftime('%Y-%m-%d'), "score": s.performance_score} for s in sessions[-10:]]
    })

@app.route('/api/reports/history', methods=['GET'])
@jwt_required()
def get_history():
    user_id = get_jwt_identity()
    sessions = InterviewSession.query.filter_by(user_id=user_id).order_by(InterviewSession.started_at.desc()).all()
    return jsonify([{
        "id": s.id,
        "type": s.interview_type,
        "mode": s.interview_mode,
        "date": s.started_at.strftime('%Y-%m-%d %H:%M'),
        "score": s.performance_score,
        "status": "Completed" if s.completed_at else "In Progress"
    } for s in sessions])

@app.route('/api/reports/<int:session_id>', methods=['GET'])
@jwt_required()
def get_report(session_id):
    session = InterviewSession.query.get(session_id)
    if not session or str(session.user_id) != str(get_jwt_identity()):
        return jsonify({"message": "Report not found"}), 404
        
    logs = QuestionLog.query.filter_by(session_id=session_id).all()
    
    return jsonify({
        "id": session.id,
        "type": session.interview_type,
        "mode": session.interview_mode,
        "domain": session.domain,
        "difficulty": session.difficulty,
        "performance_class": session.performance_class or "Average",
        "feedback": session.feedback or "No feedback available.",
        "total_score": session.performance_score or 0,
        "weak_areas": json.loads(session.weak_areas or '[]'),
        "strong_areas": json.loads(session.strong_areas or '[]'),
        "questions": [{
            "question": l.question_text,
            "answer": l.user_answer,
            "score": l.evaluation_score or 0,
            "feedback": l.feedback or "No specific feedback."
        } for l in logs]
    })

@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_frontend(path):
    """Serve the built React app so one container hosts UI + API."""
    if path.startswith('api/') or path == 'health':
        return jsonify({"message": "Not found"}), 404
    root = app.static_folder or ''
    if path and os.path.isfile(os.path.join(root, path)):
        return send_from_directory(root, path)
    index = os.path.join(root, 'index.html')
    if os.path.isfile(index):
        return send_from_directory(root, 'index.html')
    return jsonify({
        "message": "Career Connect API is running. Build the frontend to serve the UI.",
        "health": "/health",
    })


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
