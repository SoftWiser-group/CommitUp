"""Find lexically related public method names in the new production class."""
from difflib import SequenceMatcher
from pathlib import Path

import javalang
import re


def related_public_methods(test_method: str, production_file: Path, limit: int = 12) -> list[str]:
    """Return source-declared API names; similarity does not prove equivalence."""
    test_tree = javalang.parse.parse('class TestWrapper { ' + test_method + ' }')
    invoked = {node.member for _, node in test_tree.filter(javalang.tree.MethodInvocation)
               if not node.member.startswith('assert')}
    source = javalang.parse.parse(production_file.read_text(encoding='utf-8'))
    top_level = next((c for c in source.types if c.name == production_file.stem), None)
    if top_level is None:
        return []
    available = {m.name for m in top_level.methods if 'public' in m.modifiers}
    scored = [(max((SequenceMatcher(None, name.lower(), old.lower()).ratio() for old in invoked), default=0), name)
              for name in available]
    return [name for score, name in sorted(scored, key=lambda x: (-x[0], x[1])) if score >= 0.72][:limit]


def related_public_method_source(test_method: str, production_file: Path,
                                 limit: int = 4, max_chars: int = 5000) -> str:
    """Retrieve bounded declarations/bodies for related methods, without claiming equivalence."""
    names = related_public_methods(test_method, production_file, limit=limit)
    if not names:
        return ''
    content = production_file.read_text(encoding='utf-8')
    tree = javalang.parse.parse(content)
    declaration = next((c for c in tree.types if c.name == production_file.stem), None)
    if declaration is None:
        return ''
    lines = content.splitlines(keepends=True)
    tokens = list(javalang.tokenizer.tokenize(content))
    snippets = []
    for name in names:
        for method in declaration.methods:
            if method.name != name or 'public' not in method.modifiers or not method.position:
                continue
            start = method.position.line
            start_column = method.position.column
            for previous in reversed(tokens):
                if (previous.position.line, previous.position.column) >= (start, start_column):
                    continue
                if previous.value in (';', '{', '}'):
                    break
                if previous.value == 'public':
                    start, start_column = previous.position
                    break
            depth = 0
            begun = False
            end = None
            for token in tokens:
                if (token.position.line, token.position.column) < (start, start_column):
                    continue
                if token.value == '{':
                    depth += 1
                    begun = True
                elif token.value == '}' and begun:
                    depth -= 1
                    if depth == 0:
                        end = (token.position.line, token.position.column)
                        break
                elif token.value == ';' and not begun:
                    end = (token.position.line, token.position.column)
                    break
            if end is not None:
                start_offset = sum(map(len, lines[:start - 1])) + start_column - 1
                end_offset = sum(map(len, lines[:end[0] - 1])) + end[1]
                snippets.append(content[start_offset:end_offset].strip())
    return '\n\n'.join(snippets)[:max_chars]


def referenced_field_source(production_method: str, production_file: Path, max_chars: int = 3000) -> str:
    """Return source for fields whose names occur in the changed method."""
    content = production_file.read_text(encoding='utf-8')
    source = javalang.parse.parse(content)
    declaration = next((c for c in source.types if c.name == production_file.stem), None)
    if declaration is None:
        return ''
    lines = content.splitlines(keepends=True)
    tokens = list(javalang.tokenizer.tokenize(content))
    snippets = []
    for field in declaration.fields:
        if not field.position or not any(re.search(r'\b' + re.escape(item.name) + r'\b', production_method) for item in field.declarators):
            continue
        start_line, start_col = field.position
        for token in tokens:
            if (token.position.line, token.position.column) < (start_line, start_col):
                continue
            if token.value == ';':
                begin = sum(map(len, lines[:start_line - 1])) + start_col - 1
                end = sum(map(len, lines[:token.position.line - 1])) + token.position.column
                snippets.append(content[begin:end].strip())
                break
    return '\n'.join(snippets)[:max_chars]


def dependency_implementation_source(production_method: str, production_file: Path,
                                     max_files: int = 800, max_chars: int = 6000) -> str:
    """Find possible implementations of calls on referenced fields in main sources.

    Implementations are candidates, not proof of the dynamically selected type.
    """
    content = production_file.read_text(encoding='utf-8')
    declaration = next((c for c in javalang.parse.parse(content).types if c.name == production_file.stem), None)
    if declaration is None:
        return ''
    relevant = [field for field in declaration.fields if any(
        re.search(r'\b' + re.escape(item.name) + r'\b', production_method) for item in field.declarators)]
    types = {field.type.name for field in relevant if hasattr(field.type, 'name')}
    calls = {m.group(1) for m in re.finditer(r'\.\s*([A-Za-z_$][\w$]*)\s*\(', production_method)}
    for field in relevant:
        calls.update(node.member for _, node in field.filter(javalang.tree.MethodInvocation))
    source_root = next((p for p in production_file.parents if p.name == 'java' and p.parent.name == 'main'), None)
    if not types or not calls or source_root is None:
        return ''
    snippets = []
    for path in sorted(source_root.rglob('*.java'))[:max_files]:
        try:
            text = path.read_text(encoding='utf-8')
            tree = javalang.parse.parse(text)
            lines = text.splitlines(keepends=True)
            tokens = list(javalang.tokenizer.tokenize(text))
        except (OSError, UnicodeError, javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError):
            continue
        for cls in tree.types:
            parents = list(getattr(cls, 'implements', None) or [])
            ext = getattr(cls, 'extends', None)
            parents += ext if isinstance(ext, list) else ([ext] if ext else [])
            if not (cls.name in types or any(getattr(parent, 'name', None) in types for parent in parents)):
                continue
            for method in getattr(cls, 'methods', []):
                if method.name not in calls or not method.position or method.body is None:
                    continue
                start = method.position
                depth = 0
                for token in tokens:
                    if token.position < start:
                        continue
                    if token.value == '{':
                        depth += 1
                    elif token.value == '}' and depth:
                        depth -= 1
                        if not depth:
                            begin = sum(map(len, lines[:start.line - 1])) + start.column - 1
                            end = sum(map(len, lines[:token.position.line - 1])) + token.position.column
                            note = ''
                            if (len(method.parameters) == 1 and len(method.body) == 1
                                    and isinstance(method.body[0], javalang.tree.ReturnStatement)
                                    and isinstance(method.body[0].expression, javalang.tree.MemberReference)
                                    and not method.body[0].expression.qualifier
                                    and method.body[0].expression.member == method.parameters[0].name):
                                note = '\nThis implementation returns its argument directly; runtime selection is not established.'
                            snippets.append(f'{cls.name} ({path.relative_to(source_root)}):\n' + text[begin:end].strip() + note)
                            break
    return '\n\n'.join(snippets)[:max_chars]
