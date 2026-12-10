#!/usr/bin/env python3
"""
execution/repomap.py
AST and symbol-based code skeleton and repository map generator.
Python files use the built-in ast module and a regex fallback covers the rest.
tree-sitter is a declared dependency in requirements.txt; when it is missing the
map says so on stdout and on stderr instead of quietly dropping C/C++/Java
skeletons. `--require-tree-sitter` turns that degradation into a hard failure.
"""

import os
import sys
import re
import ast
import fnmatch
import argparse
from typing import List, Optional

try:
    from tree_sitter_languages import get_parser
except ImportError:
    get_parser = None

IGNORED_DIR_NAMES = {
    ".git", ".github", "node_modules", "venv", ".venv", "env", ".env",
    "__pycache__", "target", "dist", "build", ".obsidian", ".cache",
    "cache", "cachedir", "datasets", "dataset", "raw_data", "checkpoints",
    "checkpoint", "models_backup", "weights", "hub", ".direnv", ".tox",
    "site-packages", ".idea", ".vscode", "coverage", ".pytest_cache",
    ".next", ".nuxt", "out", ".mypy_cache", ".ruff_cache",
    "final_processed", "data", "logs", ".agents"
}

IGNORED_EXTENSIONS = {
    ".pth", ".pt", ".onnx", ".h5", ".tflite", ".bin", ".safetensors",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico",
    ".zip", ".tar", ".gz", ".7z", ".bz2", ".xz",
    ".pdf", ".csv", ".tsv", ".parquet", ".sqlite", ".db", ".fts5",
    ".log", ".lock"
}


