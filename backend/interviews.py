"""Rounds 3 and 4: conversational Technical and HR interviews.

Both rounds share the same persistence (InterviewSession + RoundQuestion) and the
same Sidekick feedback hooks, but they are deliberately different experiences:

* Round 3 (technical) asks concept questions, scores technical correctness from
  required key points, and branches: a weak answer gets a simpler clarification
  on the same topic, a partial answer gets a probe on the missing point, and a
  strong answer escalates to a harder topic.
* Round 4 (HR) asks behavioural questions, scores a STAR-style structure with
  communication/confidence/professionalism dimensions, and follows up on the
  weakest part of the story (missing outcome, no personal ownership, too short).

Scoring is deterministic and explainable: every score lists the points it matched
and the points it missed. No LLM key is required, and nothing is randomised.
"""

import json
import re
from datetime import datetime

import sidekick
from models import db, InterviewSession, RoundQuestion, TopicPerformance, ResumeData

TECH_VOCAB = [
    'python', 'java', 'javascript', 'typescript', 'c++', 'c#', 'c', 'sql', 'mysql',
    'postgresql', 'mongodb', 'flask', 'django', 'react', 'node', 'spring', 'html',
    'css', 'docker', 'kubernetes', 'aws', 'azure', 'git', 'linux', 'tensorflow',
    'pytorch', 'pandas', 'numpy', 'machine learning', 'deep learning', 'nlp',
    'data structures', 'algorithms', 'oop', 'dbms', 'operating systems',
    'computer networks', 'rest api', 'microservices', 'redis', 'kafka',
]

