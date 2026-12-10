"""Round 2 - coding assessment: problem bank, real judging and submission history.

Nothing here fabricates a result. A submission is only marked `accepted` after
every test case was actually executed and its stdout matched the expected
output. Hidden cases are executed but never serialised to the candidate.
"""

import json
import re
from datetime import datetime

from models import db, CodingSubmission, TopicPerformance
from code_runner import Sandbox, SandboxUnavailable, classify, language_availability

TOPIC_TAGS = [
    'Arrays', 'Strings', 'Searching', 'Sorting', 'Recursion', 'Hashing',
    'Linked Lists', 'Stack & Queue', 'Trees', 'Dynamic Programming', 'Mathematics',
]

STARTERS = {
    'python': (
        "# Read from stdin and print the answer.\n"
        "import sys\n\n\n"
        "def solve():\n"
        "    data = sys.stdin.read().split()\n"
        "    # TODO: implement the solution\n\n\n"
        "if __name__ == \"__main__\":\n"
        "    solve()\n"
    ),
    'c': (
        "#include <stdio.h>\n#include <stdlib.h>\n\n"
        "int main(void) {\n"
        "    /* Read from stdin and print the answer. */\n"
        "    return 0;\n}\n"
    ),
    'java': (
        "import java.io.*;\nimport java.util.*;\n\n"
        "public class Main {\n"
        "    public static void main(String[] args) throws IOException {\n"
        "        BufferedReader br = new BufferedReader(new InputStreamReader(System.in));\n"
        "        // TODO: implement the solution\n"
        "    }\n}\n"
    ),
}


def _case(stdin, stdout, hidden=False):
    return {'stdin': stdin, 'expected': stdout, 'hidden': hidden}


