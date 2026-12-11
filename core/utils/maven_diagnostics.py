"""Extract compiler diagnostics without dropping symbol and location lines."""
import re
import subprocess
from pathlib import Path


def compiler_diagnostics(output: str, max_chars: int = 16000) -> str:
    """Return the first compiler diagnostic block, or Maven error lines as fallback.

    Maven/Javac versions differ: location and additional errors may have no
    ``[ERROR]`` prefix. Preserve the entire compiler block up to its summary.
    """
    text = re.sub(r'\x1b\[[0-9;]*m', '', output)
    marker = re.search(r'^\[ERROR\]\s+COMPILATION ERROR\s*:', text, re.MULTILINE)
    if marker:
        block = text[marker.start():]
        end = re.search(r'^\[INFO\]\s+(?:\d+\s+errors?|Reactor Summary|BUILD FAILURE)\b', block, re.MULTILINE | re.IGNORECASE)
        if end:
            block = block[:end.start()]
        return block.strip()[:max_chars]
    errors = [line for line in text.splitlines() if line.startswith('[ERROR]')]
    return '\n'.join(errors).strip()[:max_chars]


def retry_unforked_diagnostics(output: str, project_dir: Path, test_class: str) -> str:
    """Recover javac details suppressed by old forked Maven compiler plugins.

    Only retry a missing-symbol error with no symbol detail, and restore the
    original pom bytes even on failure. This is diagnostic evidence only: the
    original run still determines the candidate's result.
    """
    initial = compiler_diagnostics(output)
    if 'cannot find symbol' not in initial or re.search(r'\bsymbol\s*:', initial):
        return initial
    pom = project_dir / 'pom.xml'
    try:
        original = pom.read_bytes()
        text = original.decode('utf-8')
        plugin = re.search(r'<plugin\b[^>]*>\s*(?:(?!</plugin>).)*?<artifactId>\s*maven-compiler-plugin\s*</artifactId>(?:(?!</plugin>).)*?</plugin>', text, re.S)
        if not plugin:
            return initial
        changed, count = re.subn(r'(<fork>\s*)true(\s*</fork>)', r'\1false\2', plugin.group(), count=1, flags=re.I)
        if not count:
            return initial
        pom.write_bytes((text[:plugin.start()] + changed + text[plugin.end():]).encode('utf-8'))
        try:
            result = subprocess.run(['mvn', 'test', '-DfailIfNoTests=false', '-Dtest=' + test_class],
                                    cwd=project_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, errors='replace', timeout=180, check=False)
        finally:
            pom.write_bytes(original)
        detailed = compiler_diagnostics(result.stdout)
        if 'cannot find symbol' in detailed and re.search(r'\bsymbol\s*:', detailed):
            return initial + '\n\nDiagnostic retry with non-forked compiler (original result unchanged):\n' + detailed
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return initial
    return initial