TECH_BANK = [
    {
        'key': 'oop-pillars', 'topic': 'OOP', 'category': 'Programming concepts',
        'difficulty': 'beginner', 'resume_tag': None,
        'question': 'Explain the four pillars of object-oriented programming and why each one matters.',
        'points': [['encapsulation', 'data hiding'], ['abstraction'], ['inheritance'],
                   ['polymorphism', 'many forms']],
        'model': ('Encapsulation bundles data with the methods that operate on it and hides '
                  'internals behind an interface. Abstraction exposes only the essential '
                  'behaviour. Inheritance lets a class reuse and specialise another class. '
                  'Polymorphism lets one interface represent different implementations, so '
                  'the caller does not branch on type.'),
        'followups': {
            'weak': 'Let us take just encapsulation: what problem does it actually solve in a real class you have written?',
            'partial': 'You covered some pillars - which pillar would you use to swap an implementation without changing callers?',
            'strong': 'Good. Now: how does polymorphism interact with inheritance when you override a method?',
        },
    },
    {
        'key': 'oop-poly', 'topic': 'OOP', 'category': 'Programming concepts',
        'difficulty': 'intermediate', 'resume_tag': None,
        'question': 'What is the difference between method overloading and method overriding?',
        'points': [['overloading', 'same name', 'different parameters'],
                   ['compile', 'static'], ['overriding', 'subclass', 'superclass'],
                   ['runtime', 'dynamic', 'virtual']],
        'model': ('Overloading defines several methods with the same name but different '
                  'parameter lists, and the compiler picks one at compile time (static '
                  'dispatch). Overriding redefines a superclass method in a subclass with the '
                  'same signature, and the JVM/VM dispatches to it at runtime based on the '
                  'actual object type.'),
        'followups': {
            'weak': 'Which of the two is resolved at compile time, and why does that matter for a subclass reference?',
            'partial': 'You have the mechanics - can you give an example where overriding changes behaviour through a base-class reference?',
            'strong': 'Correct. What happens if you overload a method and only change the return type?',
        },
    },
    {
        'key': 'oop-abstract', 'topic': 'OOP', 'category': 'Programming concepts',
        'difficulty': 'intermediate', 'resume_tag': 'java',
        'question': 'When would you choose an abstract class over an interface?',
        'points': [['abstract class', 'shared state', 'fields'], ['interface', 'contract', 'capability'],
                   ['multiple inheritance', 'multiple interfaces'], ['default', 'constructor']],
        'model': ('Use an abstract class when related types must share state or a partial '
                  'implementation and a constructor; use an interface when you only need to '
                  'publish a capability that unrelated types can implement, and because a '
                  'class can implement several interfaces but extend only one class.'),
        'followups': {
            'weak': 'Start simpler: what can an abstract class hold that an interface historically could not?',
            'partial': 'Right - now, how does Java 8 default methods blur that line?',
            'strong': 'Good. Which would you pick for a plugin system with unrelated implementations?',
        },
    },
    {
        'key': 'dbms-normal', 'topic': 'DBMS', 'category': 'DBMS',
        'difficulty': 'intermediate', 'resume_tag': 'sql',
        'question': 'Explain database normalization up to third normal form.',
        'points': [['1nf', 'atomic'], ['2nf', 'partial dependency', 'composite key'],
                   ['3nf', 'transitive'], ['redundancy', 'anomaly', 'duplication']],
        'model': ('1NF requires atomic column values with no repeating groups. 2NF removes '
                  'partial dependencies on part of a composite key. 3NF removes transitive '
                  'dependencies, so non-key attributes depend only on the key. The goal is '
                  'eliminating redundancy and update anomalies.'),
        'followups': {
            'weak': 'Just 1NF: what does "atomic value" mean for a column storing "Java, SQL"?',
            'partial': 'Which normal form removes transitive dependencies?',
            'strong': 'Correct. When would you deliberately denormalise a schema?',
        },
    },
    {
        'key': 'dbms-acid', 'topic': 'DBMS', 'category': 'DBMS',
        'difficulty': 'intermediate', 'resume_tag': 'sql',
        'question': 'What does ACID mean in transactions, and which property protects against a crash mid-transfer?',
        'points': [['atomicity', 'all or nothing'], ['consistency'], ['isolation', 'concurrent'],
                   ['durability', 'crash', 'persist']],
        'model': ('Atomicity means the transaction is all-or-nothing; consistency keeps '
                  'constraints valid before and after; isolation keeps concurrent '
                  'transactions from observing each other partially; durability guarantees '
                  'committed data survives a crash. Durability plus atomicity protect a '
                  'transfer that dies halfway.'),
        'followups': {
            'weak': 'If a bank transfer debits one account and the server dies before crediting the other, which property must undo the debit?',
            'partial': 'Good on atomicity - what does isolation actually prevent between two concurrent transfers?',
            'strong': 'Right. What is a phantom read, and which isolation level prevents it?',
        },
    },
    {
        'key': 'sql-join', 'topic': 'SQL', 'category': 'SQL',
        'difficulty': 'beginner', 'resume_tag': 'sql',
        'question': 'What is the difference between an INNER JOIN and a LEFT JOIN?',
        'points': [['inner', 'matching rows only'], ['left', 'all rows', 'left table'],
                   ['null', 'no match']],
        'model': ('INNER JOIN returns only rows where the join condition matches on both '
                  'sides. LEFT JOIN keeps every row from the left table and fills NULLs for '
                  'unmatched right-side columns, which is useful for "users with no orders" '
                  'style questions.'),
        'followups': {
            'weak': 'If you want customers with zero orders, which join do you use?',
            'partial': 'Right - how do you then filter only the unmatched rows?',
            'strong': 'Correct. What does a FULL OUTER JOIN add?',
        },
    },
    {
        'key': 'sql-index', 'topic': 'SQL', 'category': 'SQL',
        'difficulty': 'advanced', 'resume_tag': 'sql',
        'question': 'How does a database index speed up queries, and what is the cost of adding one?',
        'points': [['b-tree', 'b tree', 'index structure', 'lookup'], ['write', 'insert', 'update'],
                   ['space', 'storage'], ['where', 'filter', 'selective']],
        'model': ('An index is usually a B-tree that maps key values to row locations, so a '
                  'selective WHERE clause can seek instead of scanning. The cost is extra '
                  'storage and slower INSERT/UPDATE/DELETE because every index must be '
                  'maintained, so you index the columns you filter and join on.'),
        'followups': {
            'weak': 'What does an index physically store that a full table scan does not have?',
            'partial': 'Good - so why not index every column?',
            'strong': 'Correct. When would a composite index (a, b) still help a query filtering only on b?',
        },
    },
    {
        'key': 'dsa-array-list', 'topic': 'Data Structures', 'category': 'Data Structures and Algorithms',
        'difficulty': 'beginner', 'resume_tag': 'data structures',
        'question': 'Compare an array and a linked list for insertion and access.',
        'points': [['o(1)', 'constant', 'index'], ['shift', 'reallocat', 'contiguous'],
                   ['pointer', 'traverse', 'o(n)']],
        'model': ('An array gives O(1) random access by index because elements are contiguous, '
                  'but inserting in the middle is O(n) due to shifting. A linked list '
                  'inserts/deletes in O(1) when you hold the node, but access is O(n) because '
                  'you must traverse pointers, and it has extra pointer memory overhead.'),
        'followups': {
            'weak': 'Which one gives O(1) access by index, and why?',
            'partial': 'Right - what is the memory cost of the linked list version?',
            'strong': 'Correct. Which would you use for a queue with frequent removals at the head?',
        },
    },
    {
        'key': 'dsa-hash', 'topic': 'Data Structures', 'category': 'Data Structures and Algorithms',
        'difficulty': 'intermediate', 'resume_tag': 'data structures',
        'question': 'How does a hash map handle collisions, and what happens to its performance as load factor grows?',
        'points': [['chaining', 'linked list', 'open addressing', 'probing'],
                   ['resize', 'rehash', 'load factor'], ['o(1)', 'amortised', 'degrade']],
        'model': ('Collisions are handled by chaining (a bucket holds a list of entries) or '
                  'open addressing (probing the next slot). As the load factor grows, chains '
                  'lengthen and lookups degrade from O(1) toward O(n), so the table rehashes '
                  'into a larger array to keep operations amortised O(1).'),
        'followups': {
            'weak': 'What is a collision in a hash map, in one sentence?',
            'partial': 'Good - why does the table need to resize?',
            'strong': 'Correct. What is the worst-case lookup in a hash map, and when does it happen?',
        },
    },
    {
        'key': 'dsa-tree-hash', 'topic': 'Data Structures', 'category': 'Data Structures and Algorithms',
        'difficulty': 'intermediate', 'resume_tag': 'data structures',
        'question': 'When would you use a balanced binary search tree instead of a hash table?',
        'points': [['sorted', 'order', 'range'], ['o(log n)', 'logarithmic'],
                   ['min', 'max', 'successor', 'predecessor']],
        'model': ('Choose a balanced BST when you need ordered operations - range queries, '
                  'min/max, successor/predecessor, or sorted iteration - at O(log n). A hash '
                  'table is faster for pure point lookups but provides no ordering.'),
        'followups': {
            'weak': 'Can a hash table return all keys in sorted order efficiently?',
            'partial': 'Right - name one query a BST answers naturally that a hash table cannot.',
            'strong': 'Good. What keeps a BST balanced, and why does that matter?',
        },
    },
    {
        'key': 'os-process-thread', 'topic': 'Operating Systems', 'category': 'Operating Systems',
        'difficulty': 'intermediate', 'resume_tag': 'operating systems',
        'question': 'What is the difference between a process and a thread?',
        'points': [['memory', 'address space', 'isolat'], ['share', 'shared'],
                   ['context switch', 'overhead', 'cheaper']],
        'model': ('A process has its own isolated address space; a thread is a unit of '
                  'execution inside a process that shares the heap and file descriptors with '
                  'its sibling threads. Threads are cheaper to create and switch, but they '
                  'share memory, so they need synchronisation.'),
        'followups': {
            'weak': 'Which one has its own memory space?',
            'partial': 'Right - so what extra problem do threads introduce?',
            'strong': 'Good. Why is a thread context switch cheaper than a process switch?',
        },
    },
    {
        'key': 'os-deadlock', 'topic': 'Operating Systems', 'category': 'Operating Systems',
        'difficulty': 'advanced', 'resume_tag': 'operating systems',
        'question': 'What are the necessary conditions for a deadlock, and how do you break one?',
        'points': [['mutual exclusion'], ['hold and wait', 'hold'], ['no preemption'],
                   ['circular wait', 'circular'], ['ordering', 'timeout', 'avoid']],
        'model': ('Deadlock needs mutual exclusion, hold-and-wait, no preemption and a '
                  'circular wait. Break it by imposing a global lock ordering (prevents '
                  'circular wait), acquiring all locks up front, allowing preemption, or using '
                  'timeouts/retries.'),
        'followups': {
            'weak': 'What does "circular wait" mean between two threads?',
            'partial': 'You named the conditions - which one is easiest to break in practice?',
            'strong': 'Correct. How would you detect a deadlock in production?',
        },
    },
    {
        'key': 'net-tcp-udp', 'topic': 'Computer Networks', 'category': 'Computer Networks',
        'difficulty': 'intermediate', 'resume_tag': 'computer networks',
        'question': 'When would you pick UDP over TCP?',
        'points': [['connectionless', 'no handshake'], ['reliab', 'retransmit', 'ordered'],
                   ['latency', 'real-time', 'streaming', 'dns']],
        'model': ('UDP is connectionless and does not guarantee delivery, ordering or '
                  'retransmission, so it has lower latency and overhead. It suits real-time '
                  'media, gaming, DNS and telemetry where a late packet is useless anyway. '
                  'TCP is the default when correctness and ordering matter.'),
        'followups': {
            'weak': 'Does UDP guarantee that packets arrive in order?',
            'partial': 'Right - then how do streaming apps cope with lost UDP packets?',
            'strong': 'Good. How does TCP build reliability on top of an unreliable network?',
        },
    },
    {
        'key': 'net-http', 'topic': 'Computer Networks', 'category': 'Computer Networks',
        'difficulty': 'beginner', 'resume_tag': None,
        'question': 'What happens, at a high level, when you type a URL into a browser and press Enter?',
        'points': [['dns', 'resolve', 'ip'], ['tcp', 'handshake', 'tls', 'https'],
                   ['http', 'request'], ['response', 'render', 'status']],
        'model': ('The browser resolves the hostname via DNS, opens a TCP connection (and a '
                  'TLS handshake for HTTPS), sends an HTTP request, receives the response, '
                  'then parses HTML, fetches sub-resources and renders the page.'),
        'followups': {
            'weak': 'Which step turns "example.com" into an IP address?',
            'partial': 'Good - what extra step does HTTPS add before the HTTP request?',
            'strong': 'Correct. What happens if the DNS response is cached and stale?',
        },
    },
    {
        'key': 'prog-recursion', 'topic': 'Programming Concepts', 'category': 'Programming concepts',
        'difficulty': 'beginner', 'resume_tag': 'python',
        'question': 'What makes a recursive function correct, and what causes a stack overflow?',
        'points': [['base case', 'terminat', 'stop'], ['recursive', 'smaller', 'subproblem'],
                   ['stack', 'overflow', 'depth']],
        'model': ('A recursive function needs a base case that terminates the recursion and a '
                  'recursive step that moves toward it on a smaller subproblem. Without a '
                  'reaching base case, or with too deep a chain, the call stack grows until '
                  'it overflows.'),
        'followups': {
            'weak': 'What stops the recursion in a factorial function?',
            'partial': 'Right - so what exactly overflows when the depth is too large?',
            'strong': 'Good. How would you convert a deep recursion into an iterative loop?',
        },
    },
    {
        'key': 'ml-overfit', 'topic': 'AI and Machine Learning', 'category': 'AI and Machine Learning',
        'difficulty': 'intermediate', 'resume_tag': 'machine learning',
        'question': 'What is overfitting, how do you detect it, and how do you reduce it?',
        'points': [['train', 'training accuracy'], ['validation', 'test', 'unseen'],
                   ['regularis', 'regulariz', 'dropout', 'prun'], ['more data', 'simpler model', 'cross-validation']],
        'model': ('Overfitting is memorising training data so training accuracy stays high '
                  'while validation/test performance lags. Detect it by comparing training and '
                  'validation curves. Reduce it with more data, a simpler model, '
                  'regularisation/dropout, early stopping or cross-validation.'),
        'followups': {
            'weak': 'If training accuracy is 99% and validation is 60%, what does that tell you?',
            'partial': 'Right - name two concrete techniques to reduce it.',
            'strong': 'Good. What is the difference between overfitting and a data leakage bug?',
        },
    },
    {
        'key': 'project-deep', 'topic': 'Projects', 'category': 'Project-based',
        'difficulty': 'intermediate', 'resume_tag': None,
        'question': 'Walk me through the most technically challenging part of your resume project and how you solved it.',
        'points': [['problem', 'challenge'], ['approach', 'design', 'solution'],
                   ['trade-off', 'alternative', 'why'], ['result', 'outcome', 'impact']],
        'model': ('Structure it as: the problem and constraints, the options you considered, '
                  'the design you chose and the trade-off you accepted, then the measured '
                  'outcome. Naming a concrete bug or bottleneck makes it credible.'),
        'followups': {
            'weak': 'Pick one component you built and describe its input, processing and output.',
            'partial': 'Good - what trade-off did you consciously accept there?',
            'strong': 'Now: what would you redesign if traffic grew ten times?',
        },
    },
    {
        'key': 'scenario-api', 'topic': 'Scenarios', 'category': 'Real-world technical scenarios',
        'difficulty': 'advanced', 'resume_tag': None,
        'question': 'An API endpoint that was fast last week now takes 4 seconds. How do you debug it?',
        'points': [['log', 'metric', 'monitor', 'trace'], ['query', 'index', 'database', 'n+1'],
                   ['payload', 'data', 'volume'], ['measure', 'profile', 'reproduce', 'bisect']],
        'model': ('Reproduce and measure first, then bisect the request path with logs/traces: '
                  'check recent deploys, DB query plans and indexes, N+1 queries, payload size '
                  'and downstream calls. Fix the measured bottleneck rather than guessing.'),
        'followups': {
            'weak': 'What is the first thing you would measure?',
            'partial': 'Good - how do you confirm the database is the bottleneck?',
            'strong': 'Correct. What would you add so this is caught before users notice?',
        },
    },
]