PROBLEMS = [
    {
        'key': 'array-sum',
        'title': 'Sum of Array Elements',
        'topic': 'Arrays',
        'difficulty': 'Easy',
        'description': (
            'Given an array of N integers, compute the sum of all its elements. '
            'The array may contain negative numbers.'
        ),
        'input_format': 'First line: N. Second line: N space-separated integers.',
        'output_format': 'A single integer, the sum of the array.',
        'constraints': ['1 <= N <= 100000', '-10^9 <= arr[i] <= 10^9'],
        'explanation': 'Traverse the array once, adding each element to a running total.',
        'tests': [
            _case('5\n1 2 3 4 5\n', '15'),
            _case('3\n-1 0 1\n', '0'),
            _case('1\n42\n', '42', True),
            _case('4\n10 20 30 40\n', '100', True),
            _case('6\n-5 -4 -3 -2 -1 0\n', '-15', True),
            _case('2\n1000000000 1000000000\n', '2000000000', True),
        ],
        'solution_python': (
            'import sys\n'
            'd=sys.stdin.read().split()\n'
            'n=int(d[0]);print(sum(int(x) for x in d[1:1+n]))\n'
        ),
    },
    {
        'key': 'max-subarray',
        'title': 'Maximum Subarray Sum',
        'topic': 'Arrays',
        'difficulty': 'Medium',
        'description': (
            'Find the contiguous subarray with the largest sum and print that sum. '
            'The array may be entirely negative, in which case the answer is the '
            'largest single element.'
        ),
        'input_format': 'First line: N. Second line: N integers.',
        'output_format': 'A single integer: the maximum subarray sum.',
        'constraints': ['1 <= N <= 100000', '-10^4 <= arr[i] <= 10^4'],
        'explanation': "Kadane's algorithm: keep a running sum, reset it when it drops below the current element.",
        'tests': [
            _case('9\n-2 1 -3 4 -1 2 1 -5 4\n', '6'),
            _case('5\n-3 -1 -2 -5 -4\n', '-1'),
            _case('1\n7\n', '7', True),
            _case('8\n1 2 3 4 5 6 7 8\n', '36', True),
            _case('6\n-2 -1 -3 -4 -1 -2\n', '-1', True),
            _case('7\n5 -2 3 -1 2 -8 4\n', '7', True),
        ],
        'solution_python': (
            'import sys\n'
            'd=sys.stdin.read().split();n=int(d[0]);a=[int(x) for x in d[1:1+n]]\n'
            'best=cur=a[0]\n'
            'for x in a[1:]:\n'
            '    cur=max(x,cur+x);best=max(best,cur)\n'
            'print(best)\n'
        ),
    },
    {
        'key': 'reverse-string',
        'title': 'Reverse a String',
        'topic': 'Strings',
        'difficulty': 'Easy',
        'description': 'Print the given line of text in reverse order.',
        'input_format': 'A single line containing the string (may include spaces).',
        'output_format': 'The reversed string on one line.',
        'constraints': ['1 <= len(s) <= 10000'],
        'explanation': 'Reversing a sequence swaps the first and last characters, then moves inward.',
        'tests': [
            _case('hello\n', 'olleh'),
            _case('a\n', 'a'),
            _case('ab\n', 'ba', True),
            _case('abcdef\n', 'fedcba', True),
            _case('racecar\n', 'racecar', True),
            _case('hello world\n', 'dlrow olleh', True),
        ],
        'solution_python': 'import sys\nprint(sys.stdin.read().rstrip("\\n")[::-1])\n',
    },
    {
        'key': 'first-unique-char',
        'title': 'First Non-Repeating Character',
        'topic': 'Hashing',
        'difficulty': 'Medium',
        'description': (
            'Given a string of lowercase letters, print the first character that '
            'appears exactly once. If every character repeats, print -1.'
        ),
        'input_format': 'A single line containing lowercase letters only.',
        'output_format': 'The first non-repeating character, or -1.',
        'constraints': ['1 <= len(s) <= 100000'],
        'explanation': 'Count frequencies with a hash map, then scan left to right for the first count of 1.',
        'tests': [
            _case('aabcc\n', 'b'),
            _case('aabb\n', '-1'),
            _case('leetcode\n', 'l', True),
            _case('z\n', 'z', True),
            _case('aabbccd\n', 'd', True),
            _case('abcdabcd\n', '-1', True),
        ],
        'solution_python': (
            'import sys\nfrom collections import Counter\n'
            's=sys.stdin.read().strip()\n'
            'c=Counter(s)\n'
            'print(next((ch for ch in s if c[ch]==1),"-1"))\n'
        ),
    },
    {
        'key': 'binary-search',
        'title': 'Binary Search',
        'topic': 'Searching',
        'difficulty': 'Medium',
        'description': (
            'Given a sorted array and a target value, print the 0-based index of '
            'the target. Print -1 if the target is absent.'
        ),
        'input_format': 'Line 1: N. Line 2: N sorted integers. Line 3: target.',
        'output_format': 'The index of the target, or -1.',
        'constraints': ['1 <= N <= 100000', 'The array is sorted ascending.'],
        'explanation': 'Halve the search range each step: compare the middle element with the target.',
        'tests': [
            _case('5\n1 3 5 7 9\n5\n', '2'),
            _case('4\n2 4 6 8\n9\n', '-1'),
            _case('1\n5\n5\n', '0', True),
            _case('6\n1 2 3 4 5 6\n6\n', '5', True),
            _case('5\n10 20 30 40 50\n10\n', '0', True),
            _case('7\n1 2 3 4 5 6 7\n4\n', '3', True),
        ],
        'solution_python': (
            'import sys\n'
            'd=sys.stdin.read().split();n=int(d[0]);a=[int(x) for x in d[1:1+n]];t=int(d[1+n])\n'
            'lo,hi=0,n-1;ans=-1\n'
            'while lo<=hi:\n'
            '    mid=(lo+hi)//2\n'
            '    if a[mid]==t:\n'
            '        ans=mid;break\n'
            '    elif a[mid]<t: lo=mid+1\n'
            '    else: hi=mid-1\n'
            'print(ans)\n'
        ),
    },
    {
        'key': 'sort-array',
        'title': 'Sort the Array',
        'topic': 'Sorting',
        'difficulty': 'Easy',
        'description': 'Print the given integers in ascending order, separated by single spaces.',
        'input_format': 'First line: N. Second line: N integers.',
        'output_format': 'The N integers sorted ascending, space separated.',
        'constraints': ['1 <= N <= 100000', '-10^9 <= arr[i] <= 10^9'],
        'explanation': 'Any O(N log N) comparison sort works; the judge compares the printed sequence exactly.',
        'tests': [
            _case('5\n5 3 8 1 9\n', '1 3 5 8 9'),
            _case('3\n-1 0 -5\n', '-5 -1 0'),
            _case('1\n7\n', '7', True),
            _case('4\n4 4 2 2\n', '2 2 4 4', True),
            _case('6\n9 8 7 6 5 4\n', '4 5 6 7 8 9', True),
            _case('2\n0 -1\n', '-1 0', True),
        ],
        'solution_python': (
            'import sys\n'
            'd=sys.stdin.read().split();n=int(d[0]);a=sorted(int(x) for x in d[1:1+n])\n'
            'print(" ".join(map(str,a)))\n'
        ),
    },
    {
        'key': 'factorial',
        'title': 'Factorial (Recursion)',
        'topic': 'Recursion',
        'difficulty': 'Easy',
        'description': 'Compute N! where N! = 1 * 2 * ... * N, and 0! = 1.',
        'input_format': 'A single integer N.',
        'output_format': 'The value of N!.',
        'constraints': ['0 <= N <= 12'],
        'explanation': 'factorial(n) = n * factorial(n - 1), with factorial(0) = 1 as the base case.',
        'tests': [
            _case('5\n', '120'),
            _case('0\n', '1'),
            _case('1\n', '1', True),
            _case('3\n', '6', True),
            _case('10\n', '3628800', True),
            _case('12\n', '479001600', True),
        ],
        'solution_python': (
            'import sys\nn=int(sys.stdin.read().split()[0])\n'
            'r=1\nfor i in range(2,n+1): r*=i\nprint(r)\n'
        ),
    },
    {
        'key': 'balanced-brackets',
        'title': 'Balanced Brackets',
        'topic': 'Stack & Queue',
        'difficulty': 'Medium',
        'description': (
            'Given a sequence of brackets ()[]{}, decide whether it is balanced: '
            'every opening bracket is closed by the matching type in the correct order.'
        ),
        'input_format': 'A single line containing only bracket characters.',
        'output_format': 'YES if balanced, otherwise NO.',
        'constraints': ['1 <= len(s) <= 100000'],
        'explanation': 'Push openings onto a stack; on a closer, the stack top must be its matching opener.',
        'tests': [
            _case('()[]{}\n', 'YES'),
            _case('(]\n', 'NO'),
            _case('([{}])\n', 'YES', True),
            _case('(((\n', 'NO', True),
            _case('(){[]}\n', 'YES', True),
            _case(']\n', 'NO', True),
        ],
        'solution_python': (
            'import sys\ns=sys.stdin.read().strip()\n'
            'p={")":"(","]":"[","}":"{"};st=[];ok=True\n'
            'for ch in s:\n'
            '    if ch in "([{": st.append(ch)\n'
            '    elif not st or st.pop()!=p[ch]: ok=False;break\n'
            'print("YES" if ok and not st else "NO")\n'
        ),
    },
    {
        'key': 'fib-dp',
        'title': 'Nth Fibonacci Number',
        'topic': 'Dynamic Programming',
        'difficulty': 'Easy',
        'description': 'Print the Nth Fibonacci number, where fib(0)=0 and fib(1)=1.',
        'input_format': 'A single integer N.',
        'output_format': 'The Nth Fibonacci number.',
        'constraints': ['0 <= N <= 30'],
        'explanation': 'Bottom-up dynamic programming keeps only the last two values, giving O(N) time.',
        'tests': [
            _case('10\n', '55'),
            _case('0\n', '0'),
            _case('1\n', '1', True),
            _case('2\n', '1', True),
            _case('20\n', '6765', True),
            _case('30\n', '832040', True),
        ],
        'solution_python': (
            'import sys\nn=int(sys.stdin.read().split()[0])\n'
            'a,b=0,1\nfor _ in range(n): a,b=b,a+b\nprint(a)\n'
        ),
    },
    {
        'key': 'gcd',
        'title': 'GCD of Two Numbers',
        'topic': 'Mathematics',
        'difficulty': 'Easy',
        'description': 'Print the greatest common divisor of two positive integers.',
        'input_format': 'Two space-separated integers A and B.',
        'output_format': 'A single integer: gcd(A, B).',
        'constraints': ['1 <= A, B <= 10^9'],
        'explanation': "Euclid's algorithm: gcd(a, b) = gcd(b, a mod b) until b is 0.",
        'tests': [
            _case('12 18\n', '6'),
            _case('7 13\n', '1'),
            _case('100 75\n', '25', True),
            _case('1 1\n', '1', True),
            _case('270 192\n', '6', True),
            _case('48 18\n', '6', True),
        ],
        'solution_python': (
            'import sys,math\nd=sys.stdin.read().split()\nprint(math.gcd(int(d[0]),int(d[1])))\n'
        ),
    },
    {
        'key': 'count-primes',
        'title': 'Count Primes Up To N',
        'topic': 'Mathematics',
        'difficulty': 'Medium',
        'description': 'Count how many prime numbers are less than or equal to N.',
        'input_format': 'A single integer N.',
        'output_format': 'The number of primes <= N.',
        'constraints': ['0 <= N <= 100000'],
        'explanation': 'A sieve of Eratosthenes marks multiples of each prime, counting primes in O(N log log N).',
        'tests': [
            _case('10\n', '4'),
            _case('0\n', '0'),
            _case('2\n', '1', True),
            _case('100\n', '25', True),
            _case('1\n', '0', True),
            _case('1000\n', '168', True),
        ],
        'solution_python': (
            'import sys\nn=int(sys.stdin.read().split()[0])\n'
            'if n<2: print(0)\n'
            'else:\n'
            '    s=[True]*(n+1);s[0]=s[1]=False\n'
            '    i=2\n'
            '    while i*i<=n:\n'
            '        if s[i]:\n'
            '            for j in range(i*i,n+1,i): s[j]=False\n'
            '        i+=1\n'
            '    print(sum(s))\n'
        ),
    },
    {
        'key': 'tree-height',
        'title': 'Height of a Binary Tree',
        'topic': 'Trees',
        'difficulty': 'Medium',
        'description': (
            'The tree is given as a parent array: for each node i (1-based), the '
            'value is its parent index, or -1 when node i is the root. Print the '
            'height measured in nodes on the longest root-to-leaf path.'
        ),
        'input_format': 'Line 1: N. Line 2: N integers (parent of each node, 1-based, -1 for root).',
        'output_format': 'A single integer: the height in nodes.',
        'constraints': ['1 <= N <= 100000', 'The input always describes a valid tree.'],
        'explanation': 'Compute each node depth by walking to the root (memoised), then take the maximum depth + 1.',
        'tests': [
            _case('3\n-1 1 1\n', '2'),
            _case('5\n-1 1 2 3 4\n', '5'),
            _case('1\n-1\n', '1', True),
            _case('4\n-1 1 1 2\n', '3', True),
            _case('2\n-1 1\n', '2', True),
            _case('6\n-1 1 1 2 2 3\n', '3', True),
        ],
        'solution_python': (
            'import sys\n'
            'd=sys.stdin.read().split();n=int(d[0]);par=[int(x) for x in d[1:1+n]]\n'
            'memo={}\n'
            'def depth(i):\n'
            '    if i in memo: return memo[i]\n'
            '    if par[i-1]==-1: memo[i]=0\n'
            '    else: memo[i]=depth(par[i-1])+1\n'
            '    return memo[i]\n'
            'print(max(depth(i) for i in range(1,n+1))+1)\n'
        ),
    },
    {
        'key': 'list-cycle',
        'title': 'Detect a Cycle in a Linked List',
        'topic': 'Linked Lists',
        'difficulty': 'Medium',
        'description': (
            'A linked list is given as a next array: for each node i (0-based) the '
            'value is the index of the next node, or -1 if the list ends there. '
            'Decide whether the list contains a cycle.'
        ),
        'input_format': 'Line 1: N. Line 2: N integers (next index or -1).',
        'output_format': 'YES if a cycle exists, otherwise NO.',
        'constraints': ['1 <= N <= 100000'],
        'explanation': "Floyd's tortoise and hare: if a fast and slow pointer meet, a cycle exists.",
        'tests': [
            _case('3\n1 2 -1\n', 'NO'),
            _case('3\n1 2 1\n', 'YES'),
            _case('1\n-1\n', 'NO', True),
            _case('2\n1 -1\n', 'NO', True),
            _case('4\n1 2 3 0\n', 'YES', True),
            _case('4\n1 2 3 -1\n', 'NO', True),
        ],
        'solution_python': (
            'import sys\n'
            'd=sys.stdin.read().split();n=int(d[0]);nxt=[int(x) for x in d[1:1+n]]\n'
            'seen=set();i=0;cyc=False\n'
            'while i!=-1:\n'
            '    if i in seen: cyc=True;break\n'
            '    seen.add(i);i=nxt[i]\n'
            'print("YES" if cyc else "NO")\n'
        ),
    },
]

