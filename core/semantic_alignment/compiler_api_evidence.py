"""Retrieve bounded, source-grounded evidence for unresolved Java symbols."""
import re
from difflib import SequenceMatcher
from pathlib import Path

import javalang


def compiler_api_evidence(diagnostic: str, project: Path, limit: int = 10) -> str:
    """List declarations from the uniquely identified compiler location class.

    Similarity only ranks source declarations; it does not establish that any
    listed symbol is a valid replacement or that it is accessible at the call site.
    """
    pattern = re.compile(r'symbol:\s*(variable|method)\s+([\w$]+)[^\n]*\n\s*(?:\[ERROR\]\s*)?location:\s*class\s+([\w.$]+)')
    requests = list(dict.fromkeys(pattern.findall(diagnostic)))[:4]
    # Javac reports unqualified missing static imports against the test class,
    # rather than the class that declares the constants. Consult only explicit
    # static imports from that uniquely identified test source.
    imported_requests = []
    for kind, missing, owner in requests:
        simple = owner.rsplit('.', 1)[-1]
        paths = list(project.glob(f'**/src/test/java/**/{simple}.java'))
        if '.' in owner:
            suffix = '/' + owner.replace('.', '/') + '.java'
            paths = [p for p in paths if p.as_posix().endswith(suffix)]
        if len(paths) != 1:
            continue
        try:
            test_tree = javalang.parse.parse(paths[0].read_text(encoding='utf-8'))
        except (OSError, UnicodeError, javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError):
            continue
        for imp in test_tree.imports:
            if imp.static and (imp.wildcard or imp.path.rsplit('.', 1)[-1] == missing):
                imported_requests.append((kind, missing, imp.path if imp.wildcard else imp.path.rsplit('.', 1)[0]))
    requests = list(dict.fromkeys(requests + imported_requests))[:12]
    blocks = []
    for kind, missing, owner in requests:
        simple = owner.rsplit('.', 1)[-1]
        paths = list(project.glob(f'**/src/main/java/**/{simple}.java'))
        if '.' in owner:
            suffix = '/' + owner.replace('.', '/') + '.java'
            paths = [p for p in paths if p.as_posix().endswith(suffix)]
        if len(paths) != 1:
            continue
        path = paths[0]
        try:
            text = path.read_text(encoding='utf-8')
            tree = javalang.parse.parse(text)
        except (OSError, UnicodeError, javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError):
            continue
        declaration = next((n for _, n in tree.filter(javalang.tree.TypeDeclaration) if n.name == simple), None)
        if declaration is None:
            continue
        members = []
        if kind == 'variable':
            for _, node in declaration.filter(javalang.tree.FieldDeclaration):
                if node.position:
                    members.extend((v.name, node.position.line) for v in node.declarators)
            # javalang does not assign positions to enum constants. Resolve only
            # names established by the enum AST, using their first source token.
            enum_names = {node.name for _, node in declaration.filter(javalang.tree.EnumConstantDeclaration)}
            for token in javalang.tokenizer.tokenize(text):
                if token.value in enum_names and (not declaration.position or token.position >= declaration.position):
                    members.append((token.value, token.position.line))
                    enum_names.remove(token.value)
        else:
            for _, node in declaration.filter(javalang.tree.MethodDeclaration):
                if node.position:
                    members.append((node.name, node.position.line))
        members = sorted(set(members), key=lambda x: (-SequenceMatcher(None, missing.lower(), x[0].lower()).ratio(), x[0]))[:limit]
        lines = text.splitlines()
        if members:
            blocks.append(f'Unresolved {missing}; declarations from {path.relative_to(project)}:\n' +
                          '\n'.join(f'  line {line}: {lines[line-1].strip()[:300]}' for _, line in members))
    if not blocks:
        return ''
    return ('Compiler-location source evidence (ranked by name similarity only; verify meaning, '
            'scope and accessibility; do not invent symbols):\n' + '\n\n'.join(blocks))[:6000]