HR_BANK = [
    {
        'key': 'hr-intro', 'category': 'Tell me about yourself',
        'question': 'Tell me about yourself and what led you to software development.',
        'signals': ['education', 'degree', 'project', 'internship', 'interest', 'passion', 'built'],
        'model': ('A strong answer is 60-90 seconds: who you are (education/background), what '
                  'you have built (one or two concrete projects), what you are good at, and '
                  'why this role is the logical next step.'),
    },
    {
        'key': 'hr-strength', 'category': 'Strengths and weaknesses',
        'question': 'What is your greatest strength, and how has it helped a team you worked in?',
        'signals': ['strength', 'good at', 'strong', 'helped', 'team', 'delivered', 'improved'],
        'model': 'Name one strength, then prove it with a specific situation, your action and the outcome.',
    },
    {
        'key': 'hr-weakness', 'category': 'Strengths and weaknesses',
        'question': 'What is a real weakness you are actively working on?',
        'signals': ['working on', 'improve', 'learn', 'weakness', 'feedback', 'practice'],
        'model': ('Choose a genuine, non-fatal weakness, show the self-awareness, then describe '
                  'the concrete action you are taking and the progress you have made.'),
    },
    {
        'key': 'hr-why-hire', 'category': 'Why should we hire you?',
        'question': 'Why should we hire you over another candidate with similar skills?',
        'signals': ['skills', 'experience', 'project', 'value', 'contribute', 'fit', 'learn fast'],
        'model': 'Match your evidence to the role requirements, show one differentiator, and state the value you would add in the first months.',
    },
    {
        'key': 'hr-why-company', 'category': 'Why do you want to join this company?',
        'question': 'Why do you want to join our company specifically?',
        'signals': ['company', 'product', 'culture', 'mission', 'team', 'role', 'learn'],
        'model': 'Show you researched the company: its product, engineering culture or mission, and connect it to your own goals.',
    },
    {
        'key': 'hr-goals', 'category': 'Career goals',
        'question': 'Where do you see yourself in three to five years?',
        'signals': ['year', 'grow', 'senior', 'lead', 'specialis', 'learn', 'goal'],
        'model': 'Give a direction rather than a job title: the skills you want to deepen, the responsibility you want to take on, and how this role starts that path.',
    },
    {
        'key': 'hr-teamwork', 'category': 'Teamwork',
        'question': 'Describe a time you worked in a team where things did not go smoothly.',
        'signals': ['team', 'we', 'disagree', 'resolve', 'communicat', 'deadline', 'outcome'],
        'model': 'Use STAR: the situation, your responsibility, the specific action you took to unblock the team, and the result.',
    },
    {
        'key': 'hr-leadership', 'category': 'Leadership',
        'question': 'Tell me about a time you led a team or took ownership without being asked.',
        'signals': ['led', 'organis', 'organiz', 'initiative', 'responsible', 'mentor', 'coordinated'],
        'model': 'Show initiative, how you aligned people, and the measurable outcome. Leading does not require a title.',
    },
    {
        'key': 'hr-conflict', 'category': 'Conflict resolution',
        'question': 'Tell me about a disagreement with a teammate and how it was resolved.',
        'signals': ['disagree', 'listen', 'discuss', 'compromise', 'data', 'resolve', 'result'],
        'model': 'Show that you separated the person from the problem, used evidence, listened, and reached a decision that moved the work forward.',
    },
    {
        'key': 'hr-pressure', 'category': 'Handling pressure',
        'question': 'How do you handle a deadline that is clearly at risk?',
        'signals': ['priorit', 'communicat', 'scope', 'plan', 'deadline', 'stakeholder', 'risk'],
        'model': 'Explain how you surface risk early, re-prioritise scope, communicate with stakeholders and protect the most important deliverable.',
    },
    {
        'key': 'hr-failure', 'category': 'Situational questions',
        'question': 'Tell me about a project or task that failed. What did you learn?',
        'signals': ['fail', 'mistake', 'learn', 'changed', 'next time', 'responsib', 'improve'],
        'model': 'Own the mistake without excuses, state what you learned, and show the specific behaviour you changed afterwards.',
    },
    {
        'key': 'hr-situational', 'category': 'Situational questions',
        'question': 'A teammate is not delivering their part two days before a release. What do you do?',
        'signals': ['talk', 'understand', 'help', 'escalate', 'communicat', 'priorit', 'plan'],
        'model': 'Talk to them first to find the blocker, offer concrete help or re-scope, and escalate early enough that the release is still protected.',
    },
    {
        'key': 'hr-project', 'category': 'Project experience',
        'question': 'Which project on your resume are you most proud of, and what was your specific contribution?',
        'signals': ['project', 'built', 'my role', 'contribution', 'technolog', 'result', 'proud'],
        'model': 'Name the project, your precise ownership, the hardest technical decision, and the outcome. Use "I" for your own work.',
    },
    {
        'key': 'hr-internship', 'category': 'Internship experience',
        'question': 'What did you learn from your internship that you could not learn from coursework?',
        'signals': ['internship', 'team', 'real', 'process', 'code review', 'production', 'learn'],
        'model': 'Focus on engineering practice: code review, working in a real codebase, communicating with non-engineers, and shipping under constraints.',
    },
    {
        'key': 'hr-learn', 'category': 'Career goals',
        'question': 'How do you learn a new technology quickly when a project demands it?',
        'signals': ['documentation', 'docs', 'tutorial', 'practice', 'project', 'build', 'learn'],
        'model': 'Describe a repeatable method: read official docs, build a small working example, then apply it to a real task and validate against tests.',
    },
    {
        'key': 'hr-questions', 'category': 'Situational questions',
        'question': 'What questions do you have for us about the role or the team?',
        'signals': ['team', 'role', 'process', 'learn', 'expect', 'growth', 'challenge'],
        'model': 'Ask about the team\'s current challenges, how success is measured in the first six months, and how engineers grow here.',
    },
]

