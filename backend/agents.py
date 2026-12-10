"""AI helper layer for Career Connect.

Provider calls use plain HTTPS (httpx) rather than provider SDKs, so the
container stays small and every helper keeps working when no API key is
configured: each one falls back to deterministic, data-driven logic.
"""

import json
import os
import re
import time

import httpx

OPENAI_KEY = os.environ.get("OPENAI_API_KEY")
GEMINI_KEY = os.environ.get("GOOGLE_API_KEY")
GROQ_KEY = os.environ.get("GROQ_API_KEY")

# Gemini 1.5 Flash is retired by the provider. The default below is a currently
# supported Flash model and every id stays overridable from the environment.
GEMINI_DEFAULT_MODEL = "gemini-2.5-flash"
GEMINI_FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest")

MODELS = {
    "groq": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
    "openai": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
    "gemini": os.environ.get("GEMINI_MODEL", GEMINI_DEFAULT_MODEL),
}
AI_TIMEOUT = float(os.environ.get("AI_TIMEOUT_SECONDS", "12"))

# Last provider/model that answered, plus sanitized failure evidence for the
# health endpoint. Nothing here ever contains a credential value.
LAST_MODEL_USED = None
LAST_ERRORS = []
_PROBE_CACHE = {"at": 0.0, "payload": None}
PROBE_TTL_SECONDS = 30.0


def _usable(value):
    return value if value and "your_" not in value else None


GROQ_KEY = _usable(GROQ_KEY)
OPENAI_KEY = _usable(OPENAI_KEY)
GEMINI_KEY = _usable(GEMINI_KEY)


def llm_available():
    """True when at least one provider key is configured.

    Without a key the app still works: every helper has a deterministic
    fallback and the UI labels the mode as local.
    """
    return bool(GROQ_KEY or GEMINI_KEY or OPENAI_KEY)


def _scrub(text):
    """Remove any credential value from a message before it is logged/returned."""
    value = str(text or "")
    for key in (GROQ_KEY, GEMINI_KEY, OPENAI_KEY):
        if key:
            value = value.replace(key, "[redacted]")
    return re.sub(r"(key=)[^&\s\"']+", r"\1[redacted]", value)


class ProviderError(Exception):
    """HTTP failure from a provider, with the status code kept for diagnostics."""

    def __init__(self, status_code, detail=""):
        super().__init__("%s %s" % (status_code, _scrub(detail)[:160]))
        self.status_code = status_code
        self.detail = _scrub(detail)[:200]


def _error_reason(status):
    return {
        400: "invalid_request_or_key",
        401: "invalid_key",
        403: "key_not_authorised",
        404: "model_not_found",
        429: "quota_or_rate_limit",
        500: "provider_error",
        503: "provider_unavailable",
    }.get(status, "http_%s" % status)


def _remember(provider, status, reason):
    LAST_ERRORS.append({"provider": provider, "status": status,
                        "reason": _scrub(reason)[:160]})
    del LAST_ERRORS[:-5]
    # Only the provider name and status are printed: never the request URL.
    print("--- AI Engine: %s failed (%s) ---" % (provider, status or "error"))


def _post_json(url, headers, payload):
    with httpx.Client(timeout=AI_TIMEOUT) as client:
        response = client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            raise ProviderError(response.status_code, response.text)
        return response.json()


def _openai_style(url, key, model, system, prompt, is_json):
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.4,
    }
    if is_json:
        payload["response_format"] = {"type": "json_object"}
    data = _post_json(url, {"Authorization": "Bearer " + key}, payload)
    return data["choices"][0]["message"]["content"]


def _gemini_call(key, model, system, prompt, is_json):
    """One Gemini generateContent call.

    The credential travels in the x-goog-api-key header instead of the query
    string, so it can never appear in an error message, log line or URL.
    """
    global LAST_MODEL_USED
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           + model + ":generateContent")
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
    }
    if is_json:
        payload["generationConfig"] = {"responseMimeType": "application/json"}
    data = _post_json(url, {"x-goog-api-key": key}, payload)
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    LAST_MODEL_USED = model
    return text


def _gemini(key, model, system, prompt, is_json):
    """Try the configured model, then any other supported Flash id on a 404.

    A retired or unknown model id must not break AI generation when the key is
    valid, so a not-found response falls through to the next known-good id.
    """
    candidates = [model] + [m for m in GEMINI_FALLBACK_MODELS if m != model]
    last = None
    for candidate in candidates:
        try:
            return _gemini_call(key, candidate, system, prompt, is_json)
        except ProviderError as exc:
            last = exc
            if exc.status_code in (400, 401, 403, 429):
                raise
        except (KeyError, IndexError, TypeError):
            last = ProviderError(502, "unexpected_response_shape")
    raise last or ProviderError(502, "gemini_unavailable")


def _parse_json(text):
    cleaned = (text or "").replace("```json", "").replace("```", "").strip()
    return json.loads(cleaned)


