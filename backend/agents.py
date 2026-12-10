import os
import json
from openai import OpenAI
import google.generativeai as genai
from groq import Groq

# Status flags and clients
OPENAI_KEY = os.environ.get("OPENAI_API_KEY")
GEMINI_KEY = os.environ.get("GOOGLE_API_KEY")
GROQ_KEY = os.environ.get("GROQ_API_KEY")

# Initialize Clients
groq_client = Groq(api_key=GROQ_KEY) if GROQ_KEY and "your_" not in GROQ_KEY else None
openai_client = OpenAI(api_key=OPENAI_KEY) if OPENAI_KEY and "your_" not in OPENAI_KEY else None

if GEMINI_KEY and "your_" not in GEMINI_KEY:
    try:
        genai.configure(api_key=GEMINI_KEY)
        gemini_model = genai.GenerativeModel('gemini-1.5-flash')
    except:
        gemini_model = None
else:
    gemini_model = None

def llm_available():
    """True when at least one configured provider client is ready.

    The app degrades gracefully: without any API key the deterministic,
    database-backed logic is used and the UI labels it as local mode.
    """
    return bool(groq_client or gemini_model or openai_client)


def unified_query(prompt, system_instruction, is_json=False, lang='en'):
    """
    Tries Groq -> Gemini -> OpenAI -> Mock logic.
    """
    lang_instruction = f"\nCRITICAL: Your entire output (including feedback and questions) MUST be strictly in the language: {lang}."
    if is_json:
        system_instruction += "\nIMPORTANT: Your output must be in valid JSON format."
    
    system_instruction += lang_instruction
    
    full_prompt = f"{system_instruction}\n\nTask: {prompt}\nReply strictly in language code: {lang}"
    if is_json:
        full_prompt += "\nRespond only with a raw JSON object."

    # 1. Try Groq (PRIORITY #1 - Optimized for speed)
    if groq_client:
        try:
            print(f"--- AI Engine: Attempting Groq (Llama-3.3) ---")
            response = groq_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"} if is_json else None,
                timeout=10
            )
            content = response.choices[0].message.content
            return json.loads(content) if is_json else content
        except Exception as e:
            print(f"--- AI Engine: Groq Failed ({e}) ---")

    # 2. Try Gemini
    if gemini_model:
        try:
            print(f"--- AI Engine: Attempting Gemini (1.5 Flash) ---")
            response = gemini_model.generate_content(full_prompt)
            content = response.text
            if is_json:
                content = content.replace('```json', '').replace('```', '').strip()
                return json.loads(content)
            return content
        except Exception as e:
            print(f"--- AI Engine: Gemini Failed ({e}) ---")

    # 3. Try OpenAI
    if openai_client:
        try:
            print(f"--- AI Engine: Attempting OpenAI (GPT-3.5) ---")
            messages = [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": prompt}
            ]
            kwargs = {"model": "gpt-3.5-turbo", "messages": messages, "timeout": 8}
            if is_json:
                kwargs["response_format"] = {"type": "json_object"}
            
            response = openai_client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content
            return json.loads(content) if is_json else content
        except Exception as e:
            print(f"--- AI Engine: OpenAI Failed ({e}) ---")

    # 4. Fallback to Mock
    print(f"--- AI Engine: Falling back to Local Mock Logic ---")
    return None

def parse_resume(text, lang='en'):
    system = (
        "You are an expert HR assistant and resume parser. "
        "Carefully read the resume text and extract ONLY skills that are actually mentioned in it. "
        "Return a JSON object with: "
        "skills (list of specific technical and soft skills found), "
        "experience_level (exactly one of: Beginner/Intermediate/Expert based on years and roles), "
        "domain (the primary job domain/industry of this candidate)."
    )
    prompt = f"Parse this resume and extract skills, experience level, and domain:\n\n{text[:3000]}"
    
    result = unified_query(prompt, system, is_json=True, lang=lang)
    if result and result.get('skills'):
        return result
        
    # Smart local keyword-based fallback — reads the actual resume text
    return _local_resume_parser(text)