TECH_BY_KEY = {q['key']: q for q in TECH_BANK}
HR_BY_KEY = {q['key']: q for q in HR_BANK}

HEDGES = ['i think', 'maybe', 'not sure', "i'm not sure", 'i guess', 'kind of',
          'sort of', 'probably', 'i believe i', 'somewhat']
DECISIVE = ['i built', 'i led', 'i designed', 'i implemented', 'i resolved', 'i delivered',
            'i decided', 'i owned', 'i coordinated', 'i debugged', 'i tested', 'i measured']
STAR_SITUATION = ['when', 'during', 'last year', 'in my', 'at my', 'while', 'situation']
STAR_TASK = ['responsible', 'my role', 'needed to', 'had to', 'tasked', 'my job']
STAR_ACTION = ['i ', 'i built', 'i wrote', 'i led', 'i talked', 'i asked', 'i designed',
               'i implemented', 'i organised', 'i organized', 'i fixed', 'i tested']
STAR_RESULT = ['result', 'outcome', 'so we', 'finally', 'delivered', 'improved', 'reduced',
               'increased', 'learned', 'shipped', 'led to', 'after that']
SLANG = ['whatever', 'hate', 'can\'t stand', 'lol', 'stuff like that', 'you know']


# --------------------------------------------------------------------------- #
# Resume context (defensive: works regardless of which text column exists)
# --------------------------------------------------------------------------- #
def resume_text(user_id):
    row = ResumeData.query.filter_by(user_id=user_id).first()
    if row is None:
        return ''
    parts = []
    for attr in ('extracted_text', 'resume_text', 'text', 'content', 'raw_text',
                 'summary', 'skills', 'parsed_data', 'analysis', 'file_name'):
        value = getattr(row, attr, None)
        if isinstance(value, str) and value.strip():
            parts.append(value)
    return '\n'.join(parts)[:20000]


