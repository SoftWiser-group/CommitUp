import difflib
import re

def generate_full_diff(code_a, code_b):
    lines_a = code_a.splitlines()
    lines_b = code_b.splitlines()

    diff = difflib.ndiff(lines_a, lines_b)

    diff_result = []
    for line in diff:
        if line.startswith('+'):
            diff_result.append(f"+ {line[2:]}")
        elif line.startswith('-'):
            diff_result.append(f"- {line[2:]}") 
        elif line.startswith('?'):
            continue
        else:
            diff_result.append(f"  {line[2:]}")

    return '\n'.join(diff_result)

def remove_java_comments(code):
    pattern = r'//.*?$|/\*.*?\*/|\'(?:\\.|[^\\\'])*\'|"(?:\\.|[^\\"])*"'
    def replacer(match):
        s = match.group(0)
        if s.startswith('/'):
            return ' '
        else:
            return s
    code = re.sub(pattern, replacer, code, flags=re.DOTALL | re.MULTILINE)
    code = '\n'.join(line.strip() for line in code.splitlines() if line.strip())
    return code

def compare_java_code(code1,code2):
    clean_code1 = remove_java_comments(code1)
    clean_code2 = remove_java_comments(code2)
    if clean_code1 == clean_code2:
        return True, "the code is the same after removing comments"

    diff = difflib.unified_diff(
        clean_code1.splitlines(keepends=True),
        clean_code2.splitlines(keepends=True),
        fromfile='old_code_diff',
        tofile='code_diff_with_comments',
    )
    diff_report = ''.join(diff)
    return False, diff_report

def generate_diff_with_comments(code1,code2):
    clean_code1 = remove_java_comments(code1)
    lines_a = clean_code1.splitlines()
    lines_b = code2.splitlines()
    diff = difflib.ndiff(lines_a, lines_b)
    diff_result = []
    for line in diff:
        if line.startswith('+'):
            if line[2:].strip().startswith('//') or line[2:].strip().startswith('*') or line[2:].strip().startswith('/*') or line[2:].strip().startswith('*/'):
                diff_result.append(f"  {line[2:]}")
            else:
                diff_result.append(f"+ {line[2:]}")
        elif line.startswith('-'):
            diff_result.append(f"- {line[2:]}")
        elif line.startswith('?'):
            continue
        elif line=="" or line=="\n":
            continue
        else:
            diff_result.append(f"  {line[2:]}")
    return '\n'.join(diff_result)