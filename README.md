# Career Connect – AI Interview Preparation + Sidekick (Vlinder Track 2)

Career Connect is an AI interview-preparation platform (resume analysis, HR/technical/coding
interviews, answer evaluation, reports and analytics). This branch upgrades the **existing**
application into an adaptive **Sidekick**: a preparation companion that asks before assuming,
guides step by step, remembers every interaction in the database, learns from feedback and
adapts future quizzes, interviews and plans.

The original Career Connect features are preserved. The Sidekick is additive: new database
tables, one new service module, one API blueprint and new pages in the existing React app.

---

## 1. Quick start

### Backend (Flask + SQLAlchemy)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # optional
pip install -r ../requirements.txt
cp ../.env.example ../.env                              # then edit .env
python app.py                                           # http://localhost:5000
```

The database schema is created automatically at startup (`db.create_all()`). Default database
is SQLite at `backend/instance/career_connect.db`. Set `DATABASE_URL` to use another database.

### Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173, proxies nothing: set VITE_API_URL
```

For a same-origin production bundle the frontend defaults to `''` (relative API paths) and is
served by Flask from `frontend/dist`:

```bash
cd frontend && npm run build      # writes frontend/dist
cd ../backend && python app.py    # serves the SPA and the API on one port
```

### Container

```bash
docker build -t career-connect .
docker run -p 5000:5000 -e JWT_SECRET_KEY=... career-connect
```

The image builds the SPA in a Node stage and serves it from the Python stage as a non-root user.

### Tests

```bash
cd backend && python -m pytest tests -q
```

The suite uses a temporary SQLite database and no LLM keys, so it exercises the deterministic
adaptive engine end to end through the real Flask app.

---

## 2. Architecture

```
frontend/ (React 19 + Vite)
  pages/SidekickChat.jsx      conversation + quick replies + suggested actions
  pages/LearnerProfile.jsx    view/correct saved profile & delete memories
  pages/PrepPlan.jsx          personalised plan, task status, plan adjustment
  pages/QuizDashboard.jsx     subjects, weak areas, recommendation, history
  pages/QuizTake.jsx          quiz attempt
  pages/QuizResult.jsx        score, topic analysis, explanations, next quiz
  pages/SessionComparison.jsx session-by-session learning evidence
  components/SidekickShell.jsx shared nav/layout for the Sidekick area

backend/
  app.py            existing Flask app: auth, resume, interview, analytics, reports
                    + serves the built SPA + registers the sidekick blueprint
  models.py         existing models + Sidekick tables (see §5)
  agents.py         existing LLM helpers (httpx); llm_available() gates optional AI use
  knowledge.py      curated topic-tagged question bank (subject → topic → difficulty)
  sidekick.py       the adaptive engine (memory, understanding, planning, quiz, feedback)
  sidekick_api.py   /api/sidekick/* REST blueprint (JWT + ownership on every route)
  tests/            pytest acceptance, adaptive and isolation tests
```

### Agent responsibilities (implemented as cooperating services, not separate LLM calls)

| Agent | Where | Responsibility |
|---|---|---|
| User Understanding | `parse_*`, `handle_chat` | extract goal, role, level, subjects, time, learning style; ask the next missing field |
| Memory | `set_memory`, `get_profile`, `weak_topics`, `forget_memory` | deduplicated, user-scoped, updatable memory with evidence counts |
| Planning | `generate_plan`, `adjust_plan_for_weakness`, `update_task` | 7-day personalised plan, completion tracking, automatic re-prioritisation |
| Quiz | `generate_quiz`, `submit_quiz` | topic-tagged generation, evaluation, topic/difficulty analysis, targeted follow-up |
| Interview | existing `/api/interview/*` + `record_interview_result` | evaluation feeds the same topic-performance store |
| Performance Analysis | `topic_performance`, `attempt_history`, `session_comparison` | per-topic accuracy, evidence, improvement trend |
| Feedback | `record_feedback` | stores feedback, updates difficulty preference and plan |
| Controller | `handle_chat` | retrieve memory → decide clarification → route intent → save → respond with next step |

---

## 3. How the Sidekick asks before assuming