def resume_skills(user_id):
    text = resume_text(user_id).lower()
    if not text:
        return []
    return [skill for skill in TECH_VOCAB if skill in text]


def has_resume(user_id):
    return bool(resume_text(user_id).strip())


# --------------------------------------------------------------------------- #
# Shared helpers
# --------------------------------------------------------------------------- #
def _words(text):
    return re.findall(r"[a-zA-Z']+", (text or '').lower())


def _record_topic(user_id, subject, topic, accuracy, difficulty, source):
    row = TopicPerformance.query.filter_by(user_id=user_id, subject=subject, topic=topic).first()
    if row is None:
        row = TopicPerformance(user_id=user_id, subject=subject, topic=topic,
                               questions_answered=0, correct_answers=0, attempts=0,
                               accuracy=0.0)
        db.session.add(row)
    row.questions_answered = (row.questions_answered or 0) + 1
    if accuracy >= 60:
        row.correct_answers = (row.correct_answers or 0) + 1
    row.attempts = (row.attempts or 0) + 1
    row.accuracy = round(
        100.0 * (row.correct_answers or 0) / max(row.questions_answered or 1, 1), 2)
    row.last_difficulty = difficulty
    row.last_attempt_at = datetime.utcnow()
    row.updated_at = datetime.utcnow()
    db.session.commit()
    return row


def _session_questions(user_id, session_id, round_type):
    return (RoundQuestion.query
            .filter_by(user_id=user_id, session_id=session_id, round_type=round_type)
            .order_by(RoundQuestion.order_index).all())


def _owned_session(user_id, session_id, round_type):
    session = InterviewSession.query.filter_by(id=session_id, user_id=user_id).first()
    if session is None:
        raise ValueError('Interview session not found')
    expected = 'Technical' if round_type == 'technical' else 'HR'
    if (session.interview_type or '') != expected:
        raise ValueError('Session does not belong to this round')
    return session


# --------------------------------------------------------------------------- #
# Round 3 - technical evaluation
# --------------------------------------------------------------------------- #
def _evaluate_technical(question, answer):
    text = (answer or '').lower()
    words = _words(answer)
    matched, missing = [], []
    for point in question['points']:
        if any(alias in text for alias in point):
            matched.append(point[0])
        else:
            missing.append(point[0])

    total_points = max(len(question['points']), 1)
    coverage = len(matched) / total_points

    example_markers = ['for example', 'e.g', 'such as', 'in my project', 'instance']
    reasoning_markers = ['because', 'therefore', 'so that', 'which means', 'as a result', 'trade-off', 'tradeoff']
    has_example = any(marker in text for marker in example_markers)
    has_reasoning = any(marker in text for marker in reasoning_markers)

    correctness = round(coverage * 10, 1)
    understanding = round(min(10, coverage * 8 + (2 if len(matched) >= 2 else 0)), 1)
    clarity = 3.0
    if len(words) >= 15:
        clarity += 2.5
    if len(words) >= 35:
        clarity += 1.5
    if has_example:
        clarity += 1.5
    if has_reasoning:
        clarity += 1.5
    clarity = round(min(10, clarity), 1)
    relevance = round(min(10, 4 + coverage * 6), 1) if matched else (2.0 if words else 0.0)
    problem_solving = round(min(10, 3 + (3 if has_reasoning else 0) +
                                (2 if has_example else 0) + coverage * 2), 1)

    score = round(0.45 * correctness + 0.2 * understanding + 0.15 * clarity +
                  0.1 * relevance + 0.1 * problem_solving, 1)
    if len(words) < 6:
        score = min(score, 2.0)
    elif len(words) < 12:
        score = min(score, 4.0)
    score = max(0.0, min(10.0, score))

    rubric = {
        'technical_correctness': correctness,
        'concept_understanding': understanding,
        'explanation_clarity': clarity,
        'relevance': relevance,
        'problem_solving': problem_solving,
    }

    if score < 5:
        band, verdict = 'weak', 'This answer missed most of the expected points.'
    elif score < 7.5:
        band, verdict = 'partial', 'Partially correct - some key points were missing.'
    else:
        band, verdict = 'strong', 'Strong answer that covered the expected points.'

    feedback = verdict
    if missing:
        feedback += ' Missing: %s.' % ', '.join(missing[:4])
    if len(words) < 12:
        feedback += ' The answer was too short to demonstrate understanding.'
    if not has_reasoning:
        feedback += ' Add the reasoning ("because ...") rather than only naming terms.'

    return {
        'score': score,
        'max_score': 10,
        'band': band,
        'rubric': rubric,
        'matched_points': matched,
        'missing_points': missing,
        'feedback': feedback,
        'improved_answer': question['model'],
        'follow_up': question['followups'].get(band),
    }


