import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
import joblib
import os

def create_mock_data(n_samples=500):
    np.random.seed(42)
    # Features:
    # 1. average_score (0.0 to 10.0)
    # 2. consistency_score (0.0 to 1.0)
    # 3. average_response_time (seconds, 5.0 to 120.0)
    
    avg_score = np.random.uniform(2.0, 10.0, n_samples)
    consistency = np.random.uniform(0.3, 1.0, n_samples)
    avg_time = np.random.uniform(5.0, 60.0, n_samples)
    
    labels = []
    for i in range(n_samples):
        score = avg_score[i]
        cons = consistency[i]
        time = avg_time[i]
        
        # Heuristics for mock labels
        if score > 8.0 and cons > 0.7 and time < 40:
            labels.append('Strong')
        elif score < 5.0 or (score < 6.0 and cons < 0.5):
            labels.append('Weak')
        else:
            labels.append('Average')
            
    df = pd.DataFrame({
        'average_score': avg_score,
        'consistency_score': consistency,
        'average_response_time': avg_time,
        'performance_class': labels
    })
    
    return df

def train_and_save_model():
    print("Generating mock data...")
    df = create_mock_data()
    
    X = df[['average_score', 'consistency_score', 'average_response_time']]
    y = df['performance_class']
    
    print("Training model...")
    clf = RandomForestClassifier(n_estimators=100, random_state=42)
    clf.fit(X, y)
    
    model_path = os.path.join(os.path.dirname(__file__), 'performance_model.pkl')
    joblib.dump(clf, model_path)
    print(f"Model saved to {model_path}")

if __name__ == '__main__':
    train_and_save_model()