`PROFILE_FIELDS` defines what must be known: career goal, target role, experience level,
focus subjects, weekly minutes and learning style. `handle_chat`:

1. loads the stored profile and its `missing_fields`;
2. if the message answers the pending field, it is parsed and stored;
3. the reply always asks the **next** missing field with quick-reply chips;
4. once nothing is missing, it generates the preparation plan and says so;
5. answers already in memory are never asked again; `PUT /api/sidekick/profile` or a chat
   correction ("actually, 45 minutes a day") overwrites the old value (one row per key).

## 4. Memory model

`SidekickMemory` rows are unique per `(user_id, memory_type, key)`:

| memory_type | example key/content |
|---|---|
| `profile` | `career_goal` → "Prepare for a Python developer interview" |
| `preference` | `difficulty_preference` → "beginner", `learning_style` → "hands-on" |
| `weak_area` / `strong_area` | `Python::Functions` → accuracy + evidence |
| `quiz_performance` | `quiz:12` → score/accuracy summary |
| `interview_performance` | `session:3` → topic-level interview result |
| `feedback` | timestamped feedback text with the affected topic |
| `plan` | active plan id, week focus |
| `recommendation` | accepted/dismissed recommendation with its reason |

Each row carries `topic`, `source` (which activity produced it), `confidence`, `evidence`
(how many observations back it), `created_at` and `updated_at`. Empty values are rejected, so a
failed parse can never write a null memory, and updates reuse the row instead of duplicating it.
Every query filters by `user_id`, and every API route derives the user from the JWT identity —
one user can never read or mutate another user's memory (covered by a test).

## 5. Database additions

`SidekickMemory`, `PrepPlan`, `PlanTask`, `Quiz`, `QuizQuestion`, `QuizAnswer`,
`TopicPerformance`, `Recommendation`, `SidekickSession`, `SidekickActivity`,
`SidekickMessage`. All are additive: existing tables (`user`, `resume_data`,
`interview_session`, `question_log`) are untouched, and `db.create_all()` adds the new tables
to an existing SQLite file without dropping data. `migrate_db.py` remains available for
explicit inspection.

## 6. Adaptive quiz workflow

1. **Choose subject** – `GET /api/sidekick/subjects` lists subjects and topics.
2. **Generate** – `POST /api/sidekick/quiz` with `{subject, question_count, difficulty?, topics?}`.
   Selection scores every bank question: weak topic +6, matching difficulty +4, previously
   answered incorrectly +5, already answered correctly −8, unseen +1.
3. **Attempt** – `GET /api/sidekick/quiz/<id>` returns questions without `correct_index`.
4. **Submit** – `POST /api/sidekick/quiz/<id>/submit` with `{answers: {"<question_id>": index}, time_taken}`.
   Duplicate submissions are rejected with 409; every question stores selected/correct answer,
   topic, difficulty, marks and correctness.
5. **Evaluate** – overall score, accuracy, per-topic accuracy, difficulty-wise accuracy.
6. **Identify weaknesses** – topic-level, not overall score: a topic is weak only when it has at
   least `min_topic_evidence` answers (default 2) and accuracy below `weak_threshold`
   (default 0.6). One unlucky question never creates a weakness.
7. **Recommend** – a stored `Recommendation` with the weak topic, difficulty band and a
   human-readable reason ("Your last 2 Functions attempts averaged 30%").
8. **Next quiz** – accepting the recommendation (or passing `topics`) focuses the next quiz on
   that topic and difficulty; questions answered correctly are de-prioritised so the same items
   do not repeat.
9. **Track improvement** – `attempt_history` and `session_comparison` show the per-topic trend,
   and difficulty rises only after evidence (see §7).

### Difficulty and recommendation bands (configurable in `sidekick.config()`)

| Measured topic accuracy | Evidence | Next activity |
|---|---|---|
| below 40% | ≥ 2 answers | beginner explanations + basic quiz |
| 40–60% | ≥ 2 answers | focused practice quiz on the weak topic |
| 60–80% | ≥ 2 answers | intermediate questions |
| above 80% | ≥ 2 answers | advanced practice or a new topic |
| insufficient evidence | < 2 answers | explore unseen topics, stay at beginner |

## 7. Interview integration