def _pick_technical_question(user_id, mode, domain, difficulty, asked_keys, topic=None,
                             difficulty_override=None):
    pool = TECH_BANK
    if domain:
        domain_pool = [q for q in pool if q['topic'].lower() == str(domain).lower()]
        if domain_pool:
            pool = domain_pool
    if mode == 'resume':
        skills = resume_skills(user_id)
        tagged = [q for q in pool if q['resume_tag'] and q['resume_tag'] in skills]
        project = [q for q in pool if q['category'] == 'Project-based']
        if tagged or project:
            pool = tagged + project
        else:
            raise ValueError(
                'Resume-based mode needs a resume with recognised technologies. '
                'Upload a resume or switch to General mode.'
            )
    if topic:
        same_topic = [q for q in pool if q['topic'] == topic]
        if same_topic:
            pool = same_topic
    if difficulty_override:
        pool = sorted(pool, key=lambda q: 0 if q['difficulty'] == difficulty_override else 1)
    elif difficulty:
        pool = sorted(pool, key=lambda q: 0 if q['difficulty'] == difficulty else 1)

    weak = {row['topic']: row['accuracy'] for row in sidekick.weak_topics(user_id, 'Technical Interview')}
    ordered = sorted(pool, key=lambda q: (weak.get(q['topic'], 100), q['key']))
    for question in ordered:
        if question['key'] not in asked_keys:
            return question
    return None


# --------------------------------------------------------------------------- #
# Round 4 - HR evaluation
# --------------------------------------------------------------------------- #
def _evaluate_hr(question, answer):
    text = (answer or '').lower()
    words = _words(answer)
    word_count = len(words)

    signals = question.get('signals') or []
    hit_signals = [s for s in signals if s in text]
    relevance = round(min(10, 3 + 7 * (len(hit_signals) / max(len(signals), 1))), 1) if word_count else 0.0

    star = {
        'situation': any(marker in text for marker in STAR_SITUATION),
        'task': any(marker in text for marker in STAR_TASK),
        'action': any(marker in text for marker in STAR_ACTION),
        'result': any(marker in text for marker in STAR_RESULT) or bool(re.search(r'\d+%|\d+ (users|days|weeks|people)', text)),
    }
    star_hits = sum(1 for value in star.values() if value)
    structure = round(2 + star_hits * 2, 1)

    hedge_count = sum(text.count(hedge) for hedge in HEDGES)
    decisive_count = sum(text.count(verb) for verb in DECISIVE)
    confidence = 5.0 + min(3.0, decisive_count * 1.0) - min(3.5, hedge_count * 1.2)
    if re.search(r'\d', text):
        confidence += 0.5
    confidence = round(max(0.0, min(10.0, confidence)), 1)

    clarity = 3.0
    if word_count >= 25:
        clarity += 3.0
    if word_count >= 60:
        clarity += 1.5
    if star_hits >= 3:
        clarity += 1.0
    if hedge_count == 0:
        clarity += 1.0
    clarity = round(min(10, clarity), 1)

    slang_hits = sum(1 for word in SLANG if word in text)
    professionalism = round(max(0.0, 9.5 - slang_hits * 2.0), 1) if word_count else 0.0

    reasoning = 3.0
    if any(marker in text for marker in ('because', 'so that', 'as a result', 'which meant')):
        reasoning += 3.0
    if star['result']:
        reasoning += 2.0
    if star['action']:
        reasoning += 2.0
    reasoning = round(min(10, reasoning), 1)

    rubric = {
        'communication_clarity': clarity,
        'confidence_indicators': confidence,
        'relevance': relevance,
        'answer_structure': structure,
        'professionalism': professionalism,
        'behavioural_reasoning': reasoning,
    }
    score = round(sum(rubric.values()) / len(rubric), 1)
    if word_count < 8:
        score = min(score, 2.0)

    gaps = []
    if not star['result']:
        gaps.append('no outcome/result')
    if not star['action']:
        gaps.append('no specific personal action')
    if word_count < 25:
        gaps.append('answer too short')
    if hedge_count >= 2:
        gaps.append('hedging language reduces confidence')
    if not star['situation']:
        gaps.append('no concrete situation')

    follow_up = None
    if not star['result']:
        follow_up = 'What was the measurable outcome of that? Try to name a result, number or what changed.'
    elif not star['action']:
        follow_up = 'What was your personal contribution specifically, as opposed to the team\'s?'
    elif word_count < 25:
        follow_up = 'Could you make that concrete with one specific example from your experience?'
    elif score >= 8:
        follow_up = 'How would you handle that differently if a senior teammate disagreed with your approach?'

    band = 'strong' if score >= 7.5 else 'partial' if score >= 5 else 'weak'
    feedback = {
        'strong': 'Well-structured, relevant answer with clear ownership.',
        'partial': 'Relevant, but the structure or evidence is incomplete.',
        'weak': 'The answer needs a clearer situation, action and outcome.',
    }[band]
    if gaps:
        feedback += ' Improve: %s.' % ', '.join(gaps[:3])

    return {
        'score': score,
        'max_score': 10,
        'band': band,
        'rubric': rubric,
        'star': star,
        'signals': hit_signals,
        'gaps': gaps,
        'feedback': feedback,
        'improved_answer': question['model'],
        'follow_up': follow_up,
        'confidence_note': (
            'Confidence is inferred only from the written answer (hedging vs decisive '
            'phrasing). This app does not analyse voice or facial expression.'
        ),
    }


