"""Symbol index over the post-change workspace.

Python is parsed with the standard-library `ast` (exact definitions, decorators,
references and control flow). Other languages use a brace/indent-aware scanner:
less exact, so its results are labelled with `precision="heuristic"` and the
verdict engine never treats a heuristic *absence* as proof of anything.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field

from app.verification.v3.changes import FileView, Workspace
from app.verification.v3.index_cache import DEFAULT_CACHE, IndexCache
from app.verification.v3.lang import IDENT_RE, is_comment_line, mask_strings, strip_comment
from app.verification.v3.model import Symbol

_KEYWORDS = frozenset(["if", "else", "elif", "for", "while", "return", "raise", "throw", "try", "except", "catch", "finally", "with", "as", "def", "class", "function", "const", "let", "var", "new", "await", "async", "yield", "import", "from", "export", "default", "public", "private", "protected", "static", "void", "int", "string", "bool", "boolean", "true", "false", "null", "none", "nil", "self", "this", "super", "in", "is", "not", "and", "or", "lambda", "pass", "break", "continue", "switch", "case", "func", "package", "type", "interface", "struct", "echo", "fn", "mut", "pub", "use", "namespace", "require", "include", "end", "do", "then", "begin", "rescue", "ensure", "module"])


@dataclass
class FileIndex:
    path: str
    language: str | None
    symbols: list[Symbol] = field(default_factory=list)
    module_refs: set[str] = field(default_factory=set)   # identifiers referenced at module/top level
    imports: dict[str, str] = field(default_factory=dict)  # local name -> module path/spec
    parse_ok: bool = True
    parse_error: str | None = None
    precision: str = "exact"          # exact (ast) | heuristic (scanner)
    unreachable_lines: list[int] = field(default_factory=list)


@dataclass
class CodeIndex:
    files: dict[str, FileIndex] = field(default_factory=dict)

    def all_symbols(self) -> list[Symbol]:
        return [s for fi in self.files.values() for s in fi.symbols]

    def symbols_named(self, name: str) -> list[Symbol]:
        return [s for s in self.all_symbols() if s.name == name]

    def enclosing(self, path: str, line: int) -> Symbol | None:
        fi = self.files.get(path)
        if not fi:
            return None
        best: Symbol | None = None
        for s in fi.symbols:
            if s.start <= line <= s.end and (best is None or s.start >= best.start):
                best = s
        return best


# --- python -------------------------------------------------------------------
def _refs(node: ast.AST) -> set[str]:
    out: set[str] = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and re.fullmatch(r"[A-Za-z_][\w]*(?:\.[A-Za-z_]\w*)+", n.value):
            out.add(n.value.rsplit(".", 1)[1])  # dotted task/handler paths: "app.tasks.send_digest"
    return out


UNTYPED, FUNCTION_REF = "?", "<fn>"


def _cap(name: str | None) -> str | None:
    return name if name and name[:1].isupper() else None


def _ann_type(a: ast.AST | None) -> str | None:
    """The class an annotation names: X, mod.X, 'X', Optional[X], Annotated[X, ...], X | None."""
    if a is None:
        return None
    if isinstance(a, ast.Name):
        return _cap(a.id)
    if isinstance(a, ast.Attribute):
        return _cap(a.attr)
    if isinstance(a, ast.Constant) and isinstance(a.value, str):
        return _cap(a.value.strip().split("[", 1)[0].rsplit(".", 1)[-1])
    if isinstance(a, ast.Subscript):
        outer = a.value.id if isinstance(a.value, ast.Name) else a.value.attr if isinstance(a.value, ast.Attribute) else ""
        if outer in ("Optional", "Annotated"):
            inner = a.slice.elts[0] if isinstance(a.slice, ast.Tuple) and a.slice.elts else a.slice
            return _ann_type(inner)
        return None
    if isinstance(a, ast.BinOp) and isinstance(a.op, ast.BitOr):
        left, right = _ann_type(a.left), _ann_type(a.right)
        return left if right is None else right if left is None else (left if left == right else None)
    return None


def _ctor_type(v: ast.AST | None) -> str | None:
    if isinstance(v, ast.Await):
        v = v.value
    if isinstance(v, ast.Call):
        f = v.func
        return _cap(f.id) if isinstance(f, ast.Name) else _cap(f.attr) if isinstance(f, ast.Attribute) else None
    return None


def _merge(d: dict[str, str | None], key: str, t: str | None) -> None:
    d[key] = t if key not in d or d[key] == t else None      # conflicting or unknown assignment: untyped


def _py_class_attrs(cls: ast.ClassDef) -> dict[str, str]:
    """self.<attr> types: class annotations, and assignments in methods from constructors or annotated params."""
    attrs: dict[str, str | None] = {}
    for st in cls.body:
        if isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
            _merge(attrs, st.target.id, _ann_type(st.annotation) or _ctor_type(st.value))
        elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
            params = {a.arg: _ann_type(a.annotation) for a in st.args.args + st.args.kwonlyargs}
            for n in ast.walk(st):
                val: ast.expr | None
                if isinstance(n, ast.Assign) and len(n.targets) == 1:
                    tgt, val, ann = n.targets[0], n.value, None
                elif isinstance(n, ast.AnnAssign):
                    tgt, val, ann = n.target, n.value, n.annotation
                else:
                    continue
                if isinstance(tgt, ast.Attribute) and isinstance(tgt.value, ast.Name) and tgt.value.id == "self":
                    t = _ann_type(ann) or _ctor_type(val) or (params.get(val.id) if isinstance(val, ast.Name) else None)
                    _merge(attrs, tgt.attr, t)
    return {a: t for a, t in attrs.items() if t}


def _py_receiver_types(fn: ast.FunctionDef | ast.AsyncFunctionDef, cls: str | None, cls_attrs: dict[str, str],
                       module_names: set[str]) -> dict[str, set[str]]:
    typed: dict[str, str | None] = {}
    for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs:
        _merge(typed, a.arg, _ann_type(a.annotation))
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign):
            for tgt in n.targets:
                if isinstance(tgt, ast.Name):
                    _merge(typed, tgt.id, _ctor_type(n.value))
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            _merge(typed, n.target.id, _ann_type(n.annotation) or _ctor_type(n.value))
        elif isinstance(n, (ast.For, ast.AsyncFor, ast.With, ast.AsyncWith, ast.NamedExpr)):
            roots: list[ast.AST] = [n.target] if isinstance(n, (ast.For, ast.AsyncFor, ast.NamedExpr)) else \
                [i.optional_vars for i in n.items if i.optional_vars is not None]
            for root in roots:
                for bound in ast.walk(root):
                    if isinstance(bound, ast.Name):
                        _merge(typed, bound.id, None)

    def expr_type(e: ast.AST) -> str:
        if isinstance(e, ast.Name):
            if cls and e.id in ("self", "cls"):
                return cls
            if e.id in typed:
                return typed[e.id] or UNTYPED
            if e.id in module_names and not _cap(e.id):
                return FUNCTION_REF
            return _cap(e.id) or UNTYPED
        if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == "self" and cls:
            return cls_attrs.get(e.attr, UNTYPED)
        return _ctor_type(e) or UNTYPED

    out: dict[str, set[str]] = {}
    bare: set[str] = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Attribute):
            out.setdefault(n.attr, set()).add(expr_type(n.value))
        elif isinstance(n, ast.Name):
            bare.add(n.id)
    for name, kinds in out.items():
        if name in bare:
            kinds.add(FUNCTION_REF)
    return out


def _is_export_list(node: ast.stmt) -> bool:
    return isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)


def _dead_after_exit(body: list[ast.stmt]) -> list[int]:
    """Line numbers of statements that follow an unconditional return/raise/continue/break in the same block."""
    dead: list[int] = []
    for i, st in enumerate(body):
        if isinstance(st, (ast.Return, ast.Raise, ast.Continue, ast.Break)) and i + 1 < len(body):
            for later in body[i + 1:]:
                dead.extend(range(later.lineno, (getattr(later, "end_lineno", None) or later.lineno) + 1))
            break
    for st in body:
        for attr in ("body", "orelse", "finalbody", "handlers"):
            sub = getattr(st, attr, None)
            if isinstance(sub, list) and sub and isinstance(sub[0], ast.stmt):
                dead.extend(_dead_after_exit(sub))
            elif isinstance(sub, list):
                for h in sub:
                    if isinstance(h, ast.ExceptHandler):
                        dead.extend(_dead_after_exit(h.body))
    return dead


def _index_python(fv: FileView, is_test_file: bool) -> FileIndex:
    fi = FileIndex(path=fv.path, language="python")
    try:
        tree = ast.parse(fv.text)
    except SyntaxError as exc:
        fi.parse_ok = False
        fi.parse_error = f"SyntaxError line {exc.lineno}: {exc.msg}"
        return fi
    lines = fv.lines
    module_names = {a.asname or a.name.split(".")[0] for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
                    for a in n.names}

    def visit(nodes: list[ast.stmt], parent: str | None, cls_attrs: dict[str, str], cls: str | None) -> None:
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                start = min([n.lineno] + [d.lineno for d in n.decorator_list])
                end = getattr(n, "end_lineno", n.lineno) or n.lineno
                kind = "class" if isinstance(n, ast.ClassDef) else ("method" if parent else "function")
                params = [a.arg for a in n.args.args] if not isinstance(n, ast.ClassDef) else []
                sym = Symbol(
                    name=n.name, path=fv.path, start=start, end=end, kind=kind, language="python",
                    is_test=is_test_file or n.name.startswith("test_") or (kind == "class" and n.name.startswith("Test")),
                    decorators=[ast.unparse(d) for d in n.decorator_list],
                    calls=_refs(n) - {n.name} - set(params), body="\n".join(lines[start - 1:end]),
                    params=params, parent=parent, exported=not n.name.startswith("_"),
                )
                fi.symbols.append(sym)
                if isinstance(n, ast.ClassDef):
                    sym.bases = [b for b in (_ann_type(x) for x in n.bases) if b]
                    # The class's own references: bases, decorators, class-level statements. Method bodies have
                    # their own symbols; counting their references here too would credit every call made by any
                    # method to the class itself.
                    own: set[str] = set()
                    for part in [*n.bases, *n.keywords, *n.decorator_list,
                                 *(st for st in n.body if not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef,
                                                                              ast.ClassDef)))]:
                        own |= _refs(part)
                    sym.calls = own - {n.name}
                    visit(n.body, n.name, _py_class_attrs(n), n.name)
                else:   # a closure inside a method still sees the method's `self`
                    sym.receiver_types = _py_receiver_types(n, cls, cls_attrs, module_names)
                    fi.unreachable_lines.extend(_dead_after_exit(n.body))
                    visit(n.body, n.name, cls_attrs, cls)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                mod = getattr(n, "module", None) or ""
                dots = "." * (getattr(n, "level", 0) or 0)
                for a in n.names:
                    if isinstance(n, ast.ImportFrom):
                        fi.imports[a.asname or a.name] = f"{dots}{mod + '.' if mod else ''}{a.name}"
                    else:
                        fi.imports[a.asname or a.name.split(".")[0]] = a.name
            elif parent is None and not _is_export_list(n):
                fi.module_refs |= _refs(n)

    visit(tree.body, None, {}, None)
    return fi


# --- brace / indent languages ------------------------------------------------------
_DEF_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "javascript": [
        re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\("),
        re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*(?::\s*[^=]+)?=>|[A-Za-z_$][\w$]*\s*=>)"),
        re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)"),
        re.compile(r"^\s*(?:public\s+|private\s+|protected\s+|static\s+|async\s+|get\s+|set\s+)*([A-Za-z_$][\w$]*)\s*\((?:[^()]|\([^()]*\))*\)\s*(?::\s*[^{]+)?\{\s*$"),
    ],
    "php": [
        re.compile(r"^\s*(?:(?:public|private|protected|static|final|abstract)\s+)*function\s+&?\s*([A-Za-z_]\w*)\s*\("),
        re.compile(r"^\s*(?:final\s+|abstract\s+)?(?:class|trait|interface|enum)\s+([A-Za-z_]\w*)"),
    ],
    "go": [re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\("),
           re.compile(r"^\s*type\s+([A-Za-z_]\w*)\s+struct\b")],
    "java": [re.compile(r"^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:public|private|protected|static|final|abstract|synchronized|suspend|override|open)\s+)+(?:fun\s+)?(?:<[^>]+>\s+)?(?:[\w<>\[\],.? ]+\s+)?([A-Za-z_]\w*)\s*\("),
             re.compile(r"^\s*(?:public\s+|private\s+)?(?:final\s+|abstract\s+|data\s+)?class\s+([A-Za-z_]\w*)")],
    "ruby": [re.compile(r"^\s*def\s+(?:self\.)?([A-Za-z_]\w*[?!]?)"), re.compile(r"^\s*(?:class|module)\s+([A-Z]\w*)")],
}
_DEF_PATTERNS["typescript"] = _DEF_PATTERNS["javascript"]
_DEF_PATTERNS["kotlin"] = _DEF_PATTERNS["java"] + [re.compile(r"^\s*(?:suspend\s+)?fun\s+([A-Za-z_]\w*)\s*\(")]
_DEF_PATTERNS["csharp"] = _DEF_PATTERNS["java"]
_NOT_METHOD = frozenset({"if", "for", "while", "switch", "catch", "function", "return", "else", "do", "try", "with"})
_CLASS_METHOD_REF = re.compile(r"::class\s*,\s*['\"](\w+)['\"]|['\"]\w+@(\w+)['\"]")
_IMPORT_LINE = re.compile(r"^\s*(?:import\s[^(]*\bfrom\s+['\"]|import\s+['\"]|use\s+[\w\\]+(?:\s+as\s+\w+)?\s*;|"
                          r"(?:const|let|var)\s+(?:\{[^}]*\}|[\w$]+)\s*=\s*require\(\s*['\"][^'\"]+['\"]\s*\)\s*;?\s*$)")
_EXPORT_ONLY = re.compile(r"^\s*(?:module\.exports\s*=|exports\.\w+\s*=\s*\w+\s*;?\s*$|export\s*\{|"
                          r"export\s+default\s+[\w$]+\s*;?\s*$|export\s*\*)")


def _class_method_refs(text: str) -> set[str]:
    return {x for tup in _CLASS_METHOD_REF.findall(text) for x in tup if x}


_DECORATOR_LINE = re.compile(r"^\s*@[\w.]+(?:\(.*\))?\s*$|^\s*#\[[^\]]+\]\s*$")


def _block_end_braces(code_lines: list[str], start_idx: int) -> int:
    depth = 0
    seen_open = False
    for j in range(start_idx, len(code_lines)):
        for ch in code_lines[j]:
            if ch == "{":
                depth += 1
                seen_open = True
            elif ch == "}":
                depth -= 1
                if seen_open and depth <= 0:
                    return j
        if not seen_open and j > start_idx and code_lines[j].strip() and not code_lines[j].strip().startswith((".", ")", ":")):
            # Arrow function without braces or a one-line definition.
            return max(j - 1, start_idx)
        if not seen_open and code_lines[j].rstrip().endswith(";"):
            return j
    return len(code_lines) - 1


def _block_end_ruby(code_lines: list[str], start_idx: int) -> int:
    indent = len(code_lines[start_idx]) - len(code_lines[start_idx].lstrip())
    for j in range(start_idx + 1, len(code_lines)):
        s = code_lines[j]
        if s.strip() == "end" and len(s) - len(s.lstrip()) == indent:
            return j
    return len(code_lines) - 1


# --- receiver typing for the scanner languages -----------------------------------------------------------------
_TYPED_LANGS = frozenset({"javascript", "typescript", "java", "csharp", "kotlin", "go"})
_ID = r"[A-Za-z_$][\w$]*"
_DECL_NEW = re.compile(rf"\b(?:const|let|var|val)\s+({_ID})\s*(?::\s*[^=]+)?=\s*(?:await\s+)?new\s+([A-Z][\w$]*)")
_DECL_ANY = re.compile(rf"\b(?:const|let|var|val)\s+({_ID})\s*(?::[^=;]+)?=(?!=)")
_DECL_ANNOT = re.compile(rf"(?:^|[(,]|\b(?:const|let|var|val|private|public|protected|readonly)\b)\s*"
                         rf"(?:(?:private|public|protected|readonly|override)\s+)*({_ID})\s*[!?]?\s*:\s*([A-Z][\w$]*)\b"
                         r"(?!\s*[.(])", re.MULTILINE)
_DECL_JAVA = re.compile(r"\b([A-Z][\w$]*)(?:<[^<>()]*>)?(?:\[\])?\s+([a-z_$][\w$]*)\s*(?=[=;,)])")
_DECL_KT = re.compile(rf"\b(?:val|var)\s+({_ID})\s*=\s*([A-Z][\w$]*)\s*\(")
_DECL_GO = re.compile(r"\b([a-z_]\w*)\s+\*?([A-Z]\w*)\b(?!\s*[.(])")
_DECL_GO_LIT = re.compile(r"\b([a-z_]\w*)\s*:?=\s*&?([A-Z]\w*)\s*\{")
_THIS_NEW = re.compile(rf"\bthis\.({_ID})\s*=\s*new\s+([A-Z][\w$]*)")
_GO_RECV = re.compile(r"^\s*func\s*\(\s*(\w+)\s+\*?([A-Za-z_]\w*)\s*\)")
_MEMBER = re.compile(r"(?<=[\w$)\]])\s*\??\.\s*([A-Za-z_$][\w$]*)")
_CHAIN = re.compile(rf"(?<![\w$.])({_ID}(?:\s*\??\.\s*{_ID})+)")
_BARE = re.compile(rf"(?<![\w$.])({_ID})")
_BASES_EXT = re.compile(r"\bclass\s+[\w$]+(?:<[^>{]*>)?\s*(?:extends\s+([\w$.]+))?(?:[^{]*?\bimplements\s+([\w$.,\s<>]+))?")
_BASES_COLON = re.compile(r"\bclass\s+[\w$]+[^:{]*:\s*([^{]+)")


def _scan_decls(text: str, lang: str) -> dict[str, str | None]:
    """Variable -> declared/constructed class; None where any assignment leaves the type unknown."""
    news = {m.group(1): m.group(2) for m in _DECL_NEW.finditer(text)}
    hits: list[tuple[str, str]] = list(news.items())
    if lang == "go":
        hits += _DECL_GO.findall(text) + _DECL_GO_LIT.findall(text)
    elif lang in ("java", "csharp"):
        hits += [(n, t) for t, n in _DECL_JAVA.findall(text)]
    else:
        hits += _DECL_ANNOT.findall(text) + (_DECL_KT.findall(text) if lang == "kotlin" else [])
    typed: dict[str, str | None] = {}
    for name, t in hits:
        _merge(typed, name, t)
    for m in _DECL_ANY.finditer(text):              # `const x = f()`: a plain assignment leaves x untyped
        if m.group(1) not in news and not _DECL_ANNOT.search(m.group(0)) and lang not in ("java", "csharp"):
            _merge(typed, m.group(1), None)
    return typed


def _bases(header: str, lang: str) -> list[str]:
    out: list[str] = []
    if lang in ("kotlin", "csharp"):
        m = _BASES_COLON.search(header)
        if m:
            out = [re.split(r"[(<\s]", b.strip(), maxsplit=1)[0] for b in m.group(1).split(",")]
    else:
        m = _BASES_EXT.search(header)
        if m:
            out = [x for x in [m.group(1)] + (m.group(2) or "").split(",") if x]
            out = [re.split(r"[<\s]", x.strip(), maxsplit=1)[0].rsplit(".", 1)[-1] for x in out]
    return [b for b in out if _cap(b)]


_CLASS_DECL = re.compile(r"\b(class|struct|trait|interface|enum)\s+[A-Za-z_$][\w$]*")


def _drop_decl_name(text: str, name: str) -> str:
    """Blank the first non-member occurrence of `name` (its declaration)."""
    return re.sub(rf"(?<![\w$.]){re.escape(name)}(?![\w$])", " " * len(name), text, count=1)


def _scan_receivers(fi: FileIndex, masked: list[str], lang: str, typing: bool = True) -> None:
    """Parents, bases and receiver types for scanner-indexed symbols (see Symbol.receiver_types)."""
    classes = [s for s in fi.symbols if s.kind == "class"]
    attrs: dict[str, dict[str, str]] = {}
    for c in classes:    # own references only (see _index_python): lines not inside a nested member symbol
        inner = [o for o in fi.symbols if o is not c and o.kind != "class" and c.start < o.start <= c.end]
        own = [masked[i] for i in range(c.start - 1, min(c.end, len(masked)))
               if not any(o.start - 1 <= i <= o.end - 1 for o in inner)]
        c.calls = ({t for t in IDENT_RE.findall("\n".join(own)) if t not in _KEYWORDS} - {c.name}) | \
            _class_method_refs("\n".join(own))
        text = "\n".join(masked[c.start - 1:c.end])
        c.bases = _bases(masked[c.start - 1] if c.start - 1 < len(masked) else "", lang)
        a = _scan_decls(text, lang)
        a.update({n: t for n, t in _THIS_NEW.findall(text)})
        attrs[c.name] = {n: t for n, t in a.items() if t}
    module_names = {n for n in fi.imports if not n.startswith("<") and not _cap(n)}
    for s in fi.symbols:
        if s.kind == "class":
            continue
        head = masked[s.start - 1] if s.start - 1 < len(masked) else ""
        recv = _GO_RECV.match(head) if lang == "go" else None
        if recv:
            s.parent = recv.group(2)
        else:
            enclosing = [c for c in classes if c.start < s.start <= c.end]
            if enclosing:
                s.parent = max(enclosing, key=lambda c: c.start).name
        if not typing:
            continue
        text = "\n".join(masked[s.start - 1:s.end])
        typed = _scan_decls(text, lang)
        this_name = recv.group(1) if recv else ("this" if lang != "go" else None)
        cls = s.parent

        def first_type(tok: str, typed: dict[str, str | None] = typed, this_name: str | None = this_name,
                       cls: str | None = cls) -> str:
            if this_name and tok == this_name and cls:
                return cls
            if tok in typed:
                return typed[tok] or UNTYPED
            if tok in module_names:
                return FUNCTION_REF
            return _cap(tok) or UNTYPED

        out: dict[str, set[str]] = {}
        for m in _CHAIN.finditer(text):
            parts = re.split(r"\s*\??\.\s*", m.group(1))
            t0 = first_type(parts[0])
            out.setdefault(parts[1], set()).add(t0)
            t1 = attrs.get(t0, {}).get(parts[1], UNTYPED) if (parts[0] == this_name and t0 in attrs) else UNTYPED
            for k in range(2, len(parts)):
                out.setdefault(parts[k], set()).add(t1 if k == 2 else UNTYPED)
        body = _drop_decl_name(text, s.name)     # a method's own name where it is declared is no call
        bare = {b for b in _BARE.findall(re.sub(_CHAIN, " ", body))}
        for name, kinds in out.items():
            if name in bare:
                kinds.add(FUNCTION_REF)
        s.receiver_types = out


def _index_scanner(fv: FileView, is_test_file: bool) -> FileIndex:
    lang = fv.language or "javascript"
    fi = FileIndex(path=fv.path, language=lang, precision="heuristic")
    pats = _DEF_PATTERNS.get(lang, _DEF_PATTERNS["javascript"])
    code = [mask_strings(strip_comment(ln, lang)) if not is_comment_line(ln) else "" for ln in fv.lines]
    raw_code = [strip_comment(ln, lang) if not is_comment_line(ln) else "" for ln in fv.lines]
    covered: set[int] = set()
    for i, ln in enumerate(code):
        for pat in pats:
            m = pat.match(ln)
            if not m:
                continue
            name = m.group(1)
            if name in _NOT_METHOD:
                continue
            end = _block_end_ruby(code, i) if lang == "ruby" else _block_end_braces(code, i)
            start = i
            decorators: list[str] = []
            k = i - 1
            while k >= 0 and _DECORATOR_LINE.match(fv.lines[k]):
                decorators.insert(0, fv.lines[k].strip())
                start = k
                k -= 1
            body = "\n".join(raw_code[start:end + 1]) if start < i else "\n".join(raw_code[i:end + 1])
            # The declared name on its own declaration line is not a reference; elsewhere it is (recursion, or
            # `this.repo.refund()` inside a method also called refund, resolved by receiver type).
            masked_body = "\n".join([_drop_decl_name(ln, name)] + code[i + 1:end + 1])
            refs = {t for t in IDENT_RE.findall(masked_body) if t not in _KEYWORDS}
            refs |= set(_MEMBER.findall(masked_body))    # obj.delete() / obj.export(): keywords as members
            refs |= _class_method_refs(body)   # Laravel [Ctrl::class, 'method'] / 'Ctrl@method'
            kind = "class" if re.search(r"\b(?:class|struct|trait|interface|module)\b", ln) else "function"
            if kind == "function" and lang in ("javascript", "typescript") and name[:1].isupper() and re.search(r"<[A-Za-z]", body):
                kind = "component"
            fi.symbols.append(Symbol(
                name=name, path=fv.path, start=start + 1, end=end + 1, kind=kind, language=lang,
                is_test=is_test_file or bool(re.match(r"^(?:test|Test)", name)), decorators=decorators,
                calls=refs, body=body, exported=bool(re.search(r"\bexport\b|\bpublic\b|module\.exports", ln))
                or lang in ("php", "ruby", "go") and not name.startswith("_"),
            ))
            covered.update(range(i, end + 1))
            break
    # Nested symbols (methods inside classes) are found too since every line is scanned.
    for i, ln in enumerate(raw_code):
        inside = any(s.start - 1 <= i <= s.end - 1 and s.kind != "class" for s in fi.symbols)
        if not inside and not _EXPORT_ONLY.match(ln) and not _IMPORT_LINE.match(ln):   # importing is not using
            # Declaring a class is not using it: drop the declared name from `class Foo extends Base {`.
            decl = _CLASS_DECL.sub(r"\1", mask_strings(ln))
            fi.module_refs |= {t for t in IDENT_RE.findall(decl) if t not in _KEYWORDS}
            fi.module_refs |= _class_method_refs(ln)
        m_imp = re.match(r"^\s*import\s+(?:\{([^}]*)\}|([\w$]+))(?:\s*,\s*\{([^}]*)\})?\s+from\s+['\"]([^'\"]+)['\"]", ln)
        if m_imp:
            names = ",".join(x for x in (m_imp.group(1), m_imp.group(2), m_imp.group(3)) if x)
            for nm in names.split(","):
                nm = nm.strip().split(" as ")[-1].strip()
                if nm:
                    fi.imports[nm] = m_imp.group(4)
        m_req = re.match(r"^\s*(?:const|let|var)\s+(?:\{([^}]*)\}|([\w$]+))\s*=\s*require\(\s*['\"]([^'\"]+)['\"]", ln)
        if m_req:
            for nm in (m_req.group(1) or m_req.group(2) or "").split(","):
                if nm.strip():
                    fi.imports[nm.strip().split(":")[-1].strip()] = m_req.group(3)
        if not m_req:   # inline require('./x') / dynamic import('./x'): the module is loaded, nothing is named
            for n_inline, spec in enumerate(re.findall(r"\b(?:require|import)\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", ln)):
                fi.imports.setdefault(f"<inline:{i}:{n_inline}>", spec)
        m_use = re.match(r"^\s*use\s+([\w\\]+)(?:\s+as\s+(\w+))?\s*;", ln)
        if m_use:
            fi.imports[m_use.group(2) or m_use.group(1).split("\\")[-1]] = m_use.group(1)
    # Statements after an unconditional exit at the same indentation, inside a function.
    for s in fi.symbols:
        if s.kind == "class":
            continue
        body_idx = range(s.start, min(s.end, len(code)))
        for j in body_idx:
            ln = code[j - 1] if j - 1 < len(code) else ""
            if re.match(r"^\s*(?:return|throw|raise)\b", ln) and not ln.rstrip().endswith(("{", "(", "[", ",", "=>",
                                                                                           "?", ":", "&&", "||", "+")) \
                    and not re.search(r"\b(?:if|unless)\b", ln):
                ind = len(ln) - len(ln.lstrip())
                for k in range(j, min(s.end - 1, len(code))):
                    nxt = code[k]
                    if not nxt.strip():
                        continue
                    nind = len(nxt) - len(nxt.lstrip())
                    if nind == ind and not nxt.strip().startswith(("}", ")", "case ", "default:", "else", "catch", "end")):
                        fi.unreachable_lines.append(k + 1)
                    break
    if lang in _TYPED_LANGS:
        _scan_receivers(fi, code, lang)
    elif lang == "php":
        _scan_receivers(fi, code, lang, typing=False)
    return fi


_NO_CACHE = object()


def build_index(ws: Workspace, cache: IndexCache | None | object = _NO_CACHE) -> CodeIndex:
    """Index every source and test file. With a cache (default: the process-wide one), a file whose path, role,
    language and text were indexed before by the same indexer code is not parsed again (see index_cache)."""
    store = DEFAULT_CACHE if cache is _NO_CACHE else cache
    idx = CodeIndex()
    for fv in ws.files.values():
        if fv.role not in ("source", "test") or not fv.language:
            continue
        is_test = fv.role == "test"

        def build(fv: FileView = fv, is_test: bool = is_test) -> FileIndex:
            return _index_python(fv, is_test) if fv.language == "python" else _index_scanner(fv, is_test)
        if isinstance(store, IndexCache):
            idx.files[fv.path] = store.get_or_build(store.key(fv.path, fv.role, fv.language, fv.text), build)
        else:
            idx.files[fv.path] = build()
    return idx


def changed_symbols(ws: Workspace, idx: CodeIndex) -> dict[str, Symbol]:
    """Symbols whose line range contains at least one added line (production files only)."""
    out: dict[str, Symbol] = {}
    for fv in ws.files.values():
        if fv.role != "source" or not fv.changed_lines:
            continue
        fi = idx.files.get(fv.path)
        if not fi:
            continue
        for ln in fv.changed_lines:
            s = idx.enclosing(fv.path, ln)
            if s is not None and s.kind != "class":
                out[s.key] = s
    return out
