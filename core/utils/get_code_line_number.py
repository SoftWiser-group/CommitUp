def find_code_with_line_numbers(file_path, code_snippet):
    with open(file_path, 'r') as file:
        lines = file.readlines()
    snippet_lines = code_snippet.strip().split('\n')
    for i in range(len(lines) - len(snippet_lines) + 1):
        if all(lines[i + j].strip() == snippet_lines[j].strip() for j in range(len(snippet_lines))):
            start_line = i + 1
            break
    else:
        return ""
    res=""
    for j in range(len(snippet_lines)):
        res+=f"{start_line + j}|{snippet_lines[j]}\n"
    return res