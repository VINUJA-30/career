import sqlite3
import os

db_path = 'backend/instance/career_connect.db'

if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Add columns to interview_session if they don't exist
    columns_to_add = [
        ('interview_mode', "TEXT DEFAULT 'resume'"),
        ('domain', 'TEXT'),
        ('difficulty', 'TEXT'),
        ('weak_areas', 'TEXT'),
        ('strong_areas', 'TEXT')
    ]
    
    for col_name, col_type in columns_to_add:
        try:
            cursor.execute(f"ALTER TABLE interview_session ADD COLUMN {col_name} {col_type}")
            print(f"Added column {col_name}")
        except sqlite3.OperationalError:
            print(f"Column {col_name} already exists")
            
    conn.commit()
    conn.close()
    print("Database migration complete.")
else:
    print("Database not found at", db_path)
