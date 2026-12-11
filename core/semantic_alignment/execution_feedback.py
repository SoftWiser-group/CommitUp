"""Conservative links between Surefire failures, candidate lines and semantic evidence."""

import re

import javalang


_FAILURE_HEADER = re.compile(
    r'^([^\s(]+)\(([^)]+)\).*?<<<\s*(?:FAILURE|ERROR)!', re.MULTILINE
)


def execution_feedback(report, candidate, source, class_name, plan):
    """Summarize observed locations; never assert a causal or semantic match without evidence.

    Surefire reports the entire class, so a failure in a different test must not be
    attributed to the generated method. Source locations are usable only if the
    candidate occurs exactly once in the actual compiled source.
    """
    try:
        tree = javalang.parse.parse('class Wrapper {\n' + candidate + '\n}')
        methods = tree.types[0].methods
        if len(methods) != 1:
            raise ValueError('candidate does not contain exactly one method')
        method = methods[0].name
    except (javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError, TypeError, ValueError):
        return 'Execution localization unavailable: candidate method identity is ambiguous.'

    matches = list(_FAILURE_HEADER.finditer(report or ''))
    if not matches:
        return 'Execution localization unavailable: no recognizable Surefire failure sections.'
    out = ['Execution evidence (locations and exact text matches are observations, not proven causes):']
    source_is_unique = bool(source and candidate and source.count(candidate) == 1)
    if source_is_unique:
        start = source[:source.index(candidate)].count('\n') + 1
        end = start + candidate.count('\n')
        lines = source.splitlines()
    for index, match in enumerate(matches):
        failed_method, failed_class = match.group(1), match.group(2)
        section = report[match.end():matches[index + 1].start() if index + 1 < len(matches) else len(report)]
        target = failed_method == method and failed_class == class_name
        out.append(f'- Reported failure: {failed_class}.{failed_method} '
                   + ('(generated target).' if target else '(another test; cause and relation to target unknown).'))
        description = next((line.strip() for line in section.splitlines() if line.strip()), '')
        if description:
            out.append('  Reported exception: ' + description[:500])
        if not target:
            continue
        if not source_is_unique:
            out.append('  Candidate location unavailable: generated source is missing or not unique.')
            continue
        frame = re.search(r'\bat\s+' + re.escape(class_name) + r'\.' + re.escape(method) +
                          r'\([^():]+\.java:(\d+)\)', section)
        if not frame or not start <= int(frame.group(1)) <= end:
            out.append('  No stack frame could be verified inside the generated method.')
            continue
        number = int(frame.group(1))
        out.append(f'  Verified stack frame: source line {number}: {lines[number - 1].strip()}')
        out.append('  Earlier candidate lines (order only; shared-state dependencies are not proven):')
        for n in range(max(start, number - 12), number):
            out.append(f'    {n}: {lines[n - 1].strip()}')
        failing_line = lines[number - 1]
        links = []
        for unit in plan.old_semantics:
            for evidence in unit.evidence:
                text = evidence.text.strip()
                if (evidence.source == 'old_test' and len(text) >= 4 and text in failing_line
                        and candidate.count(text) == 1):
                    ids = [d.id for d in plan.decisions if unit.id in d.old_semantic_ids]
                    links.append(f'{unit.id} (decisions: {", ".join(ids) or "none"}; exact text: {text!r})')
                    break
        out.append('  Possible semantic links from unique exact evidence: ' +
                   ('; '.join(links) if links else 'none established.'))
    out.append('Check the failing operation, preceding setup and mutations, cleanup, and interactions '
               'with other tests. Treat all state dependencies and semantic links as hypotheses; '
               'do not attribute another test failure to this candidate without evidence.')
    return '\n'.join(out)