def _local_resume_parser(text):
    """Parse resume using keyword matching when AI is unavailable."""
    import re
    text_lower = text.lower()

    # ── Skill keyword banks ──────────────────────────────────────────────────
    skill_keywords = {
        # Languages
        "Python": "python", "JavaScript": "javascript", "TypeScript": "typescript",
        "Java": r"\bjava\b", "C++": r"c\+\+", "C#": r"c#", "Go": r"\bgolang\b|\bgo\b",
        "Rust": "rust", "Swift": "swift", "Kotlin": "kotlin", "PHP": r"\bphp\b",
        "Ruby": r"\bruby\b", "Scala": "scala", "R": r"\br programming\b|\blanguage r\b",
        "MATLAB": "matlab", "Dart": "dart",

        # Web / Frontend
        "React": r"\breact\b", "Vue.js": r"\bvue\b", "Angular": r"\bangular\b",
        "Next.js": "next.js", "HTML": "html", "CSS": r"\bcss\b", "Tailwind CSS": "tailwind",
        "Bootstrap": "bootstrap", "jQuery": "jquery", "Redux": "redux",
        "GraphQL": "graphql", "REST API": r"rest api|restful",

        # Backend / Frameworks
        "Node.js": r"node\.js|nodejs", "Express.js": r"express\.js|expressjs",
        "Django": "django", "Flask": "flask", "FastAPI": "fastapi",
        "Spring Boot": "spring boot", "Laravel": "laravel", "ASP.NET": "asp.net",

        # AI / ML
        "Machine Learning": "machine learning", "Deep Learning": "deep learning",
        "TensorFlow": "tensorflow", "PyTorch": "pytorch", "Keras": "keras",
        "Scikit-learn": "scikit-learn|sklearn", "OpenCV": "opencv",
        "NLP": r"\bnlp\b|natural language processing",
        "LangChain": "langchain", "Hugging Face": "hugging face",
        "Pandas": "pandas", "NumPy": "numpy", "Matplotlib": "matplotlib",
        "Seaborn": "seaborn", "Jupyter": "jupyter",

        # Data / Databases
        "SQL": r"\bsql\b", "MySQL": "mysql", "PostgreSQL": "postgresql|postgres",
        "MongoDB": "mongodb", "Redis": "redis", "SQLite": "sqlite",
        "Elasticsearch": "elasticsearch", "Cassandra": "cassandra",
        "Power BI": "power bi", "Tableau": "tableau",

        # Cloud / DevOps
        "AWS": r"\baws\b|amazon web services", "Google Cloud": r"gcp\b|google cloud",
        "Azure": r"\bazure\b", "Docker": "docker", "Kubernetes": r"kubernetes|k8s",
        "Terraform": "terraform", "Ansible": "ansible", "Jenkins": "jenkins",
        "GitHub Actions": "github actions", "CI/CD": r"ci/cd|cicd",
        "Linux": "linux", "Bash": r"\bbash\b",

        # Mobile
        "React Native": "react native", "Flutter": "flutter", "Android": r"\bandroid\b",
        "iOS": r"\bios\b",

        # Other Tools
        "Git": r"\bgit\b", "GitHub": "github", "Jira": "jira", "Figma": "figma",
        "Postman": "postman", "VS Code": "vs code|vscode",

        # Soft Skills
        "Communication": "communication", "Leadership": "leadership",
        "Teamwork": "teamwork", "Problem Solving": "problem.solving",
        "Agile": r"\bagile\b", "Scrum": r"\bscrum\b",
    }

    found_skills = []
    for skill_name, pattern in skill_keywords.items():
        if re.search(pattern, text_lower):
            found_skills.append(skill_name)

    # ── Experience Level ─────────────────────────────────────────────────────
    years_match = re.findall(r'(\d+)\+?\s*years?\s*(?:of)?\s*experience', text_lower)
    total_years = max([int(y) for y in years_match], default=0)

    if total_years >= 6 or any(w in text_lower for w in ['senior', 'lead', 'principal', 'architect', 'manager', 'director', 'head of']):
        experience_level = "Expert"
    elif total_years >= 2 or any(w in text_lower for w in ['mid', 'intermediate', 'associate']):
        experience_level = "Intermediate"
    else:
        experience_level = "Beginner"

    # ── Domain Detection ─────────────────────────────────────────────────────
    domain_signals = {
        "AI Engineering":            ["ai engineer", "artificial intelligence", "llm", "langchain", "openai", "generative ai"],
        "Machine Learning Engineering": ["machine learning engineer", "ml engineer", "mlops", "model deployment"],
        "Data Science":              ["data scientist", "data science", "statistical", "analytics", "pandas", "numpy"],
        "Deep Learning":             ["deep learning", "neural network", "cnn", "rnn", "transformer", "pytorch", "tensorflow"],
        "NLP Engineering":           ["nlp", "natural language", "text classification", "sentiment analysis", "bert"],
        "Computer Vision":           ["computer vision", "image recognition", "object detection", "opencv"],
        "DevOps Engineering":        ["devops", "ci/cd", "docker", "kubernetes", "infrastructure", "deployment pipeline"],
        "Cloud Engineering":         ["cloud engineer", "aws solutions", "azure", "gcp", "cloud architect"],
        "Cybersecurity":             ["cybersecurity", "penetration testing", "security analyst", "ethical hacking", "soc"],
        "Data Engineering":          ["data engineer", "etl", "data pipeline", "spark", "kafka", "airflow", "hadoop"],
        "Frontend Development":      ["frontend", "front-end", "react developer", "ui developer", "vue developer"],
        "Backend Development":       ["backend", "back-end", "api developer", "server-side", "django developer"],
        "Full Stack Development":    ["full stack", "fullstack", "mern", "mean stack"],
        "Mobile Development":        ["android developer", "ios developer", "flutter developer", "react native"],
        "Software Engineering":      ["software engineer", "software developer", "programmer", "swe"],
        "Product Management":        ["product manager", "product owner", "roadmap", "stakeholder"],
        "Project Management":        ["project manager", "pmp", "agile coach", "scrum master"],
        "QA Engineering":            ["qa engineer", "test engineer", "quality assurance", "selenium", "testing"],
        "UI/UX & Product Design":    ["ux designer", "ui designer", "figma", "user research", "wireframe"],
        "Marketing":                 ["digital marketing", "seo", "social media", "content marketing", "google ads"],
        "Database Administration":   ["dba", "database administrator", "sql server", "oracle dba"],
        "Blockchain Development":    ["blockchain", "solidity", "smart contract", "web3", "ethereum"],
    }

    detected_domain = "Software Engineering"
    best_score = 0
    for domain_name, signals in domain_signals.items():
        score = sum(1 for s in signals if s in text_lower)
        if score > best_score:
            best_score = score
            detected_domain = domain_name

    return {
        "skills": found_skills if found_skills else ["General IT"],
        "experience_level": experience_level,
        "domain": detected_domain
    }