Existing interview routes are unchanged. `POST /api/interview/complete` (through
`record_interview_result`) stores the evaluation as `interview_performance` memory plus
`TopicPerformance` rows, so interviews and quizzes feed the same learning profile. Future
technical interviews and recommendations use that combined evidence, and the report pages keep
working as before.

## 8. API reference (`/api/sidekick`, all JWT-protected)

| Method | Path | Purpose |
|---|---|---|
| GET | `/status` | subjects/topics, config thresholds, whether an LLM key is present |
| POST | `/session` | open a session (stores a memory snapshot for comparison) |
| GET | `/session/latest` | latest session with messages |
| GET | `/sessions` | session comparison rows + improvement summary |
| POST | `/chat` | `{message, session_id?, lang?}` → reply, quick replies, missing fields, actions |
| GET | `/chat/history` | conversation messages |
| GET | `/dashboard` | profile, plan, weak/strong areas, recommendation, recent activity |
| GET/PUT | `/profile` | read / correct the stored profile |
| GET | `/memory` | all memories grouped by type |
| DELETE | `/memory/<id>` | forget one memory |
| GET | `/subjects` | subjects with topics and descriptions |
| POST | `/quiz` | generate an adaptive quiz |
| GET | `/quiz/<id>` | quiz without answers |
| POST | `/quiz/<id>/submit` | evaluate, store answers, produce recommendation |
| GET | `/quiz/<id>/result` | stored result + topic analysis + explanations |
| GET | `/quizzes` | quiz history |
| GET | `/recommendation` | current recommendation |
| POST | `/recommendation/<id>/accept` \| `/dismiss` | act on a recommendation |
| GET/POST | `/plan` | read / (re)generate the preparation plan |
| PATCH | `/plan/tasks/<id>` | mark a task done/in progress/skipped |
| POST | `/feedback` | explicit feedback → memory + preference + plan adjustment |

Responses are JSON; validation errors return `400` with `{"error": ...}`, missing/foreign
resources `404`, duplicate quiz submission `409`, and rate limiting `429`.

## 9. Session 1–5 demonstration guide

Run against a real database (no mocks). Two browser tabs (or one tab and `curl`) are enough.

| Session | Actions | What to show |
|---|---|---|
| 1 | Register → open `/sidekick` → "I want to prepare for a Python developer interview." → answer role, fresher, Python, 30 minutes, hands-on | Follow-up questions, no assumptions, plan created, memories saved |
| 2 | Open `/quizzes` → Python quiz → submit with several wrong answers | Score, topic analysis, weak topic + reason, recommended targeted quiz |
| 3 | `/sidekick`: "I find functions difficult, give me beginner-level questions." | Feedback stored, difficulty preference updated, plan tasks adjusted (visible on `/plan`) |
| 4 | Accept the recommendation on `/quizzes` and take the targeted quiz | Questions focused on the weak topic, previous mistakes re-tested |
| 5 | `/sessions` and `/sidekick` greeting | Session comparison table: scores per session, weak areas at start vs end, delta; the greeting cites the real stored weakness and preference |

`/sessions` reads `SidekickSession.memory_snapshot` (captured when each session opened), so
Session 1 shows an empty starting snapshot while Session 5 shows accumulated weak topics,
difficulty preference and improvement — proving the difference comes from stored data.

## 10. Testing

`backend/tests/test_sidekick.py` covers the acceptance list: follow-up questions, memory
persistence, profile correction without duplicate rows, plan tracking/adjustment, quiz
evaluation, weakness detection despite a high overall score (Scenario A), improvement raising
difficulty (B), continued failure keeping guided practice (C), preference changes (D), new
session retrieval (E), duplicate submission rejection, recommendation acceptance avoiding
repetition, session comparison, and cross-user isolation. Existing endpoints
(`/health`, `/api/analytics/summary`, `/api/reports/history`) are asserted to keep working.

```bash
cd backend && python -m pytest tests -q      # 12 passed
```

## 11. Security notes