PROBLEMS_BY_KEY = {p['key']: p for p in PROBLEMS}

# Resume skill -> coding topics, so resume-based mode never invents a language or
# topic the candidate has not listed.
SKILL_TOPIC_MAP = {
    'python': ['Arrays', 'Strings', 'Hashing', 'Dynamic Programming', 'Recursion'],
    'java': ['Arrays', 'Strings', 'Sorting', 'Linked Lists', 'Stack & Queue'],
    'c': ['Arrays', 'Strings', 'Searching', 'Recursion', 'Mathematics'],
    'c++': ['Arrays', 'Sorting', 'Trees', 'Dynamic Programming'],
    'javascript': ['Arrays', 'Strings', 'Hashing'],
    'sql': ['Arrays'],
    'mysql': ['Arrays'],
    'data structures': ['Linked Lists', 'Trees', 'Stack & Queue', 'Arrays'],
    'algorithms': ['Sorting', 'Searching', 'Dynamic Programming', 'Recursion'],
    'machine learning': ['Mathematics', 'Arrays'],
    'artificial intelligence': ['Mathematics', 'Searching'],
    'operating systems': ['Stack & Queue'],
    'networking': ['Strings'],
}


def public_problem(problem, include_tests=False):
    payload = {
        'key': problem['key'],
        'title': problem['title'],
        'topic': problem['topic'],
        'difficulty': problem['difficulty'],
        'description': problem['description'],
        'input_format': problem['input_format'],
        'output_format': problem['output_format'],
        'constraints': problem['constraints'],
        'examples': [
            {'input': t['stdin'], 'output': t['expected']}
            for t in problem['tests'] if not t['hidden']
        ][:2],
        'sample_count': len([t for t in problem['tests'] if not t['hidden']]),
        'test_count': len(problem['tests']),
        'starters': STARTERS,
        'solution_python': problem['solution_python'],
    }
    if include_tests:
        payload['tests'] = [t for t in problem['tests'] if not t['hidden']]
    return payload