def _pick_hr_question(user_id, mode, asked_keys, category=None):
    pool = HR_BANK
    if category:
        same = [q for q in pool if q['category'] == category]
        if same:
            pool = same
    if mode == 'resume':
        resume_only = [q for q in pool if q['key'] in ('hr-project', 'hr-internship')]
        others = [q for q in pool if q['key'] not in ('hr-project', 'hr-internship')]
        if not has_resume(user_id) and all(q['key'] in asked_keys for q in resume_only):
            raise ValueError('Resume-based HR mode needs an uploaded resume.')
        pool = resume_only + others if any(q['key'] not in asked_keys for q in resume_only) else others
    for question in pool:
        if question['key'] not in asked_keys:
            return question
    return None


# --------------------------------------------------------------------------- #
# Session flow
# --------------------------------------------------------------------------- #
def _question_payload(row):
    rubric = {}
    try:
        rubric = json.loads(row.rubric_json or '{}')
    except (TypeError, ValueError):
        rubric = {}
    return {
        'id': row.id,
        'order_index': row.order_index,
        'question': row.question_text,
        'topic': row.topic,
        'category': row.category,
        'difficulty': row.difficulty,
        'source': row.source,
        'is_follow_up': bool(row.is_follow_up),
        'answered': bool(row.answer_text),
        'answer': row.answer_text,
        'score': row.score,
        'max_score': row.max_score or 10,
        'rubric': rubric,
        'feedback': row.feedback,
        'improved_answer': row.improved_answer,
    }


def start_session(user_id, round_type, mode='general', domain=None, difficulty=None,
                  max_questions=8):
    if round_type not in ('technical', 'hr'):
        raise ValueError('Unknown round')
    if mode not in ('general', 'resume'):
        raise ValueError('mode must be general or resume')
    if mode == 'resume' and not has_resume(user_id):
        raise ValueError(
            'Resume-based mode needs an uploaded resume. Upload one on the dashboard or '
            'switch to General mode.'
        )

    session = InterviewSession(
        user_id=user_id,
        interview_type='Technical' if round_type == 'technical' else 'HR',
        interview_mode=mode,
        domain=domain,
        difficulty=difficulty or 'intermediate',
        started_at=datetime.utcnow(),
    )
    db.session.add(session)
    db.session.commit()

    if round_type == 'technical':
        question = _pick_technical_question(user_id, mode, domain, difficulty, set())
    else:
        question = _pick_hr_question(user_id, mode, set())
    if question is None:
        raise ValueError('No questions are available for that configuration.')

    row = RoundQuestion(
        session_id=session.id, user_id=user_id, round_type=round_type,
        order_index=1, question_key=question['key'],
        question_text=question['question'],
        topic=question.get('topic') or question.get('category'),
        category=question.get('category'),
        difficulty=question.get('difficulty', difficulty or 'intermediate'),
        source=mode,
    )
    db.session.add(row)
    db.session.commit()

    return payload(user_id, session.id, round_type, max_questions=max_questions)


def payload(user_id, session_id, round_type, max_questions=8):
    session = _owned_session(user_id, session_id, round_type)
    rows = _session_questions(user_id, session.id, round_type)
    answered = [r for r in rows if r.answer_text]
    current = next((r for r in rows if not r.answer_text), None)
    report = None
    try:
        report = json.loads(session.report_json) if session.report_json else None
    except (TypeError, ValueError):
        report = None
    return {
        'session_id': session.id,
        'round': round_type,
        'mode': session.interview_mode,
        'domain': session.domain,
        'difficulty': session.difficulty,
        'started_at': session.started_at.isoformat() if session.started_at else None,
        'completed': bool(session.completed_at),
        'max_questions': max_questions,
        'answered_count': len(answered),
        'current_question': _question_payload(current) if current else None,
        'history': [_question_payload(r) for r in answered],
        'overall_score': session.performance_score,
        'report': report,
        'resume_skills': resume_skills(user_id) if session.interview_mode == 'resume' else [],
    }


def answer(user_id, session_id, round_type, answer_text, max_questions=8):
    if not (answer_text or '').strip():
        raise ValueError('Please type an answer before submitting.')
    session = _owned_session(user_id, session_id, round_type)
    if session.completed_at:
        raise ValueError('This interview is already completed.')

    rows = _session_questions(user_id, session.id, round_type)
    current = next((r for r in rows if not r.answer_text), None)
    if current is None:
        raise ValueError('There is no open question to answer.')

    if round_type == 'technical':
        bank = TECH_BY_KEY.get(current.question_key)
        evaluation = _evaluate_technical(bank or TECH_BANK[0], answer_text)
    else:
        bank = HR_BY_KEY.get(current.question_key)
        evaluation = _evaluate_hr(bank or HR_BANK[0], answer_text)

    current.answer_text = answer_text.strip()[:8000]
    current.score = evaluation['score']
    current.max_score = evaluation['max_score']
    current.rubric_json = json.dumps(evaluation['rubric'])
    current.matched_points = json.dumps(evaluation.get('matched_points') or evaluation.get('signals') or [])
    current.missing_points = json.dumps(evaluation.get('missing_points') or evaluation.get('gaps') or [])
    current.improved_answer = evaluation['improved_answer']
    current.feedback = evaluation['feedback']
    current.answered_at = datetime.utcnow()
    db.session.commit()

    subject = 'Technical Interview' if round_type == 'technical' else 'HR Interview'
    topic = current.topic or current.category or 'General'
    _record_topic(user_id, subject, topic, evaluation['score'] * 10,
                  current.difficulty, round_type)

    asked_keys = {r.question_key for r in rows}
    next_row = None
    finished = False

    if len(rows) >= max_questions:
        finished = True
    elif round_type == 'technical':
        follow_text = evaluation.get('follow_up')
        if evaluation['band'] != 'strong' and follow_text:
            next_row = RoundQuestion(
                session_id=session.id, user_id=user_id, round_type=round_type,
                order_index=len(rows) + 1, question_key=current.question_key,
                question_text=follow_text,
                topic=current.topic, category=current.category,
                difficulty=current.difficulty, source=session.interview_mode,
                is_follow_up=True,
            )
        else:
            harder = 'advanced' if evaluation['band'] == 'strong' else None
            question = _pick_technical_question(
                user_id, session.interview_mode, session.domain, session.difficulty,
                asked_keys, difficulty_override=harder)
            if question is None:
                finished = True
            else:
                next_row = RoundQuestion(
                    session_id=session.id, user_id=user_id, round_type=round_type,
                    order_index=len(rows) + 1, question_key=question['key'],
                    question_text=question['question'], topic=question['topic'],
                    category=question['category'],
                    difficulty=question.get('difficulty', 'intermediate'),
                    source=session.interview_mode,
                )
    else:
        follow_text = evaluation.get('follow_up')
        if follow_text and len(rows) < max_questions - 1:
            next_row = RoundQuestion(
                session_id=session.id, user_id=user_id, round_type=round_type,
                order_index=len(rows) + 1, question_key=current.question_key,
                question_text=follow_text, topic=current.topic,
                category=current.category, difficulty=current.difficulty,
                source=session.interview_mode, is_follow_up=True,
            )
        else:
            question = _pick_hr_question(user_id, session.interview_mode, asked_keys)
            if question is None:
                finished = True
            else:
                next_row = RoundQuestion(
                    session_id=session.id, user_id=user_id, round_type=round_type,
                    order_index=len(rows) + 1, question_key=question['key'],
                    question_text=question['question'],
                    topic=question['category'], category=question['category'],
                    difficulty='intermediate', source=session.interview_mode,
                )

    if next_row is not None:
        db.session.add(next_row)
        db.session.commit()

    if finished:
        finalize(user_id, session.id, round_type)

    state = payload(user_id, session.id, round_type, max_questions=max_questions)
    state['evaluation'] = evaluation
    state['just_answered'] = _question_payload(current)
    state['finished'] = bool(state['completed'])
    return state