def unified_query(prompt, system_instruction, is_json=False, lang='en'):
    """Try Groq -> Gemini -> OpenAI and return None when no provider answers.

    Returning None is the documented contract: callers fall back to local logic,
    so a missing key or an exhausted quota never breaks the application.
    """
    if not llm_available():
        return None

    system = system_instruction + (
        "\nCRITICAL: Your entire output (including feedback and questions) MUST "
        "be strictly in the language: " + str(lang) + "."
    )
    if is_json:
        system += "\nIMPORTANT: Your output must be in valid JSON format."

    attempts = []
    if GROQ_KEY:
        attempts.append(("groq", lambda: _openai_style(
            "https://api.groq.com/openai/v1/chat/completions", GROQ_KEY,
            MODELS["groq"], system, prompt, is_json)))
    if GEMINI_KEY:
        attempts.append(("gemini", lambda: _gemini(
            GEMINI_KEY, MODELS["gemini"], system, prompt, is_json)))
    if OPENAI_KEY:
        attempts.append(("openai", lambda: _openai_style(
            "https://api.openai.com/v1/chat/completions", OPENAI_KEY,
            MODELS["openai"], system, prompt, is_json)))

    for name, call in attempts:
        try:
            content = call()
            if content:
                return _parse_json(content) if is_json else content
        except ProviderError as exc:
            _remember(name, exc.status_code, exc.detail)
        except json.JSONDecodeError:
            _remember(name, 200, "invalid_json_response")
        except Exception as exc:  # network, timeout, shape
            _remember(name, None, type(exc).__name__)
    return None


def configured_providers():
    """Which providers have a credential, with the model each would use."""
    providers = []
    if GROQ_KEY:
        providers.append({"name": "groq", "model": MODELS["groq"], "configured": True})
    if GEMINI_KEY:
        providers.append({"name": "gemini", "model": MODELS["gemini"], "configured": True})
    if OPENAI_KEY:
        providers.append({"name": "openai", "model": MODELS["openai"], "configured": True})
    return providers


def gemini_health(probe=True):
    """Verify the Gemini credential, model availability and a real response.

    Returns booleans and status codes only. The credential value is never part
    of the payload, and probe responses are cached briefly so the endpoint can
    be checked without burning quota on every request.
    """
    info = {
        "provider": "gemini",
        "key_variable": "GOOGLE_API_KEY",
        "key_present": bool(GEMINI_KEY),
        "model": MODELS["gemini"],
        "model_from_env": bool(os.environ.get("GEMINI_MODEL")),
        "auth_ok": None,
        "model_available": None,
        "responds": None,
        "http_status": None,
        "latency_ms": None,
        "error": None,
        "available_flash_models": [],
        "last_model_used": LAST_MODEL_USED,
    }
    if not GEMINI_KEY:
        info["error"] = "missing_key"
        return info

    if probe and _PROBE_CACHE["payload"] and (time.time() - _PROBE_CACHE["at"]) < PROBE_TTL_SECONDS:
        cached = dict(_PROBE_CACHE["payload"])
        cached["cached"] = True
        return cached

    started = time.monotonic()
    try:
        with httpx.Client(timeout=AI_TIMEOUT) as client:
            listed = client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": GEMINI_KEY},
                params={"pageSize": 200},
            )
        info["http_status"] = listed.status_code
        if listed.status_code == 200:
            names = [m.get("name", "").split("/")[-1]
                     for m in (listed.json().get("models") or [])]
            info["auth_ok"] = True
            info["available_flash_models"] = sorted(n for n in names if "flash" in n)[:15]
            info["model_available"] = MODELS["gemini"] in names
        else:
            info["auth_ok"] = listed.status_code not in (400, 401, 403)
            info["error"] = _error_reason(listed.status_code)
            info["latency_ms"] = int((time.monotonic() - started) * 1000)
            _PROBE_CACHE.update({"at": time.time(), "payload": dict(info)})
            return info
    except Exception as exc:
        info["error"] = "network_error"
        info["detail"] = _scrub(type(exc).__name__)
        info["latency_ms"] = int((time.monotonic() - started) * 1000)
        return info

    if probe and info["auth_ok"]:
        try:
            reply = _gemini(GEMINI_KEY, MODELS["gemini"],
                            "You are a health probe.",
                            "Reply with the single word OK.", False)
            info["responds"] = bool((reply or "").strip())
            info["last_model_used"] = LAST_MODEL_USED
        except ProviderError as exc:
            info["responds"] = False
            info["http_status"] = exc.status_code
            info["error"] = _error_reason(exc.status_code)
        except Exception as exc:
            info["responds"] = False
            info["error"] = "probe_failed"
            info["detail"] = _scrub(type(exc).__name__)

    info["latency_ms"] = int((time.monotonic() - started) * 1000)
    _PROBE_CACHE.update({"at": time.time(), "payload": dict(info)})
    return info


def llm_health(probe=True):
    """Aggregate AI status for the backend health endpoint."""
    gemini = gemini_health(probe=probe)
    providers = configured_providers()
    return {
        "ai_available": llm_available(),
        "providers": providers,
        "provider_count": len(providers),
        "gemini": gemini,
        "recent_errors": LAST_ERRORS[-3:],
        "note": "Status only: credentials are never included in this response.",
    }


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