def problem_list():
    return [public_problem(p) for p in PROBLEMS]


def topics_from_skills(skills):
    topics, languages = [], []
    for skill in skills or []:
        key = str(skill).strip().lower()
        for mapped in SKILL_TOPIC_MAP.get(key, []):
            if mapped not in topics:
                topics.append(mapped)
        if key in ('python', 'java', 'c', 'c++', 'javascript'):
            languages.append('python' if key == 'python' else key)
    return topics, languages


def recommend_problems(user_id, topics=None, difficulty=None, limit=5, exclude_solved=True):
    """Pick practice problems from stored submission history."""
    rows = CodingSubmission.query.filter_by(user_id=user_id).all()
    solved = {r.problem_key for r in rows if r.status == 'accepted'}
    failed = [r for r in rows if r.status != 'accepted']
    failed_topics = {}
    for row in failed:
        failed_topics[row.topic] = failed_topics.get(row.topic, 0) + 1

    candidates = []
    for problem in PROBLEMS:
        if exclude_solved and problem['key'] in solved:
            continue
        if topics and problem['topic'] not in topics:
            continue
        if difficulty and problem['difficulty'].lower() != difficulty.lower():
            continue
        score = failed_topics.get(problem['topic'], 0) * 10
        if not topics:
            score += 1
        candidates.append((score, problem['key'], problem))

    candidates.sort(key=lambda item: (-item[0], item[1]))
    out = []
    for _, _, problem in candidates[:limit]:
        attempts = [r for r in rows if r.problem_key == problem['key']]
        out.append({
            'key': problem['key'],
            'title': problem['title'],
            'topic': problem['topic'],
            'difficulty': problem['difficulty'],
            'attempts': len(attempts),
            'reason': (
                'You have failed %d attempt(s) on %s problems.' % (failed_topics[problem['topic']], problem['topic'])
                if failed_topics.get(problem['topic']) else
                'Recommended to widen your practice beyond solved problems.'
            ),
        })
    return out


