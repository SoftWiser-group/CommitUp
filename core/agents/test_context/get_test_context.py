import os
import re
from typing import List, Dict, Set, Tuple
import javalang

def extract_imports_from_java_file(file_path: str) -> str:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"file not exist: {file_path}")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        import_pattern = r'^\s*(import\s+(?:static\s+)?[\w.*]+\s*;)'
        imports = re.findall(import_pattern, content, re.MULTILINE)
    
        seen = set()
        unique_imports = []
        for imp in imports:
            if imp not in seen:
                seen.add(imp)
                unique_imports.append(imp)
                
        return "\n".join(unique_imports)
    except Exception as e:
        raise RuntimeError(f"error: {e}")


def _compute_line_offsets(source: str):
    offsets = [0]
    for i, ch in enumerate(source):
        if ch == "\n":
            offsets.append(i + 1)
    return offsets

def _lift_comments_above(lines, start_line: int) -> int:
    l = start_line
    while l > 1:
        prev = lines[l - 2].lstrip()
        if (prev.startswith("/**") or prev.startswith("/*")
                or prev.startswith("*") or prev.startswith("//")):
            l -= 1
            continue
        break
    return l

def _scan_until_semicolon(source: str, start_idx: int) -> int:
    depth = 0
    in_string = None
    escaped = False

    for i in range(start_idx, len(source)):
        ch = source[i]

        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_string:
                in_string = None
            continue

        if ch in ("'", '"'):
            in_string = ch
            escaped = False
            continue

        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == ";" and depth == 0:
            return i + 1

    return len(source)

def _scan_block_by_brace(source: str, start_idx: int) -> int:
    brace_pos = source.find("{", start_idx)
    if brace_pos == -1:
        return len(source)

    depth = 0
    in_string = None
    escaped = False

    for i in range(brace_pos, len(source)):
        ch = source[i]

        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_string:
                in_string = None
            continue

        if ch in ("'", '"'):
            in_string = ch
            escaped = False
            continue

        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1

    return len(source)

def extract_initialization(file_path: str) -> str:
    java_source_str=open(file_path).read()
    source = java_source_str
    lines = source.splitlines()
    line_offsets = _compute_line_offsets(source)

    tree = javalang.parse.parse(source)

    blocks = []

    for _, class_decl in tree.filter(javalang.tree.ClassDeclaration):
        for field in class_decl.fields:
            if not field.position:
                continue
            field_line = field.position[0]
            start_line = _lift_comments_above(lines, field_line)
            start_idx = line_offsets[start_line - 1]

            end_idx = _scan_until_semicolon(source, start_idx)
            block = source[start_idx:end_idx].rstrip()
            blocks.append(block)
        for method in class_decl.methods:
            if not method.position:
                continue

            ann_names = [a.name for a in method.annotations]
            if not any(n in ("BeforeClass", "Before", "BeforeEach") for n in ann_names):
                continue
            candidate_lines = [method.position[0]]
            for a in method.annotations:
                if a.position:
                    candidate_lines.append(a.position[0])
            start_line = min(candidate_lines)

            start_line = _lift_comments_above(lines, start_line)
            start_idx = line_offsets[start_line - 1]

            end_idx = _scan_block_by_brace(source, start_idx)
            block = source[start_idx:end_idx].rstrip()
            blocks.append(block)

    return "\n\n".join(blocks)


import javalang

def get_previous_method(file_path: str, target_method: str):
    java_source=open(file_path).read()
    tree = javalang.parse.parse(java_source)
    lines = java_source.splitlines()
    line_offsets = compute_line_offsets(java_source)

    class_decl = None
    for _, cd in tree.filter(javalang.tree.ClassDeclaration):
        class_decl = cd
        break
    if class_decl is None:
        return None

    methods = class_decl.methods
    method_names = [m.name for m in methods]

    if target_method not in method_names:
        return None

    idx = method_names.index(target_method)
    if idx == 0:
        return None

    prev_method = methods[idx - 1]
    return prev_method.name, extract_full_method(java_source, prev_method, line_offsets)