def load_gitignore_patterns(repo_path: str) -> List[str]:
    patterns = []
    gi_path = os.path.join(repo_path, ".gitignore")
    if os.path.isfile(gi_path):
        try:
            with open(gi_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        patterns.append(line)
        except OSError:
            pass
    return patterns


def is_ignored(rel_path: str, is_dir: bool, patterns: List[str]) -> bool:
    base = os.path.basename(rel_path)
    if is_dir and (base in IGNORED_DIR_NAMES or base.startswith(".")):
        return True

    ext = os.path.splitext(rel_path)[1].lower()
    if not is_dir and ext in IGNORED_EXTENSIONS:
        return True

    # Negation is not implemented. Do not introduce directory pruning when a
    # root list may re-include those paths: retain the pre-directory-rule behavior.
    directory_rules = not any(pattern.startswith("!") for pattern in patterns)
    for pat in patterns:
        # Directory-only rules must match the directory before traversal.
        # Keep this root-list matcher bounded, not a full gitignore engine.
        if pat.endswith("/"):
            if not directory_rules:
                continue
            rule = pat[:-1]
            if is_dir:
                if "/" not in rule:
                    if fnmatch.fnmatch(base, rule):
                        return True
                else:
                    pieces, patterns = rel_path.split("/"), rule.split("/")
                    if len(pieces) == len(patterns) and all(
                        fnmatch.fnmatch(piece, pattern) for piece, pattern in zip(pieces, patterns)
                    ):
                        return True
            continue
        if fnmatch.fnmatch(rel_path, pat) or fnmatch.fnmatch(base, pat):
            return True
        if fnmatch.fnmatch(rel_path, pat + "/*"):
            return True
    return False


def _first_identifier(node) -> str:
    """Deepest-first search for the declared name inside a tree-sitter node.

    A direct-child scan is not enough: in C a function_definition nests its name
    inside function_declarator, so scanning only direct children found nothing and
    the AST path returned no skeletons even with tree-sitter installed.
    """
    for child in node.children:
        if child.type in ("identifier", "name", "field_identifier", "type_identifier"):
            return child.text.decode("utf-8", errors="replace")
        found = _first_identifier(child)
        if found:
            return found
    return ""


# Files whose extraction failed, cleared per generate_repomap() call. An empty
# skeleton and an unreadable or unparsable file both used to come back as [],
# so the map could not tell "no symbols" from "never parsed".
UNPARSED: List[str] = []


def parser_capability() -> str:
    """State what the map was actually built with instead of implying AST coverage."""
    if get_parser is not None:
        return "tree-sitter"
    return "python-ast+regex (tree-sitter missing: C/C++/Java skeletons omitted)"


def get_ast_skeleton(filepath: str) -> List[str]:
    ext = os.path.splitext(filepath)[1].lower()

    # 1. Python files via stdlib ast
    if ext == ".py":
        try:
            with open(filepath, "rb") as f:
                code = f.read(300_000)
            tree = ast.parse(code)
            results = []
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    results.append(f"- function: {node.name}")
                elif isinstance(node, ast.ClassDef):
                    results.append(f"- class: {node.name}")
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            results.append(f"  - method: {item.name}")
            return results
        except (SyntaxError, ValueError, OSError):
            UNPARSED.append(filepath)
            return []

    # 2. Go files via regex
    elif ext == ".go":
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read(300_000)
            results = []
            # Functions and methods
            for m in re.finditer(r"^\s*func\s+(?:\((?:[^)]+)\)\s+)?([a-zA-Z0-9_]+)\s*\(", content, re.MULTILINE):
                results.append(f"- func: {m.group(1)}")
            # Structs & interfaces
            for m in re.finditer(r"^\s*type\s+([a-zA-Z0-9_]+)\s+(struct|interface)", content, re.MULTILINE):
                results.append(f"- {m.group(2)}: {m.group(1)}")
            return results
        except (re.error, OSError):
            return []

    # 3. Rust files via regex
    elif ext == ".rs":
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read(300_000)
            results = []
            for m in re.finditer(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+([a-zA-Z0-9_]+)\s*\(", content, re.MULTILINE):
                results.append(f"- fn: {m.group(1)}")
            for m in re.finditer(r"^\s*(?:pub\s+)?(struct|enum|trait)\s+([a-zA-Z0-9_]+)", content, re.MULTILINE):
                results.append(f"- {m.group(1)}: {m.group(2)}")
            return results
        except (re.error, OSError):
            return []

    # 4. JS/TS files via regex
    elif ext in (".js", ".jsx", ".ts", ".tsx"):
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read(300_000)
            results = []
            for m in re.finditer(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([a-zA-Z0-9_]+)", content, re.MULTILINE):
                results.append(f"- function: {m.group(1)}")
            for m in re.finditer(r"^\s*(?:export\s+)?class\s+([a-zA-Z0-9_]+)", content, re.MULTILINE):
                results.append(f"- class: {m.group(1)}")
            for m in re.finditer(r"^\s*(?:export\s+)?interface\s+([a-zA-Z0-9_]+)", content, re.MULTILINE):
                results.append(f"- interface: {m.group(1)}")
            return results
        except (re.error, OSError):
            return []

    # 5. Tree-sitter fallback if installed
    if get_parser:
        lang_map = {".c": "c", ".cpp": "cpp", ".h": "c", ".hpp": "cpp", ".java": "java"}
        lang = lang_map.get(ext)
        if lang:
            try:
                parser = get_parser(lang)
                with open(filepath, "rb") as f:
                    code = f.read(200_000)
                tree = parser.parse(code)
                results = []
                for child in tree.root_node.children:
                    if any(k in child.type for k in ["class", "struct", "function", "method"]):
                        name = _first_identifier(child)
                        if name:
                            results.append(f"- {child.type.split('_')[0]}: {name}")
                return results
            except (ValueError, OSError):
                UNPARSED.append(filepath)
                pass

    return []


def generate_repomap(repo_path: str, max_lines: int = 300, max_tokens: Optional[int] = None, max_depth: int = 4) -> str:
    if max_lines < 0 or max_depth < 0 or (max_tokens is not None and max_tokens < 0):
        raise ValueError("repomap budgets must be nonnegative")
    repo_name = os.path.basename(repo_path)
    UNPARSED.clear()

    output = []
    output.append(f"# Repomap for: {repo_name}")
    output.append(f"<!-- parser: {parser_capability()} -->")
    output.append("## Structure\n")
    output.append("```text")

    lines_emitted = 0
    chars_emitted = 0
    max_chars = (max_tokens * 4) if max_tokens is not None else None
    # The cap covers entries/symbols, not the fixed Markdown framing. A zero
    # cap must not turn into unlimited output or read/traverse repository files.
    if max_lines == 0 or max_chars == 0:
        output.append("```\n")
        return "\n".join(output)

    gitignore_patterns = load_gitignore_patterns(repo_path)
    for root, dirs, files in os.walk(repo_path):
        rel_root = os.path.relpath(root, repo_path)
        depth = 0 if rel_root == "." else rel_root.count(os.sep) + 1

        dirs[:] = [
            d for d in dirs
            if d not in IGNORED_DIR_NAMES
            and not d.startswith(".")
            and not is_ignored(os.path.join(rel_root, d) if rel_root != "." else d, True, gitignore_patterns)
            and (depth < max_depth)
        ]
        dirs.sort()
        files.sort()

        if rel_root != ".":
            indent = "  " * (depth - 1)
            line = f"{indent}/{os.path.basename(root)}"
            output.append(line)
            lines_emitted += 1
            chars_emitted += len(line)
            if lines_emitted >= max_lines or (max_chars and chars_emitted >= max_chars):
                output.append("... [repomap truncated to respect token budget]")
                break

        for f in files:
            rel_file = os.path.join(rel_root, f) if rel_root != "." else f
            if is_ignored(rel_file, False, gitignore_patterns):
                continue

            indent = "  " * depth
            line = f"{indent}{f}"
            output.append(line)
            lines_emitted += 1
            chars_emitted += len(line)
            if lines_emitted >= max_lines or (max_chars and chars_emitted >= max_chars):
                output.append("... [repomap truncated to respect token budget]")
                break

            filepath = os.path.join(root, f)
            skeleton = get_ast_skeleton(filepath)
            for s_line in skeleton:
                line = f"{indent}  {s_line}"
                output.append(line)
                lines_emitted += 1
                chars_emitted += len(line)
                if lines_emitted >= max_lines or (max_chars and chars_emitted >= max_chars):
                    output.append("... [repomap truncated to respect token budget]")
                    break

            if lines_emitted >= max_lines or (max_chars and chars_emitted >= max_chars):
                break
        if lines_emitted >= max_lines or (max_chars and chars_emitted >= max_chars):
            break

    output.append("```\n")
    if UNPARSED:
        names = ", ".join(os.path.relpath(f, repo_path) for f in UNPARSED[:5])
        more = "" if len(UNPARSED) <= 5 else f" (+{len(UNPARSED) - 5} more)"
        output.append(f"<!-- unparsed: {len(UNPARSED)} file(s) produced no skeleton: {names}{more} -->")
    return "\n".join(output)


def main():
    parser = argparse.ArgumentParser(description="AST-based code skeleton and repository map generator.")
    parser.add_argument("repo_path", help="Path to target git repository or codebase")
    parser.add_argument("--max-lines", type=int, default=300, help="Maximum repomap output lines (default: 300)")
    parser.add_argument("--max-tokens", type=int, default=None, help="Maximum token budget (translates to character limits)")
    parser.add_argument("--max-depth", type=int, default=4, help="Maximum directory depth (default: 4)")
    parser.add_argument("--require-tree-sitter", action="store_true",
                        help="exit 2 instead of degrading when tree-sitter is missing")

    args = parser.parse_args()
    if args.max_lines < 0 or args.max_depth < 0 or (args.max_tokens is not None and args.max_tokens < 0):
        parser.error("repomap budgets must be nonnegative")
    repo_path = os.path.abspath(args.repo_path)

    if not os.path.isdir(repo_path):
        print(f"Error: Directory {repo_path} does not exist.", file=sys.stderr)
        sys.exit(1)

    if get_parser is None:
        message = ("tree-sitter is not installed: this map omits C/C++/Java skeletons. "
                   "Install requirements.txt (tree_sitter==0.21.3 tree_sitter_languages).")
        if args.require_tree_sitter or os.environ.get("SB_REQUIRE_TREE_SITTER") == "1":
            print(f"[ERROR] {message}", file=sys.stderr)
            sys.exit(2)
        print(f"[WARN] {message}", file=sys.stderr)

    rendered = generate_repomap(repo_path, max_lines=args.max_lines, max_tokens=args.max_tokens,
                                max_depth=args.max_depth)
    if UNPARSED:
        print(f"[WARN] {len(UNPARSED)} file(s) produced no skeleton and are marked "
              "unparsed in the map", file=sys.stderr)
    print(rendered)


if __name__ == "__main__":
    main()