def _normalise(text):
    if text is None:
        return ''
    text = str(text).replace('\r\n', '\n').replace('\r', '\n')
    lines = [line.rstrip() for line in text.split('\n')]
    while lines and lines[-1] == '':
        lines.pop()
    return '\n'.join(lines).strip()


def analyze_code(code, language):
    """Static heuristics only - clearly reported as such, never a score."""
    notes, complexity = [], 'unknown'
    text = code or ''
    loops = re.findall(r'for |while ', text)
    depth = 0
    if language == 'python':
        indents = [len(line) - len(line.lstrip()) for line in text.split('\n')
                   if re.match(r'\s*(for|while) ', line)]
        depth = len(indents) and 1
        if len(indents) > 1 and max(indents) > min(indents):
            depth = 2
    else:
        depth = 1 if len(loops) else 0
        if text.count('{') and len(loops) >= 2 and re.search(r'for[^{]*\{[^}]*for', text, re.S):
            depth = 2
    if depth == 0:
        complexity = 'O(1) - no loops detected'
    elif depth == 1:
        complexity = 'O(N) - single loop level detected'
    else:
        complexity = 'O(N^2) or worse - nested loops detected'

    if re.search(r'def (\w+)', text) and language == 'python':
        names = re.findall(r'def (\w+)', text)
        for name in names:
            if len(re.findall(r'\b%s\s*\(' % re.escape(name), text)) > 1:
                notes.append('Recursion detected in %s().' % name)
                break
    if 'sys.stdin.read()' in text and 'input(' in text:
        notes.append('Mixing bulk reads and input() can desynchronise stdin.')
    if language == 'python' and re.search(r'\bfor \w+ in range\(.*\):\s*\n\s*for ', text):
        notes.append('Nested Python loops - check whether a set/dict can flatten them.')
    if 'print(' in text and language == 'python' and text.count('print(') > 1:
        notes.append('Multiple print() calls: the judge compares the whole output.')
    return {
        'estimated_time_complexity': complexity,
        'space_complexity_hint': 'depends on the data structures you allocate',
        'notes': notes,
        'disclaimer': 'Static heuristics from source text; the verdict comes only from executed test cases.',
    }