def compute_line_offsets(source: str):
    offsets = [0]
    for i, ch in enumerate(source):
        if ch == "\n":
            offsets.append(i + 1)
    return offsets


def extract_full_method(source: str, method_node, line_offsets):
    candidate_lines = [method_node.position[0]]
    for ann in method_node.annotations:
        if ann.position:
            candidate_lines.append(ann.position[0])
    start_line = min(candidate_lines)
    start_idx = line_offsets[start_line - 1]
    return scan_method_block(source, start_idx).rstrip()


def scan_method_block(source: str, start_idx: int) -> str:
    brace_pos = source.find("{", start_idx)
    if brace_pos == -1:
        semicolon = source.find(";", start_idx)
        if semicolon != -1:
            return source[start_idx:semicolon + 1]
        return source[start_idx:]

    depth = 0
    in_string = None
    escaped = False

    for i in range(brace_pos, len(source)):
        ch = source[i]

        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_string:
                in_string = None
            continue

        if ch in ("'", '"'):
            in_string = ch
            escaped = False
            continue

        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start_idx:i + 1]

    return source[start_idx:]

import re

def extract_method_name_from_source(method_source: str):
    pattern = r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\("
    matches = re.findall(pattern, method_source)

    if not matches:
        return None

    java_keywords = {
        "if","for","while","switch","catch","return","new","throw","case","assert"
    }
    candidates = [m for m in matches if m not in java_keywords]

    return candidates[0] if candidates else None

import javalang
from typing import Optional, Tuple, Union

def get_method_start_end_lines(
    file_path: str,
    target_method: str,
    *,
    prefer: str = "first",
    include_comment_above: bool = False,
    return_source: bool = True
) -> Optional[Union[Tuple[int, int], Tuple[int, int, str]]]:

    def compute_line_offsets(source: str):
        offsets = [0]
        for i, ch in enumerate(source):
            if ch == "\n":
                offsets.append(i + 1)
        return offsets

    def lift_comments_above(lines, start_line: int) -> int:
        l = start_line
        while l > 1:
            prev = lines[l - 2].lstrip()
            if (prev.startswith("/**") or prev.startswith("/*")
                    or prev.startswith("*") or prev.startswith("//")):
                l -= 1
                continue
            break
        return l

    def scan_method_block(source: str, start_idx: int) -> str:
        brace_pos = source.find("{", start_idx)
        if brace_pos == -1:
            semicolon = source.find(";", start_idx)
            if semicolon != -1:
                return source[start_idx:semicolon + 1]
            return source[start_idx:]

        depth = 0
        in_string = None
        escaped = False

        for i in range(brace_pos, len(source)):
            ch = source[i]

            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == in_string:
                    in_string = None
                continue

            if ch in ("'", '"'):
                in_string = ch
                escaped = False
                continue

            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return source[start_idx:i + 1]

        return source[start_idx:]

    with open(file_path, "r", encoding="utf-8") as f:
        source = f.read()

    lines = source.splitlines()
    line_offsets = compute_line_offsets(source)
    tree = javalang.parse.parse(source)

    methods = []
    for _, md in tree.filter(javalang.tree.MethodDeclaration):
        if md.name == target_method and md.position:
            methods.append(md)

    if not methods:
        return None

    md = methods[0] if prefer == "first" else methods[-1]

    candidate_lines = [md.position[0]]
    for ann in md.annotations:
        if ann.position:
            candidate_lines.append(ann.position[0])
    start_line = min(candidate_lines)

    if include_comment_above:
        start_line = lift_comments_above(lines, start_line)

    start_idx = line_offsets[start_line - 1]

    block = scan_method_block(source, start_idx).rstrip()

    end_idx_excl = start_idx + len(block)
    last_char_offset = max(start_idx, end_idx_excl - 1)

    lo, hi = 0, len(line_offsets) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if line_offsets[mid] <= last_char_offset:
            lo = mid + 1
        else:
            hi = mid - 1
    end_line = hi + 1

    if return_source:
        return start_line, end_line, block
    return start_line, end_line