def generate_question(interview_type, previous_questions, skills, lang='en', domain=None, difficulty=None):
    context = f"Candidate skills: {', '.join(skills)}" if skills else f"Target Domain: {domain}, Difficulty: {difficulty}"
    
    personas = {
        'HR': "You are an experienced HR Manager conducting a job interview. Ask ONE unique behavioral interview question that has NOT been asked before.",
        'Technical': f"You are a Senior Technical Interviewer. Context: {context}. Ask ONE unique technical question that has NOT been asked before. Do not repeat previous questions.",
        'Coding': f"You are a coding interview expert. Context: {context}. Provide ONE unique coding problem that has NOT been given before.",
        'Quiz': f"You are a quiz master. Context: {context}. Provide ONE unique multiple-choice question with options A, B, C, D that has NOT been asked before."
    }
    
    system = personas.get(interview_type, "You are an interviewer. Ask one unique question.")
    prompt = "Generate the next interview question."
    if previous_questions:
        prev_list = "\n".join(f"- {q[:80]}..." for q in previous_questions)
        prompt += f" You MUST NOT repeat or rephrase any of these already-asked questions:\n{prev_list}\nGenerate a completely DIFFERENT question."
        
    result = unified_query(prompt, system, is_json=False, lang=lang)
    if result:
        return result
        
    # Mock Fallback (Multilingual) - Large pool to avoid repeats
    mock_library = {
        'en': {
            'HR': [
                "Tell me about a time you faced a difficult challenge at work and how you overcame it.",
                "What are your greatest strengths and how do they help you at work?",
                "Where do you see yourself professionally in 5 years?",
                "Describe a situation where you had to work with a difficult team member.",
                "How do you handle tight deadlines and high-pressure situations?",
                "Tell me about a time you failed. What did you learn from that experience?",
                "What motivates you to do your best work every day?",
                "How do you prioritize tasks when you have multiple competing deadlines?",
                "Describe a time when you demonstrated strong leadership skills.",
                "Tell me about a time you disagreed with your manager. How did you handle it?",
                "How do you respond to constructive criticism or negative feedback?",
                "What is your biggest professional achievement so far in your career?",
                "Describe a time you had to adapt quickly to a major unexpected change.",
                "How do you handle working under ambiguity when requirements are unclear?",
                "Tell me about a successful project you led from conception to completion.",
                "How do you balance delivering high quality work with meeting tight deadlines?",
                "Describe a time you went above and beyond your assigned job responsibilities.",
                "What strategies do you use to stay organized and productive during busy periods?",
            ],
            'Technical': [
                "Explain the four pillars of Object-Oriented Programming with examples.",
                "What is the difference between SQL and NoSQL databases? When would you use each?",
                "Explain REST vs GraphQL. What are the advantages and disadvantages of each?",
                "How do you approach debugging a critical production issue under time pressure?",
                "What are the key principles of scalable system design?",
                "What is the difference between synchronous and asynchronous programming?",
                "Explain microservices architecture vs monolithic architecture with trade-offs.",
                "What is a race condition and what techniques do you use to prevent it?",
                "Explain HTTP methods: GET, POST, PUT, PATCH, DELETE and when to use each.",
                "What is caching? Describe common caching strategies like LRU, write-through, and CDN.",
                "Explain the CAP theorem and how it applies to distributed systems.",
                "What is a design pattern? Explain Singleton, Factory, and Observer patterns.",
                "How does garbage collection work? Compare GC in Java vs Python vs Go.",
                "What is CI/CD and why is it critical in modern software development?",
                "Explain different load balancing strategies and when to use them.",
                "What is Docker? How does containerization improve the development workflow?",
                "Explain Big O notation. What is the time complexity of binary search and why?",
                "What is the difference between a stack and a queue? Provide real-world use cases.",
                "How do you ensure code quality in a team? Mention tools, processes, and practices.",
                "What is an API gateway and why is it used in microservices architecture?",
            ],
            'Coding': [
                "Write a function to reverse a string without using any built-in reverse methods.",
                "Write a function to check if a number is prime, with an optimized O(sqrt(n)) solution.",
                "Given an array of integers and a target sum, find two numbers that add up to the target.",
                "Write a function to check if a string is a palindrome (ignoring spaces and case).",
                "Implement Kadane's Algorithm to find the maximum subarray sum.",
                "Implement binary search on a sorted array and analyze its time complexity.",
                "Write a function to remove duplicates from a list while preserving the original order.",
                "Implement a stack data structure using a list with push, pop, peek, and isEmpty methods.",
                "Write a function to count the frequency of each character in a given string.",
                "Implement FizzBuzz: print 1 to 100, replacing multiples of 3 with Fizz, 5 with Buzz, both with FizzBuzz.",
                "Write a function to flatten a deeply nested list into a single flat list.",
                "Given a list of integers from 1 to N with one missing, find the missing number efficiently.",
                "Write a function to check if two strings are anagrams of each other.",
                "Implement a simple queue using two stacks.",
                "Write a recursive function to compute the Nth Fibonacci number. Then optimize it with memoization.",
                "Given a string, find the first non-repeating character and return its index.",
                "Write a function to merge two sorted arrays into a single sorted array.",
                "Implement a function that checks if parentheses, brackets, and braces in a string are balanced.",
            ],
            'Quiz': [
                "What does HTTP stand for?\nA) HyperText Transfer Protocol\nB) High Transfer Text Protocol\nC) HyperText Transmission Process\nD) High Text Transmission Protocol",
                "Which data structure uses LIFO (Last In, First Out) order?\nA) Queue\nB) Stack\nC) Linked List\nD) Binary Tree",
                "What is the time complexity of accessing an element in an array by index?\nA) O(n)\nB) O(log n)\nC) O(1)\nD) O(n squared)",
                "Which of the following is NOT a JavaScript framework?\nA) React\nB) Angular\nC) Django\nD) Vue.js",
                "What does SQL stand for?\nA) Structured Query Language\nB) Simple Query Language\nC) Standard Query Logic\nD) Structured Quick Language",
                "Which HTTP status code means Not Found?\nA) 200\nB) 301\nC) 404\nD) 500",
                "Which of the following is a NoSQL database?\nA) PostgreSQL\nB) MySQL\nC) MongoDB\nD) SQLite",
                "What does API stand for?\nA) Application Programming Interface\nB) Automated Program Integration\nC) Application Process Interface\nD) Advanced Protocol Integration",
                "In Git, which command is used to create and switch to a new branch?\nA) git merge\nB) git branch -d\nC) git checkout -b\nD) git pull",
                "What is the default port for HTTPS?\nA) 80\nB) 8080\nC) 443\nD) 3000",
                "Which sorting algorithm has an average time complexity of O(n log n)?\nA) Bubble Sort\nB) Insertion Sort\nC) Merge Sort\nD) Selection Sort",
                "What does ORM stand for in web development?\nA) Object Relational Mapping\nB) Object Runtime Model\nC) Oriented Resource Management\nD) Online Resource Middleware",
            ]
        },
        'hi': {
            'HR': [
                "us samay ke baare mein bataen jab aapne karyasthaal par kisi kathin chunauti ka saamna kiya.",
                "aapki sabse badi peshavar takat kya hain aur ve aapke kaam mein kaise madad karti hain?",
                "aap 5 saal mein khud ko peshavar roop se kahan dekhte hain?",
                "kisi aise samay ke baare mein bataen jab aapko ek kathin team sadasya ke saath kaam karna pada.",
                "aap kadi samay-seemaon aur uchh dabaav ki sthitiyon ko kaise sambhalte hain?",
                "us samay ke baare mein bataen jab aap asafal hue aur aapne usse kya sikha.",
                "aapko har din apna sarvashreshtha kaam karne ke liye kya prerit karta hai?",
                "jab aapke paas kai pratispardhi samay-seemain hon to aap karyon ko kaise praathamikta dete hain?",
                "kisi aise samay ke baare mein bataen jab aapne mazbut netritv kaushal ka pradarshan kiya.",
                "aap rachnatmak aalochana ya nakaratmak pratikriya par kaise pratikriya dete hain?",
                "ab tak ki aapki sabse badi peshavar uplabdhi kya hai?",
                "kisi aise samay ke baare mein bataen jab aapko kisi bade apratikshit badlaav ke saath jaldi anukoolit hona pada.",
            ],
            'Technical': [
                "Object-Oriented Programming ke chaar stambhon ko udaharan sahit samjhaen.",
                "SQL aur NoSQL databases ke beech kya antar hai? aap pratyek ka upayog kab karenge?",
                "REST banam GraphQL samjhaen. pratyek ke fayde aur nuksan kya hain?",
                "aap samay ke dabaav mein kisi critical production samasya ko kaise debug karte hain?",
                "Scalable system design ke pramukh siddhant kya hain?",
                "Synchronous aur Asynchronous programming ke beech kya antar hai?",
                "Microservices architecture banam Monolithic architecture ko trade-offs ke saath samjhaen.",
                "Race condition kya hai aur aap ise rokne ke liye kin taknikon ka upayog karte hain?",
                "Caching kya hai? LRU, write-through jaisi caching strategies ko samjhaen.",
                "CI/CD kya hai aur modern software development mein yah kyun mahatvapurn hai?",
            ],
            'Coding': [
                "Bina kisi built-in reverse method ke string ko reverse karne ke liye ek function likhen.",
                "Check karen ki koi sankhya prime hai, O(sqrt(n)) optimized solution ke saath.",
                "Ek array mein do sankhyaen khojen jo target sum tak jorti hon.",
                "Check karen ki koi string palindrome hai ya nahin (spaces aur case ko nazarandaz karte hue).",
                "Kadane's Algorithm ka upayog karke maximum subarray sum khojen.",
                "Sorted array par binary search implement karen.",
                "Original order ko preserve karte hue list se duplicates hataen.",
                "Push, pop, peek, aur isEmpty methods ke saath stack implement karen.",
                "FizzBuzz implement karen: 1 se 100 print karen, 3 ke multiples ko Fizz, 5 ke multiples ko Buzz se badalein.",
                "Kisi deeply nested list ko ek flat list mein convert karen.",
            ],
            'Quiz': [
                "HTTP ka poorn roop kya hai?\nA) HyperText Transfer Protocol\nB) High Transfer Text Protocol\nC) HyperText Transmission Process\nD) High Text Transmission Protocol",
                "Kaun sa data structure LIFO kram ka upayog karta hai?\nA) Queue\nB) Stack\nC) Linked List\nD) Tree",
                "Index dwara array mein element tak pahunchne ki time complexity kya hai?\nA) O(n)\nB) O(log n)\nC) O(1)\nD) O(n squared)",
                "SQL ka poorn roop kya hai?\nA) Structured Query Language\nB) Simple Query Language\nC) Standard Query Logic\nD) Structured Quick Language",
                "HTTP status code 404 ka kya arth hai?\nA) Safalta\nB) Punarnirdaishan\nC) Not Found\nD) Server Error",
                "API ka poorn roop kya hai?\nA) Application Programming Interface\nB) Automated Program Integration\nC) Application Process Interface\nD) Advanced Protocol Integration",
            ]
        }
    }
    
    lang_lib = mock_library.get(lang, mock_library['en'])
    category_questions = lang_lib.get(interview_type, ["Describe your professional experience in detail."])
    import random
    unused = [q for q in category_questions if q not in previous_questions]
    return random.choice(unused if unused else category_questions)