def judge(problem, language, code, mode='submit', custom_input=None):
    """Execute real test cases. Returns the observed verdict, never a guess."""
    availability = language_availability()
    if not availability.get(language, {}).get('available'):
        raise SandboxUnavailable(
            'Code execution for %s is unavailable on this server (toolchain not installed).'
            % language
        )

    if mode == 'run':
        if custom_input is not None:
            cases = [{'stdin': custom_input, 'expected': None,
                      'hidden': False, 'label': 'custom input'}]
        else:
            sample = problem['tests'][0]
            cases = [{'stdin': sample['stdin'], 'expected': sample['expected'],
                      'hidden': False, 'label': 'sample 1'}]
    else:
        cases = problem['tests']

    results = []
    passed = 0
    status = 'accepted'
    max_ms = 0.0
    max_kb = 0.0
    with Sandbox(language, code) as sandbox:
        if sandbox.compile_failed:
            compile_log = sandbox.compile_result
            compile_text = (compile_log['stderr'] or compile_log['stdout'])[:4000]
            return {
                'status': 'compilation_error',
                'compile_output': compile_text,
                'error': compile_text or 'Compilation failed.',
                'total': len(cases), 'passed': 0, 'failed': len(cases),
                'cases': [], 'runtime_ms': 0.0, 'memory_kb': 0.0,
            }
        for index, case in enumerate(cases):
            result = sandbox.run(case['stdin'].encode('utf-8'))
            verdict = classify(result)
            max_ms = max(max_ms, result['duration_ms'])
            max_kb = max(max_kb, result['peak_memory_kb'])
            expected = case['expected']
            if verdict == 'ok' and expected is not None:
                if _normalise(result['stdout']) == _normalise(expected):
                    verdict = 'passed'
                else:
                    verdict = 'wrong_answer'
            elif verdict == 'ok':
                verdict = 'ran'
            if verdict == 'passed':
                passed += 1
            elif verdict in ('compilation_error', 'runtime_error', 'time_limit_exceeded',
                             'memory_limit_exceeded', 'wrong_answer'):
                if status == 'accepted':
                    status = verdict
            entry = {
                'index': index + 1,
                'label': case.get('label') or ('sample %d' % (index + 1)),
                'hidden': bool(case.get('hidden')),
                'verdict': verdict,
                'runtime_ms': result['duration_ms'],
                'memory_kb': result['peak_memory_kb'],
            }
            if not case.get('hidden'):
                entry['stdin'] = case['stdin']
                entry['expected'] = expected
                entry['actual'] = result['stdout']
                if result['stderr']:
                    entry['stderr'] = result['stderr'][:2000]
            results.append(entry)

    total = len(cases)
    comparable = sum(1 for case in cases if case.get('expected') is not None)
    if status == 'accepted' and comparable and passed != total:
        status = 'wrong_answer'
    elif status == 'accepted' and not comparable:
        # Custom input runs have nothing to compare against: report what happened.
        status = 'ran'

    error_message = None
    if status in ('runtime_error', 'time_limit_exceeded', 'memory_limit_exceeded'):
        failing = next((c for c in results if c['verdict'] == status), None) or {}
        # Hidden test inputs stay hidden: only the program's own error output is
        # surfaced, with a generic fallback when the failing case was hidden.
        error_message = failing.get('stderr') or {
            'runtime_error': 'The program exited with a non-zero status.',
            'time_limit_exceeded': 'The program exceeded the time limit.',
            'memory_limit_exceeded': 'The program exceeded the memory limit.',
        }[status]
    return {
        'status': status,
        'total': total,
        'passed': passed,
        'failed': total - passed,
        'cases': results,
        'runtime_ms': round(max_ms, 2),
        'memory_kb': round(max_kb, 1),
        'compile_output': None,
        'error': error_message,
    }