- JWT identity is the only source of `user_id`; every Sidekick query is user-scoped.
- Input is validated (subject whitelist, question count 3–20, difficulty enum, message length).
- Duplicate quiz submissions are blocked at the DB level (unique quiz/question constraint).
- Per-user rate limits protect chat/quiz endpoints (`SIDEKICK_RATE_LIMIT_*`).
- Secrets stay in environment variables (`.env`), never in frontend code or the repository.
- User-submitted code execution stays behind the existing isolated `/api/interview/execute`
  path; the Sidekick never executes user code.
- Logs record routes and error classes, not message contents or credentials.

## 12. Requirement mapping (Vlinder Track 2)

| Requirement | Implementation |
|---|---|
| A. Ask before assuming | `handle_chat` slot filling, `PROFILE_FIELDS`, quick replies, profile correction |
| B. Guide step by step | `PrepPlan`/`PlanTask`, plan generation, completion tracking, adjustment on weakness |
| C. Learn from feedback | `record_feedback`, `feedback` memory, difficulty preference, plan re-prioritisation |
| Interview adaptation | `record_interview_result` → `TopicPerformance` + memory → future quizzes/questions |
| Adaptive quiz | `knowledge.py` bank + scoring + topic/difficulty analysis + stored recommendation |
| Persistent memory | `SidekickMemory` with type/key/topic/source/confidence/evidence/timestamps |
| Agent architecture | service modules per agent + controller in `sidekick.py` |
| Recommendation engine | `build_recommendation` with evidence-aware bands and explicit reasons |
| Session 1–5 | `SidekickSession` snapshots + `/sessions` comparison view |
| Frontend | Sidekick chat, profile, plan, quiz dashboard/take/result, session comparison |
| Documentation | this README + `.env.example` + tests |

## 13. Optional LLM provider

Everything above works without any API key: questions come from the curated bank and all
adaptive decisions are computed from stored rows. If `OPENAI_API_KEY` (or `GEMINI_API_KEY` /
`GROQ_API_KEY`) is configured, `agents.llm_available()` is true and the Sidekick additionally
uses the provider to enrich chat wording and to draft extra quiz items that are still tagged
with topic/difficulty and validated before use. `GET /api/sidekick/status` reports
`ai_enabled` so a demo can state clearly which mode is active.

## 14. Deployment note

The container keeps SQLite inside the image's writable layer, so demo data survives while the
instance runs but is reset by a redeploy. For durable storage, set `DATABASE_URL` to a managed
PostgreSQL instance (install `psycopg[binary]`) or place the SQLite file on a persistent disk
(a paid hosting feature).

## 15. The four interview rounds

Each round has its own route, question format, workflow and evaluation. They share one Sidekick
memory: every attempt writes `TopicPerformance` rows and memory entries, so the next round
recommends work from real evidence.

| Round | Route | Format | Evaluation |
|---|---|---|---|
| 1. Quiz / aptitude | `/rounds/quiz/setup` → `/rounds/quiz/take/:id` → `/rounds/quiz/result/:id` | One MCQ at a time, navigation panel, mark-for-review, countdown, auto-submit | Score, accuracy, topic and difficulty analysis, explanations, adaptive next quiz |
| 2. Coding | `/rounds/coding` → `/rounds/coding/:key` | Problem statement, editor, language select, Run / Submit / Reset, sample + custom input | Real execution verdict: accepted, wrong answer, compilation error, runtime error, time limit; runtime and memory measured per case |
| 3. Technical interview | `/rounds/technical` | Conversational, one question at a time, typed answers, follow-ups | Per-question score, missing points, model answer, overall report |
| 4. HR interview | `/rounds/hr` | Conversational behavioural interview with situational follow-ups | Rubric (clarity, structure, relevance, professionalism, behavioural reasoning), strengths, improvements, suggested answers |

Both preparation modes are available in every round: **resume-based** (questions derived from the
uploaded resume skills, projects and languages) and **general** (chosen domain, topic and
difficulty). Resume mode returns a clear 409 when no resume has been uploaded, instead of quietly
falling back to generic questions.

### Round 1 – assessment workflow

`POST /api/rounds/quiz/start` accepts `category` (`aptitude` / `technical` / `resume` / `mixed`),
`mode`, `subject`, `topic`, `difficulty`, `question_count` and `duration_seconds`, then builds a
paper from `knowledge.py` (aptitude + technical banks) or `knowledge_rounds.py` (resume-derived
items). The paper is persisted, so reloading the page resumes the same quiz. Submission stores
`time_taken_seconds`, `unanswered_count`, `marked_count` and `auto_submitted` alongside the answers,
and returns topic analysis plus the stored adaptive recommendation.