def finalize(user_id, session_id, round_type):
    session = _owned_session(user_id, session_id, round_type)
    rows = [r for r in _session_questions(user_id, session.id, round_type) if r.answer_text]
    if not rows:
        raise ValueError('No answers to evaluate yet.')

    scores = [r.score or 0 for r in rows]
    overall = round(sum(scores) / len(scores), 2)

    rubric_totals, rubric_counts = {}, {}
    for row in rows:
        try:
            rubric = json.loads(row.rubric_json or '{}')
        except (TypeError, ValueError):
            rubric = {}
        for key, value in rubric.items():
            rubric_totals[key] = rubric_totals.get(key, 0) + float(value or 0)
            rubric_counts[key] = rubric_counts.get(key, 0) + 1
    rubric_avg = {k: round(rubric_totals[k] / rubric_counts[k], 1) for k in rubric_totals}

    ordered = sorted(rubric_avg.items(), key=lambda kv: kv[1], reverse=True)
    strengths = ['%s (%.1f/10)' % (k.replace('_', ' '), v) for k, v in ordered[:2]]
    improvements = ['%s (%.1f/10)' % (k.replace('_', ' '), v) for k, v in ordered[-2:]]

    weakest_rows = sorted(rows, key=lambda r: r.score or 0)[:2]
    topic_notes = ['%s: %.1f/10' % (r.topic or r.category or 'General', r.score or 0)
                   for r in weakest_rows]

    subject = 'Technical Interview' if round_type == 'technical' else 'HR Interview'
    report = {
        'round': round_type,
        'mode': session.interview_mode,
        'overall_score': overall,
        'max_score': 10,
        'band': sidekick.band_label(overall * 10),
        'questions_answered': len(rows),
        'rubric': rubric_avg,
        'strengths': strengths,
        'improvements': improvements,
        'weak_questions': topic_notes,
        'per_question': [_question_payload(r) for r in rows],
        'recommendations': [
            'Practise the weakest dimension (%s) in the next %s round.' % (
                improvements[0].split(' (')[0], round_type.upper() if round_type == 'hr' else 'technical'),
            'Re-answer "%s" using the suggested answer as a structure.' % (
                weakest_rows[0].question_text[:90] if weakest_rows else 'the weakest question'),
        ],
        'disclaimer': (
            'Scores come from a deterministic rubric over the written answer text. '
            'Voice tone and facial expression are not measured.'
            if round_type == 'hr' else
            'Scores come from required key-point coverage and explanation quality in the '
            'written answer, not from an opaque model opinion.'
        ),
    }

    session.completed_at = datetime.utcnow()
    session.performance_score = overall
    session.performance_class = sidekick.band_label(overall * 10)
    session.rubric = json.dumps(rubric_avg)
    session.report_json = json.dumps(report)
    session.strong_areas = json.dumps([r.topic for r in rows if (r.score or 0) >= 7.5][:5])
    session.weak_areas = json.dumps([r.topic for r in rows if (r.score or 0) < 5][:5])
    if session.started_at:
        session.duration_seconds = int((datetime.utcnow() - session.started_at).total_seconds())
    db.session.commit()

    sidekick.set_memory(
        user_id, 'interview_performance',
        'last_%s_interview' % round_type,
        'Latest %s interview scored %.1f/10 across %d questions.' % (
            round_type.upper() if round_type == 'hr' else 'technical', overall, len(rows)),
        topic=subject, source='interview')
    for row in weakest_rows:
        if (row.score or 0) < 6 and row.topic:
            sidekick.set_memory(
                user_id, 'weak_area', 'weak:%s:%s' % (round_type, row.topic),
                'Scored %.1f/10 on %s in the %s interview.' % (
                    row.score, row.topic, round_type),
                topic=row.topic, source='interview', confidence=0.7)
    return report


def session_list(user_id, round_type):
    expected = 'Technical' if round_type == 'technical' else 'HR'
    rows = (InterviewSession.query
            .filter_by(user_id=user_id, interview_type=expected)
            .order_by(InterviewSession.started_at.desc()).limit(20).all())
    return [{
        'id': r.id,
        'started_at': r.started_at.isoformat() if r.started_at else None,
        'completed': bool(r.completed_at),
        'score': r.performance_score,
        'mode': r.interview_mode,
        'domain': r.domain,
    } for r in rows]