def record_submission(user_id, problem, language, code, result, mode='submit'):
    row = CodingSubmission(
        user_id=user_id,
        problem_key=problem['key'],
        problem_title=problem['title'],
        topic=problem['topic'],
        difficulty=problem['difficulty'],
        language=language,
        code=code,
        mode=mode,
        status=result['status'],
        tests_total=result['total'],
        tests_passed=result['passed'],
        tests_failed=result['failed'],
        runtime_ms=result['runtime_ms'],
        memory_kb=result['memory_kb'],
        detail=json.dumps({
            'cases': result['cases'],
            'compile_output': result.get('compile_output'),
        })[:20000],
        created_at=datetime.utcnow(),
    )
    db.session.add(row)
    db.session.commit()
    return row


def record_topic_performance(user_id, problem, result):
    """Feed the coding verdict into the shared topic-performance table."""
    total = max(result['total'], 1)
    accuracy = round(100.0 * result['passed'] / total, 2)
    # Shared topic-performance table: same columns the quiz engine uses so the
    # Sidekick reads one source of truth for weakness detection.
    row = TopicPerformance.query.filter_by(
        user_id=user_id, subject='Coding', topic=problem['topic']
    ).first()
    if row is None:
        row = TopicPerformance(user_id=user_id, subject='Coding', topic=problem['topic'],
                               questions_answered=0, correct_answers=0, attempts=0,
                               accuracy=0.0)
        db.session.add(row)
    row.questions_answered = (row.questions_answered or 0) + total
    row.correct_answers = (row.correct_answers or 0) + result['passed']
    row.attempts = (row.attempts or 0) + 1
    row.accuracy = round(100.0 * row.correct_answers / max(row.questions_answered, 1), 2)
    row.last_difficulty = problem['difficulty'].lower()
    row.last_attempt_at = datetime.utcnow()
    row.updated_at = datetime.utcnow()
    db.session.commit()
    return {'subject': 'Coding', 'topic': problem['topic'], 'accuracy': accuracy}


def submission_payload(row, include_code=False):
    detail = {}
    try:
        detail = json.loads(row.detail or '{}')
    except (TypeError, ValueError):
        detail = {}
    payload = {
        'id': row.id,
        'problem_key': row.problem_key,
        'problem_title': row.problem_title,
        'topic': row.topic,
        'difficulty': row.difficulty,
        'language': row.language,
        'status': row.status,
        'tests_total': row.tests_total,
        'tests_passed': row.tests_passed,
        'tests_failed': row.tests_failed,
        'runtime_ms': row.runtime_ms,
        'memory_kb': row.memory_kb,
        'created_at': row.created_at.isoformat() if row.created_at else None,
        'cases': detail.get('cases') or [],
        'compile_output': detail.get('compile_output'),
    }
    if include_code:
        payload['code'] = row.code
    return payload
