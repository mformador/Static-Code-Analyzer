import sys
import re
import ast
from pathlib import Path


CLASS_DEF_RE = re.compile(r'^\s*(class|def)(\s+)(\w+)\s*[\(:]')
CAMEL_CASE_RE = re.compile(r'^[A-Z][a-zA-Z0-9]*$')
SNAKE_CASE_RE = re.compile(r'^_*[a-z][a-z0-9_]*_*$')


def is_snake_case(name):
    return bool(SNAKE_CASE_RE.fullmatch(name))


def split_code_comment(line):
    if '#' in line:
        idx = line.find('#')
        return line[:idx], line[idx:]
    return line, ''


def has_semicolon_outside_string(line):
    in_single = False
    in_double = False
    escape = False

    for ch in line:
        if escape:
            escape = False
            continue

        if ch == '\\' and (in_single or in_double):
            escape = True
            continue

        if ch == "'" and not in_double:
            in_single = not in_single
            continue

        if ch == '"' and not in_single:
            in_double = not in_double
            continue

        if ch == '#' and not in_single and not in_double:
            break

        if ch == ';' and not in_single and not in_double:
            return True

    return False


def add_issue(issues, line_no, code, message):
    issues.setdefault(line_no, {})
    if code not in issues[line_no]:
        issues[line_no][code] = message


def check_text_lines(path, issues):
    blank_count = 0

    with open(path, 'r', encoding='utf-8') as file:
        for line_no, line in enumerate(file, start=1):
            text = line.rstrip('\n')

            if len(text) > 79:
                add_issue(issues, line_no, 'S001', 'Too long')

            if text.strip() and blank_count > 2:
                add_issue(
                    issues,
                    line_no,
                    'S006',
                    'More than two blank lines preceding a code line'
                )

            if text.strip():
                indent = len(text) - len(text.lstrip(' '))
                if indent % 4 != 0:
                    add_issue(
                        issues,
                        line_no,
                        'S002',
                        'Indentation is not a multiple of four'
                    )

            code_part, comment = split_code_comment(text)

            if has_semicolon_outside_string(text):
                add_issue(
                    issues,
                    line_no,
                    'S003',
                    'Unnecessary semicolon after a statement'
                )

            if comment and code_part.strip() and not code_part.endswith('  '):
                add_issue(
                    issues,
                    line_no,
                    'S004',
                    'Less than two spaces before inline comments'
                )

            if comment and 'todo' in comment.lower():
                add_issue(issues, line_no, 'S005', 'TODO found')

            match = CLASS_DEF_RE.match(text)
            if match:
                construction, spaces, name = match.groups()

                if len(spaces) > 1:
                    add_issue(
                        issues,
                        line_no,
                        'S007',
                        f"Too many spaces after '{construction}'"
                    )

                if construction == 'class' and not CAMEL_CASE_RE.fullmatch(name):
                    add_issue(
                        issues,
                        line_no,
                        'S008',
                        f"Class name '{name}' should use CamelCase"
                    )

                if construction == 'def' and not is_snake_case(name):
                    add_issue(
                        issues,
                        line_no,
                        'S009',
                        f"Function name '{name}' should use snake_case"
                    )

            if line.strip() == '':
                blank_count += 1
            else:
                blank_count = 0


class FunctionBodyVisitor(ast.NodeVisitor):
    def __init__(self, issues):
        self.issues = issues

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store) and not is_snake_case(node.id):
            add_issue(
                self.issues,
                node.lineno,
                'S011',
                f"Variable '{node.id}' should use snake_case"
            )
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        pass

    def visit_AsyncFunctionDef(self, node):
        pass

    def visit_ClassDef(self, node):
        pass


class AnalyzerVisitor(ast.NodeVisitor):
    def __init__(self, issues):
        self.issues = issues

    def check_function(self, node):
        args_obj = node.args

        all_args = []
        all_args.extend(getattr(args_obj, 'posonlyargs', []))
        all_args.extend(args_obj.args)
        all_args.extend(args_obj.kwonlyargs)

        if args_obj.vararg is not None:
            all_args.append(args_obj.vararg)
        if args_obj.kwarg is not None:
            all_args.append(args_obj.kwarg)

        for arg in all_args:
            if not is_snake_case(arg.arg):
                add_issue(
                    self.issues,
                    node.lineno,
                    'S010',
                    f"Argument name '{arg.arg}' should use snake_case"
                )

        defaults = list(args_obj.defaults)
        defaults.extend(d for d in args_obj.kw_defaults if d is not None)

        if any(isinstance(item, (ast.List, ast.Dict, ast.Set)) for item in defaults):
            add_issue(
                self.issues,
                node.lineno,
                'S012',
                'The default argument value is mutable'
            )

        body_visitor = FunctionBodyVisitor(self.issues)
        for stmt in node.body:
            body_visitor.visit(stmt)

    def visit_FunctionDef(self, node):
        self.check_function(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node):
        self.check_function(node)
        self.generic_visit(node)


def check_ast(path, issues):
    with open(path, 'r', encoding='utf-8') as file:
        source = file.read()

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return

    visitor = AnalyzerVisitor(issues)
    visitor.visit(tree)


def analyze_file(path):
    issues = {}
    check_text_lines(path, issues)
    check_ast(path, issues)

    for line_no in sorted(issues):
        for code in sorted(issues[line_no]):
            print(f"{path}: Line {line_no}: {code} {issues[line_no][code]}")


def get_python_files(target):
    path = Path(target)

    if path.is_file():
        return [path]

    if path.is_dir():
        return sorted(
            [p for p in path.rglob('*.py') if p.is_file()],
            key=lambda p: str(p)
        )

    return []


def main():
    target = sys.argv[1]
    files = get_python_files(target)

    for file_path in files:
        analyze_file(file_path)


if __name__ == '__main__':
    main()