### Round 2 – real execution, never faked

`backend/code_runner.py` runs submissions in a sandbox: a private temporary directory, a wall-clock
timeout, output caps, and no shell interpolation of user code. `coding.judge()` executes every test
case and reports only what happened. Hidden test cases are executed but their input and expected
output are never serialized to the browser. When a toolchain is missing, the API answers 409
("execution unavailable") rather than pretending the code passed. `Run` compares the first sample
case, or reports `ran` for a custom input that has no expected output.

### Rounds 3 and 4 – conversational evaluation

`interviews.py` asks one question at a time, scores each answer with a rubric, and decides whether
to follow up (a weak answer triggers a simpler follow-up) or advance. The technical round weighs
correctness and problem solving; the HR round weighs structure, clarity, relevance and
professionalism, and never claims to measure facial expression or vocal tone — the report carries a
`disclaimer` stating that evaluation is text-based.

### Round API reference (all JWT-protected, user-scoped)

| Method & path | Purpose |
|---|---|
| `GET /api/rounds/quiz/config` | Categories, subjects, topics, difficulties |
| `POST /api/rounds/quiz/start` · `GET /api/rounds/quiz/:id` · `POST /api/rounds/quiz/:id/submit` · `GET /api/rounds/quiz/history` | Assessment lifecycle |
| `GET /api/rounds/coding/languages` · `GET /api/rounds/coding/problems` · `GET /api/rounds/coding/problems/:key` | Catalogue with real toolchain availability |
| `POST /api/rounds/coding/run` · `POST /api/rounds/coding/submit` · `GET /api/rounds/coding/submissions` | Execution, verdict, history |
| `GET /api/rounds/technical/config` · `POST /api/rounds/technical/start` · `GET /api/rounds/technical/:id` · `POST /api/rounds/technical/:id/answer` · `POST /api/rounds/technical/:id/finish` · `GET /api/rounds/technical/history` | Technical interview |
| `GET /api/rounds/hr/config` · `POST /api/rounds/hr/start` · `GET /api/rounds/hr/:id` · `POST /api/rounds/hr/:id/answer` · `POST /api/rounds/hr/:id/finish` · `GET /api/rounds/hr/history` | HR interview |

Every round endpoint enforces ownership: another user's quiz or session id returns 404.

### Database additions

`CodingSubmission` (code, language, status, per-test evidence, runtime, memory) and `RoundQuestion`
(question, rubric, answer, score, feedback, follow-up flag) were added to the existing models.
No existing table or column was renamed or dropped, so earlier Sidekick data stays intact.

### Testing the four rounds

```bash
cd backend && pytest -q tests          # full suite, includes tests/test_rounds.py
```

`tests/test_rounds.py` covers: authentication on every round endpoint, aptitude/technical/resume
generation, timer and auto-submit metadata, topic-level scoring, adaptive re-recommendation after a
poor score, coding catalogue and real execution (accepted, wrong answer, compile error),
technical follow-up behaviour and stored performance, the HR rubric report, resume-mode 409, and
cross-user isolation. Tests assert stored rows and executed output — no hardcoded demo results.

### Round requirement mapping

| Requirement | Implementation |
|---|---|
| Four genuinely different rounds | Separate pages, endpoints, generators and evaluators per round |
| Aptitude / technical / resume MCQs | `knowledge.py`, `knowledge_rounds.py`, `rounds_api.quiz_start` |
| Timer, navigation, mark for review, auto-submit | `AssessmentTake.jsx` + submit metadata in `rounds_api.py` |
| Real code execution with hidden tests | `code_runner.py` sandbox + `coding.judge()` |
| Interactive technical interview with follow-ups | `interviews.py` technical engine |
| Conversational HR interview with rubric | `interviews.py` HR engine + `_evaluate_hr` |
| Resume-based and general modes | `mode` on every round start endpoint |
| Sidekick memory across rounds | `record_activity`, `TopicPerformance`, `set_memory` calls from each round |