def evaluate_answer(question, answer, interview_type, lang='en'):
    system = f"Evaluate a {interview_type} interview answer. Provide feedback (string) and score (float out of 10)."
    prompt = f"Question: {question}\nAnswer: {answer}"
    
    result = unified_query(prompt, system, is_json=True, lang=lang)
    if result:
        return result
        
    # Mock Fallback Logic (Heuristic based)
    words = answer.split()
    total_score = min(9.0, 1.0 + (len(words) / 8.0)) # Rough heuristic
    feedback = "Your response has been evaluated via Mock Mode. Good effort on the explanation length."
    if lang == 'hi':
        feedback = "आपकी प्रतिक्रिया का मूल्यांकन मॉक मोड के माध्यम से किया गया है। स्पष्टीकरण की लंबाई पर अच्छा प्रयास।"
        
    return {
        "feedback": feedback,
        "score": round(total_score, 1)
    }

def summarize_session(questions_and_answers, interview_type, lang='en'):
    system = "Analyze the interview session. Output JSON: performance_class (Weak/Average/Strong), feedback (summary), weak_areas (list), strong_areas (list)."
    prompt = f"Session Data: {json.dumps(questions_and_answers)}"
    
    result = unified_query(prompt, system, is_json=True, lang=lang)
    if result:
        return result
        
    # Mock Fallback
    res = {
        "performance_class": "Average",
        "feedback": "Session summarized in Mock Mode. Maintain consistency in project details.",
        "weak_areas": ["Advanced System Design", "Unit Testing Depth"],
        "strong_areas": ["Core Programming", "Communication"]
    }
    if lang == 'hi':
        res["feedback"] = "मॉक मोड में सत्र का सारांश दिया गया। प्रोजेक्ट विवरणों में निरंतरता बनाए रखें।"
        res["weak_areas"] = ["उन्नत सिस्टम डिज़ाइन", "यूनिट परीक्षण गहराई"]
        res["strong_areas"] = ["कोर प्रोग्रामिंग", "संचार"]
        
    return res
