from app import app, db
from models import InterviewSession
from datetime import datetime, timedelta
import json
import random

def populate_demo_data():
    with app.app_context():
        # Find sessions that are not completed
        sessions = InterviewSession.query.filter_by(completed_at=None).all()
        
        if not sessions:
            print("No sessions found to complete.")
            return

        print(f"Completing {len(sessions)} sessions for demo purposes...")
        
        for i, s in enumerate(sessions):
            # Complete them with dummy data so they show up in Analytics
            s.completed_at = datetime.utcnow() - timedelta(days=len(sessions)-i)
            s.performance_score = round(random.uniform(6.5, 9.2), 1)
            s.performance_class = "Strong" if s.performance_score >= 8 else "Average"
            s.feedback = "Excellent technical depth shown in this demo session."
            s.weak_areas = json.dumps(["Advanced Scaling", "Concurrency"] if i % 2 == 0 else ["Unit Testing"])
            s.strong_areas = json.dumps(["Problem Solving", "Syntax"] if i % 2 == 0 else ["Architecture"])
            
        db.session.commit()
        print("Data population complete. Refresh your Analytics page!")

if __name__ == "__main__":
    populate_demo_data()
