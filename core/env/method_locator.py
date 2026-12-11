"""Safely locate a uniquely identified JUnit method in Java source."""
import javalang


def locate_test_method(source, reference, class_name):
    """Return offsets only when the reference identifies one matching test method.

    Used when a benchmark reference and the checked-out file differ. Matching a
    signature does not prove that the reference describes the checked-out method.
    """
    if not class_name:
        raise ValueError('A target class name is required to locate a mismatched reference')
    try:
        ref_tree = javalang.parse.parse('class ReferenceWrapper {\n' + reference + '\n}')
        refs = ref_tree.types[0].methods
        tree = javalang.parse.parse(source)
    except (javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError, TypeError) as exc:
        raise ValueError('Could not parse the reference or target class') from exc
    if len(refs) != 1:
        raise ValueError('Reference must contain exactly one method')
    ref = refs[0]
    if not any(a.name.split('.')[-1] == 'Test' for a in ref.annotations):
        raise ValueError('Reference method is not annotated as a test')
    classes = [node for _, node in tree.filter(javalang.tree.ClassDeclaration) if node.name == class_name]
    if len(classes) != 1:
        raise ValueError('Target class name must identify exactly one class')

    def signature(method):
        return (method.name, tuple((str(p.type), p.varargs) for p in method.parameters))

    candidates = [m for m in classes[0].methods if signature(m) == signature(ref)
                  and any(a.name.split('.')[-1] == 'Test' for a in m.annotations)]
    if len(candidates) != 1 or not candidates[0].position:
        raise ValueError('Target test signature must identify exactly one method')
    method = candidates[0]
    positions = [method.position] + [a.position for a in method.annotations if a.position]
    first = min(positions)
    line_offsets = [0]
    for index, char in enumerate(source):
        if char == '\n':
            line_offsets.append(index + 1)

    def offset(position):
        return line_offsets[position.line - 1] + position.column - 1

    start = offset(first)
    method_offset = offset(method.position)
    parens = 0
    depth = 0
    opened = False
    try:
        for token in javalang.tokenizer.tokenize(source):
            pos = offset(token.position)
            if pos < method_offset:
                continue
            value = token.value
            if not opened:
                if value == '(':
                    parens += 1
                elif value == ')':
                    parens -= 1
                elif value == ';' and parens == 0:
                    break
                elif value == '{' and parens == 0:
                    opened = True
                    depth = 1
            elif value == '{':
                depth += 1
            elif value == '}':
                depth -= 1
                if depth == 0:
                    return start, pos + len(value)
    except (javalang.tokenizer.LexerError, IndexError) as exc:
        raise ValueError('Could not tokenize the target method') from exc
    raise ValueError('Target method body is incomplete')
