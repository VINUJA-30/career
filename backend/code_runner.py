"""Isolated, resource-limited code execution for the coding round.

Design notes (why this is safe enough to run untrusted candidate code):

* The submitted program never runs inside the Flask process. It is compiled and
  executed in a *child* process created with fork/exec.
* Every child gets hard kernel limits before exec: CPU seconds, address space,
  file size, core dump and process count, plus a wall-clock deadline enforced by
  the parent that kills the whole process group.
* The child runs in its own session (setsid), inside a throwaway temp directory,
  with a minimal environment (no inherited secrets from the server process) and
  no shell interpretation of the submitted code.
* Output is captured to files with a hard read cap, so a program printing
  forever cannot exhaust server memory.

This is process-level isolation inside the already non-root, seccomp-filtered
container - not a virtual machine. `describe_isolation()` reports exactly that,
so the API never over-claims the sandbox.
"""

import os
import resource
import shutil
import signal
import sys
import tempfile
import time

MAX_OUTPUT_BYTES = 64 * 1024
CPU_SECONDS = 5
WALL_TIMEOUT = 10.0
COMPILE_TIMEOUT = 25.0
MEMORY_BYTES = 256 * 1024 * 1024
FSIZE_BYTES = 4 * 1024 * 1024
MAX_PROCESSES = 64


class SandboxUnavailable(RuntimeError):
    """Raised when no safe runtime exists for the requested language."""


def _python_argv():
    return [sys.executable or '/usr/local/bin/python3', '-I', '-B', 'main.py']


LANGUAGES = {
    'python': {
        'label': 'Python 3',
        'source': 'main.py',
        # Python is interpreted, but a syntax error must still be reported as a
        # compilation error instead of a runtime failure, so the source is
        # byte-compiled first (no execution happens at this step).
        'compiled': True,
        'compile': [sys.executable or '/usr/local/bin/python3', '-B', '-m', 'py_compile', 'main.py'],
        'run': _python_argv,
        'tool': 'python3',
    },
    'c': {
        'label': 'C (gcc)',
        'source': 'main.c',
        'compiled': True,
        'compile': ['gcc', '-O2', '-std=c11', '-o', 'main', 'main.c'],
        'run': ['./main'],
        'tool': 'gcc',
    },
    'java': {
        'label': 'Java (OpenJDK)',
        'source': 'Main.java',
        'compiled': True,
        'compile': ['javac', '-encoding', 'UTF-8', 'Main.java'],
        'run': ['java', '-XX:+UseSerialGC', '-Xmx128m', 'Main'],
        'tool': 'javac',
    },
}


def _tool_present(name):
    return shutil.which(name) is not None


def language_availability():
    """Report each language with the toolchain actually detected right now."""
    out = {}
    for key, spec in LANGUAGES.items():
        if key == 'python':
            ok = bool(sys.executable) and os.path.exists(sys.executable or '')
            tool = sys.executable
        else:
            ok = _tool_present(spec['tool'])
            if key == 'java':
                ok = ok and _tool_present('java')
            tool = shutil.which(spec['tool'])
        out[key] = {
            'key': key,
            'label': spec['label'],
            'available': bool(ok),
            'toolchain': tool,
        }
    return out


def available_languages():
    return [k for k, v in language_availability().items() if v['available']]


def describe_isolation():
    return {
        'model': 'child process with kernel resource limits',
        'cpu_limit_seconds': CPU_SECONDS,
        'wall_timeout_seconds': WALL_TIMEOUT,
        'memory_limit_mb': MEMORY_BYTES // (1024 * 1024),
        'network': 'container egress policy (no direct socket broker)',
        'filesystem': 'throwaway temp directory, non-root user',
        'note': (
            'Process-level sandbox: rlimits + process-group kill inside the '
            'non-root container. It is not a hardware virtual machine.'
        ),
    }


def _child_limits(cpu_seconds, memory_bytes):
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
    resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    resource.setrlimit(resource.RLIMIT_FSIZE, (FSIZE_BYTES, FSIZE_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        resource.setrlimit(resource.RLIMIT_NPROC, (MAX_PROCESSES, MAX_PROCESSES))
    except (ValueError, OSError):  # pragma: no cover - platform dependent
        pass


def _execute(argv, cwd, stdin_bytes=b'', timeout=WALL_TIMEOUT,
             cpu_seconds=CPU_SECONDS, memory_bytes=MEMORY_BYTES):
    """fork/exec a program with limits and return its observed result."""
    stdin_path = os.path.join(cwd, '.stdin')
    stdout_path = os.path.join(cwd, '.stdout')
    stderr_path = os.path.join(cwd, '.stderr')
    with open(stdin_path, 'wb') as handle:
        handle.write(stdin_bytes or b'')

    in_fd = os.open(stdin_path, os.O_RDONLY)
    out_fd = os.open(stdout_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    err_fd = os.open(stderr_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

    env = {
        'PATH': '/usr/local/bin:/usr/bin:/bin',
        'HOME': cwd,
        'TMPDIR': cwd,
        'LANG': 'C.UTF-8',
        'LC_ALL': 'C.UTF-8',
        'PYTHONIOENCODING': 'utf-8',
        'PYTHONDONTWRITEBYTECODE': '1',
    }

    started = time.monotonic()
    pid = os.fork()
    if pid == 0:  # pragma: no cover - child branch
        try:
            os.setsid()
            os.dup2(in_fd, 0)
            os.dup2(out_fd, 1)
            os.dup2(err_fd, 2)
            for fd in (in_fd, out_fd, err_fd):
                if fd > 2:
                    os.close(fd)
            os.chdir(cwd)
            _child_limits(cpu_seconds, memory_bytes)
            os.execve(argv[0], argv, env)
        except Exception:
            os._exit(127)

    for fd in (in_fd, out_fd, err_fd):
        os.close(fd)

    timed_out = False
    deadline = started + timeout
    status = 0
    usage = None
    while True:
        wpid, status, usage = os.wait4(pid, os.WNOHANG)
        if wpid == pid:
            break
        if time.monotonic() > deadline:
            timed_out = True
            try:
                os.killpg(pid, signal.SIGKILL)
            except OSError:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            wpid, status, usage = os.wait4(pid, 0)
            break
        time.sleep(0.005)

    duration_ms = round((time.monotonic() - started) * 1000, 2)

    def _read(path):
        try:
            with open(path, 'rb') as handle:
                data = handle.read(MAX_OUTPUT_BYTES + 1)
        except OSError:
            return ''
        truncated = len(data) > MAX_OUTPUT_BYTES
        text = data[:MAX_OUTPUT_BYTES].decode('utf-8', 'replace')
        if truncated:
            text += '\n... output truncated ...'
        return text

    stdout = _read(stdout_path)
    stderr = _read(stderr_path)
    exit_code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -1
    term_signal = os.WTERMSIG(status) if os.WIFSIGNALED(status) else None
    peak_kb = float(getattr(usage, 'ru_maxrss', 0) or 0)

    return {
        'exit_code': exit_code,
        'signal': term_signal,
        'stdout': stdout,
        'stderr': stderr,
        'duration_ms': duration_ms,
        'peak_memory_kb': round(peak_kb, 1),
        'timed_out': timed_out,
    }


def _looks_like_memory_error(result):
    blob = (result.get('stderr') or '') + (result.get('stdout') or '')
    markers = ('MemoryError', 'std::bad_alloc', 'Cannot allocate memory',
               'OutOfMemoryError', 'bad_alloc')
    return any(marker in blob for marker in markers)


class Sandbox:
    """Compile once, then run the same program against many inputs."""

    def __init__(self, language, code, cpu_seconds=CPU_SECONDS, memory_bytes=MEMORY_BYTES):
        if language not in LANGUAGES:
            raise SandboxUnavailable('Unsupported language: %s' % language)
        spec = LANGUAGES[language]
        if language == 'python':
            if not (sys.executable and os.path.exists(sys.executable)):
                raise SandboxUnavailable('Python runtime is not installed on this server.')
        else:
            missing = [t for t in ([spec['tool'], 'java'] if language == 'java' else [spec['tool']])
                       if not _tool_present(t)]
            if missing:
                raise SandboxUnavailable(
                    'No %s toolchain is installed on this server (%s), so %s code '
                    'cannot be compiled or executed here.' % (
                        spec['label'], ', '.join(missing), spec['label'])
                )
        self.language = language
        self.spec = spec
        self.cpu_seconds = cpu_seconds
        self.memory_bytes = memory_bytes
        self.dir = tempfile.mkdtemp(prefix='cc-sandbox-')
        self.compile_result = None
        source_path = os.path.join(self.dir, spec['source'])
        with open(source_path, 'w', encoding='utf-8') as handle:
            handle.write(code)
        if spec['compiled']:
            self.compile_result = _execute(
                spec['compile'], self.dir, b'',
                timeout=COMPILE_TIMEOUT, cpu_seconds=int(COMPILE_TIMEOUT),
                memory_bytes=1024 * 1024 * 1024,
            )

    @property
    def compile_failed(self):
        return bool(self.compile_result and self.compile_result['exit_code'] != 0)

    def run(self, stdin_bytes=b'', timeout=WALL_TIMEOUT):
        if self.compile_failed:
            return None
        argv = self.spec['run']()
        return _execute(argv, self.dir, stdin_bytes, timeout=timeout,
                        cpu_seconds=self.cpu_seconds, memory_bytes=self.memory_bytes)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def classify(result):
    """Map a raw execution result to a judge status."""
    if result is None:
        return 'compilation_error'
    if result['timed_out'] or result.get('signal') == signal.SIGXCPU:
        return 'time_limit_exceeded'
    if _looks_like_memory_error(result):
        return 'memory_limit_exceeded'
    if result['exit_code'] != 0 or result.get('signal'):
        return 'runtime_error'
    return 'ok'
