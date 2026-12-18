"""Application-wide inventory: what the whole application contains, and what evidence exists for each part.

Per-requirement verification only looks at what a requirement names. This module lists, for one commit:
  routes, pages, background jobs, data models, migrations, environment variables, external integrations,
  test files and CI configuration
with the file and line each was found at and, for routes and pages, the evidence behind them:
  runtime      an authorized runtime observation with an artifact hit that path;
  executed_test a test that calls it was executed (a supplied test run, e.g. JUnit from CI or the runner);
  test         a test calls it, but no execution result was supplied;
  none         nothing in the repository exercises it.
"A test calls it" means a test issues a request to a matching path; it says nothing about whether the test checks
the right behaviour. Every item is a pattern-based candidate, not proof that the part works.

The inventory is bound to the snapshot manifest (revision and digest). When the snapshot is partial the counts are
lower bounds, and that is said in the limitations. Files the engine does not read (e.g. .prisma, .sql) can hide
models; migrations are listed from the full path listing, which is always complete.
"""
from __future__ import annotations

import posixpath
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from app.verification.v3.changes import FileView, Workspace, materialise, parse_diff
from app.verification.v3.flags import _CONDITIONAL_CONTEXT, _FLAGISH, _GUARDS, _resolve
from app.verification.v3.frameworks import RouteDef, _segments, _served, located_routes
from app.verification.v3.lang import strip_comment
from app.verification.v3.model import FLAG_UNRESOLVED, RepoSnapshot, RuntimeObservation, TestRunResult
from app.verification.v3.runtime import admit
from app.verification.v3.tests_analysis import _HTTP_CALL, _cases_brace, _cases_python

LEVELS = ("runtime", "executed_test", "test", "none")


@dataclass
class Item:
    kind: str
    name: str
    file: str
    line: int
    framework: str = ""
    detail: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] | None = None


# --- pages ------------------------------------------------------------------------------------------------------
_NEXT_APP_PAGE = re.compile(r"(?:^|/)(?:src/)?app/(?P<route>(?:[^/]+/)*)page\.(?:tsx|jsx|ts|js|mdx)$")
_NEXT_PAGES = re.compile(r"(?:^|/)(?:src/)?pages/(?P<route>(?!api/)(?:[^/]+/)*[^/_][^/]*?)\.(?:tsx|jsx|ts|js)$")
_NUXT_PAGE = re.compile(r"(?:^|/)pages/(?P<route>(?:[^/]+/)*[^/]+?)\.vue$")
_SVELTE_PAGE = re.compile(r"(?:^|/)src/routes/(?P<route>(?:[^/]+/)*)\+page\.svelte$")


def _clean_route(parts: list[str]) -> str:
    segs = [p for p in parts if p and not (p.startswith("(") and p.endswith(")")) and not p.startswith("@")]
    if segs and segs[-1] == "index":
        segs = segs[:-1]
    return "/" + "/".join(segs)


def _pages(ws: Workspace) -> list[Item]:
    out: list[Item] = []
    for path, fv in ws.files.items():
        if fv.role not in ("source", "template"):
            continue
        for rx, fw in ((_NEXT_APP_PAGE, "nextjs"), (_SVELTE_PAGE, "sveltekit")):
            m = rx.search(path)
            if m:
                out.append(Item("page", _clean_route(m.group("route").split("/")), path, 1, fw))
                break
        else:
            m = _NEXT_PAGES.search(path)
            if m and "/components/" not in path:
                out.append(Item("page", _clean_route(m.group("route").split("/")), path, 1, "nextjs"))
                continue
            m = _NUXT_PAGE.search(path)
            if m:
                out.append(Item("page", _clean_route(m.group("route").split("/")), path, 1, "nuxt"))
    return out


# --- background jobs ----------------------------------------------------------------------------------------------
_PY_TASK_DECORATOR = re.compile(r"^\s*@(?:[\w.]+\.)?(shared_task|task|scheduled_job|periodic_task|job)\b")
_DEF = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)|^\s*(?:public\s+|private\s+|protected\s+)?(?:void\s+|\w+\s+)?(\w+)\s*\(")
_ARQ_FUNCTIONS = re.compile(r"\bfunctions\s*(?::\s*[\w\[\], ]+)?=\s*\[([^\]]*)\]", re.DOTALL)
_ARQ_CRON = re.compile(r"\bcron\s*\(\s*([A-Za-z_][\w.]*)")
_ADD_JOB = re.compile(r"\badd_job\s*\(\s*([A-Za-z_][\w.]*)")
_SPRING_SCHEDULED = re.compile(r"^\s*@Scheduled\b")
_CLASS_JOB = re.compile(r"\bclass\s+(\w+)\b[^{\n]*(?:implements\s+[^{\n]*\bShouldQueue\b|<\s*(?:ApplicationJob|"
                        r"ActiveJob::Base)\b)")
_SIDEKIQ = re.compile(r"\binclude\s+Sidekiq::(?:Job|Worker)\b")
_NODE_JOB = re.compile(r"\b(?:cron\.schedule|schedule\.scheduleJob)\s*\(\s*['\"`]([^'\"`]+)['\"`]|"
                       r"\bnew\s+Worker\s*\(\s*['\"`]([^'\"`]+)['\"`]|\bagenda\.define\s*\(\s*['\"`]([^'\"`]+)['\"`]|"
                       r"\b(\w+)\.process\s*\(\s*['\"`]([^'\"`]+)['\"`]")


def _top_level_items(text: str) -> list[str]:
    items: list[str] = []
    depth = 0
    cur: list[str] = []
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            items.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    items.append("".join(cur))
    return [i.strip() for i in items if i.strip()]


_WRAPPERS = frozenset({"cast", "Any", "func", "partial", "functools", "staticmethod", "classmethod"})


def _job_ref(expr: str) -> str | None:
    """The function a job entry refers to: `func(run_job, max_tries=1)` -> run_job,
    `cast(Any, capture_errors("x")(sweep))` -> sweep. Strings and keyword arguments are not references."""
    expr = re.sub(r"(['\"]).*?\1", "", expr)
    expr = re.sub(r"\b\w+\s*=\s*[^,()]*", "", expr)
    refs = [r.split(".")[-1] for r in re.findall(r"[A-Za-z_][\w.]*", expr)]
    refs = [r for r in refs if r not in _WRAPPERS]
    return refs[-1] if refs else None


def _balanced_args(text: str, start: int) -> str:
    """The text between the parenthesis opened just before `start` and its match."""
    depth = 1
    for j in range(start, min(len(text), start + 2000)):
        ch = text[j]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[start:j]
    return text[start:start + 2000]


def _next_def(lines: list[str], i: int) -> str | None:
    for j in range(i + 1, min(i + 8, len(lines))):
        m = _DEF.match(lines[j])
        if m and not lines[j].lstrip().startswith("@"):
            return m.group(1) or m.group(2)
    return None


def _jobs(ws: Workspace) -> list[Item]:
    out: list[Item] = []
    for path, fv in ws.files.items():
        if fv.role != "source":
            continue
        lines = [strip_comment(ln, fv.language) for ln in fv.lines]
        text = "\n".join(lines)
        for i, ln in enumerate(lines):
            m = _PY_TASK_DECORATOR.match(ln) if fv.language == "python" else None
            if m:
                name = _next_def(lines, i)
                if name:
                    out.append(Item("job", name, path, i + 1, "python-task", {"decorator": m.group(1)}))
            if fv.language == "java" and _SPRING_SCHEDULED.match(ln):
                name = _next_def(lines, i)
                if name:
                    out.append(Item("job", name, path, i + 1, "spring-scheduled"))
            m2 = _CLASS_JOB.search(ln)
            if m2:
                out.append(Item("job", m2.group(1), path, i + 1, "queued-class"))
            if _SIDEKIQ.search(ln):
                cls = next((re.search(r"\bclass\s+(\w+)", lines[j]) for j in range(i, -1, -1)
                            if re.search(r"\bclass\s+(\w+)", lines[j])), None)
                out.append(Item("job", cls.group(1) if cls else posixpath.basename(path), path, i + 1, "sidekiq"))
            for m3 in _NODE_JOB.finditer(ln):
                name = next(g for g in (m3.group(1), m3.group(2), m3.group(3), m3.group(5)) if g)
                out.append(Item("job", name, path, i + 1, "node-queue"))
        if fv.language == "python":
            for m4 in _ARQ_FUNCTIONS.finditer(text):
                # each element is a function reference, possibly wrapped: capture_errors(ingestion.ingest_push)
                for element in _top_level_items(m4.group(1)):
                    name = _job_ref(element)
                    if name:
                        out.append(Item("job", name, path, text.count("\n", 0, m4.start()) + 1, "arq"))
            for rx, fw in ((_ARQ_CRON, "arq-cron"), (_ADD_JOB, "apscheduler")):
                for m5 in rx.finditer(text):
                    args = _top_level_items(_balanced_args(text, m5.end() - len(m5.group(1))))
                    name = _job_ref(args[0]) if args else None
                    if name:
                        out.append(Item("job", name, path, text.count("\n", 0, m5.start()) + 1, fw,
                                        {"scheduled": True}))
    return out


# --- data models and migrations -----------------------------------------------------------------------------------
_MODEL_CLASS = [
    (re.compile(r"^\s*class\s+(\w+)\s*\((?:[^)]*\b(?:Base|DeclarativeBase|db\.Model|Model)\b[^)]*)\)\s*:"), "python-orm"),
    (re.compile(r"^\s*class\s+(\w+)\s*\([^)]*\bSQLModel\b[^)]*table\s*=\s*True"), "sqlmodel"),
    (re.compile(r"^\s*class\s+(\w+)\s*<\s*(?:ApplicationRecord|ActiveRecord::Base)\b"), "activerecord"),
    (re.compile(r"^\s*(?:final\s+)?class\s+(\w+)\s+extends\s+(?:Model|Authenticatable)\b"), "eloquent"),
]
_ENTITY = re.compile(r"^\s*@(?:Entity|Table|Document)\b")
_CLASS_NAME = re.compile(r"\bclass\s+(\w+)")
_MIGRATION_PATH = [
    (re.compile(r"(?:^|/)(?:alembic|migrations)/versions/[^/]+\.py$"), "alembic"),
    (re.compile(r"(?:^|/)migrations/\d{4}_[^/]+\.py$"), "django"),
    (re.compile(r"(?:^|/)db/migrate/\d+_[^/]+\.rb$"), "rails"),
    (re.compile(r"(?:^|/)database/migrations/[^/]+\.php$"), "laravel"),
    (re.compile(r"(?:^|/)prisma/migrations/[^/]+/migration\.sql$"), "prisma"),
    (re.compile(r"(?:^|/)db/migration/V\d+[^/]*__[^/]+\.sql$"), "flyway"),
    (re.compile(r"(?:^|/)migrations/\d{8,}[-_][^/]+\.(?:ts|js)$"), "node"),
]


def _models(ws: Workspace) -> list[Item]:
    out: list[Item] = []
    for path, fv in ws.files.items():
        if fv.role != "source":
            continue
        lines = fv.lines
        for i, ln in enumerate(lines):
            for rx, fw in _MODEL_CLASS:
                m = rx.match(ln)
                if m and m.group(1) not in ("Base", "Model"):
                    out.append(Item("model", m.group(1), path, i + 1, fw))
                    break
            if _ENTITY.match(ln):
                for j in range(i + 1, min(i + 6, len(lines))):
                    c = _CLASS_NAME.search(lines[j])
                    if c:
                        out.append(Item("model", c.group(1), path, j + 1, "entity-annotation"))
                        break
    unique: dict[tuple[str, str], Item] = {}
    for model in out:
        unique.setdefault((model.file, model.name), model)
    return list(unique.values())


def _migrations(all_paths: list[str]) -> list[Item]:
    out = []
    for p in all_paths:
        for rx, fw in _MIGRATION_PATH:
            if rx.search(p):
                out.append(Item("migration", posixpath.basename(posixpath.dirname(p)) if fw == "prisma"
                                else posixpath.basename(p), p, 1, fw))
                break
    return sorted(out, key=lambda m: m.file)


# --- environment variables ------------------------------------------------------------------------------------------
_ENV_READ = [
    re.compile(r"\b(?:os\.getenv|os\.environ\.get|getenv|os\.Getenv|System\.getenv|ENV\.fetch|env)\s*\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"\bos\.environ\s*\[\s*['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"\b(?:process\.env|import\.meta\.env)\.([A-Z][A-Z0-9_]+)\b"),
    re.compile(r"\b(?:process\.env|import\.meta\.env)\s*\[\s*['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"\bENV\s*\[\s*['\"]([A-Z][A-Z0-9_]+)['\"]"),
]
_SETTINGS_ALIAS = re.compile(r"\balias\s*=\s*['\"]([A-Z][A-Z0-9_]+)['\"]")
_DECLARE_FILE = re.compile(r"(?:^|/)(?:\.env(?:\.[\w-]+)*\.(?:example|sample|template|dist|defaults)|env\.example|"
                           r"docker-compose[\w.-]*\.ya?ml|compose[\w.-]*\.ya?ml|app\.json|render\.ya?ml|fly\.toml|"
                           r"vercel\.json|netlify\.toml|[\w.-]*\.ya?ml)$")
_DECLARED_KEY = re.compile(r"^\s*(?:-\s*)?(?:export\s+)?([A-Z][A-Z0-9_]{1,})\s*[:=]|\bname:\s*['\"]?([A-Z][A-Z0-9_]+)\b|"
                           r"\$\{([A-Z][A-Z0-9_]+)", re.MULTILINE)


def _env_vars(ws: Workspace) -> list[Item]:
    reads: dict[str, Item] = {}
    for path, fv in ws.files.items():
        if fv.role not in ("source", "config"):
            continue
        settings_file = "BaseSettings" in fv.text
        for i, raw in enumerate(fv.lines):
            ln = strip_comment(raw, fv.language) if fv.language else raw
            names = [m.group(1) for rx in _ENV_READ for m in rx.finditer(ln)]
            if settings_file:
                names += _SETTINGS_ALIAS.findall(ln)
            for n in names:
                item = reads.setdefault(n, Item("env_var", n, path, i + 1, detail={"read_in": []}))
                if len(item.detail["read_in"]) < 10:
                    item.detail["read_in"].append(f"{path}:{i + 1}")
    declared: dict[str, str] = {}
    for path, fv in ws.files.items():
        if fv.role == "config" and _DECLARE_FILE.search(path):
            for m in _DECLARED_KEY.finditer(fv.text):
                key = m.group(1) or m.group(2) or m.group(3)
                declared.setdefault(key, path)
    for name, item in reads.items():
        item.detail["declared_in"] = declared.get(name)
    return sorted(reads.values(), key=lambda x: x.name)


# --- feature flags --------------------------------------------------------------------------------------------------
_FLAG_IGNORE = frozenset({"DEBUG", "TESTING", "NODE_ENV", "ENV", "ENVIRONMENT", "APP_ENV"})
# a call to a flag helper with a literal key: require_feature_flag("x"), is_feature_enabled("x"), useFeatureFlag('x'),
# Feature::active('x'), posthog.isFeatureEnabled('x'). Usually stored at runtime (database, flag service).
_FLAG_CALL = re.compile(r"\b(?:\w*[Ff]eature_?[Ff]lag\w*|\w*is_?[Ff]eature_?[Ee]nabled\w*|use[A-Z]?\w*Flag|"
                        r"Feature::active|getFeatureFlag|isFeatureEnabled)\s*\(\s*(?:\w+\s*,\s*)?(?:(?:key|name|flag)\s*=\s*)?"
                        r"['\"]([\w.:-]+)['\"]")
_FLAG_DEFINITION = re.compile(r"\b(?:create|update|delete|list|get)_feature_flags?\b|\bdef\s|\bfunction\s")


def _in_quotes(code: str, pos: int) -> bool:
    """Whether `pos` lies inside a single-line string literal ('...', "...", `...`)."""
    quote: str | None = None
    i = 0
    while i < pos:
        ch = code[i]
        if ch == "\\":
            i += 2
            continue
        if quote is None and ch in "'\"`":
            quote = ch
        elif ch == quote:
            quote = None
        i += 1
    return quote is not None


def _feature_flags(ws: Workspace) -> list[Item]:
    """Flags that gate code, found with the same guards the verdict engine uses, and their production state from the
    same resolver: on / off / unresolved (no configuration in the snapshot sets it)."""
    seen: dict[str, Item] = {}
    called: set[str] = set()
    for path, fv in ws.files.items():
        if fv.role != "source":
            continue
        strings = _string_lines(fv) if fv.language == "python" else set()
        for i, raw in enumerate(fv.lines, 1):
            if i in strings:
                continue
            code = strip_comment(raw, fv.language)
            for m in _FLAG_CALL.finditer(code):
                if _FLAG_DEFINITION.search(code[:m.start()]) or _in_quotes(code, m.start()):
                    continue
                key = m.group(1)
                called.add(key)
                item = seen.setdefault(key, Item("feature_flag", key, path, i, detail={"gates": []}))
                if len(item.detail["gates"]) < 10:
                    item.detail["gates"].append(f"{path}:{i}")
            if not _CONDITIONAL_CONTEXT.search(code):
                continue
            for pat in _GUARDS:
                g = pat.search(code)
                if not g or _in_quotes(code, g.start()):
                    continue
                key = g.group(1)
                if key.upper() in _FLAG_IGNORE or not _FLAGISH.search(key):
                    break
                item = seen.setdefault(key, Item("feature_flag", key, path, i, detail={"gates": []}))
                if len(item.detail["gates"]) < 10:
                    item.detail["gates"].append(f"{path}:{i}")
                break
    for key, item in seen.items():
        state, why = _resolve(key, ws)
        if key in called and not why.startswith(("enabled in production", "disabled in production")):
            # a runtime-checked flag (database, flag service): a code default elsewhere is not its production value
            item.detail["code_default"] = why if state != FLAG_UNRESOLVED else None
            state, why = FLAG_UNRESOLVED, ("checked through a flag helper at runtime (e.g. a database or flag "
                                           "service); its production value is not in the repository")
        item.detail["production_state"] = state
        item.detail["why"] = why
    return sorted(seen.values(), key=lambda x: x.name)


# --- integrations ---------------------------------------------------------------------------------------------------
INTEGRATIONS: dict[str, tuple[str, ...]] = {
    "Stripe": ("stripe", "@stripe/stripe-js", "stripe/stripe-php", "stripe-go"),
    "Resend": ("resend",),
    "SendGrid": ("@sendgrid/mail", "sendgrid"),
    "Postmark": ("postmark", "postmarker"),
    "Mailgun": ("mailgun.js", "mailgun"),
    "Twilio": ("twilio",),
    "AWS": ("boto3", "aws-sdk", "@aws-sdk/", "aws/aws-sdk-php", "github.com/aws/aws-sdk-go"),
    "Google Cloud": ("google-cloud-", "@google-cloud/"),
    "Sentry": ("sentry-sdk", "@sentry/", "sentry/sentry-laravel", "sentry-ruby"),
    "OpenAI": ("openai",),
    "Anthropic": ("anthropic", "@anthropic-ai/sdk"),
    "GitHub": ("@octokit/", "octokit", "pygithub", "github.com/google/go-github"),
    "Slack": ("@slack/", "slack-sdk", "slack_sdk", "slack-ruby-client"),
    "Firebase": ("firebase", "firebase-admin"),
    "Supabase": ("@supabase/", "supabase"),
    "Clerk": ("@clerk/",),
    "Auth0": ("auth0", "@auth0/"),
    "PostHog": ("posthog", "posthog-js", "posthog-node"),
    "Segment": ("@segment/", "analytics-python"),
    "PayPal": ("@paypal/", "paypal-rest-sdk", "paypalrestsdk"),
    "Plaid": ("plaid", "plaid-python"),
}
# a quoted name ("stripe>=9", "@sentry/nextjs": ...), a bare name at the start of a line (requirements.txt,
# pyproject tables: boto3 = "^1"), a Gemfile gem, or a go.mod module path
# import names that differ from the package name a manifest declares
IMPORT_NAMES: dict[str, tuple[str, ...]] = {
    "AWS": ("boto3", "botocore", "aioboto3"),
    "Google Cloud": ("google.cloud",),
    "Sentry": ("sentry_sdk",),
    "GitHub": ("github",),
    "Slack": ("slack_sdk", "slack_bolt"),
    "Segment": ("analytics",),
    "PayPal": ("paypalrestsdk",),
    "Firebase": ("firebase_admin",),
}
_DEP_TOKEN = re.compile(r"['\"](@?[A-Za-z0-9][\w./-]*)|^\s*(@?[A-Za-z0-9][\w./-]*)\s*(?:[=:<>~!^\[;]|$)|"
                        r"\bgem\s+['\"]([\w-]+)|^\s*(?:require\s+)?(github\.com/[\w./-]+)")


def _sdk_of(dep: str) -> str | None:
    d = dep.lower()
    for name, keys in INTEGRATIONS.items():
        for k in keys:
            if d == k or (k.endswith(("/", "-")) and d.startswith(k)):
                return name
    return None


def _integrations(ws: Workspace) -> list[Item]:
    found: dict[str, Item] = {}
    for path, fv in ws.files.items():
        if fv.role != "manifest":
            continue
        for i, ln in enumerate(fv.lines):
            for m in _DEP_TOKEN.finditer(ln):
                dep = next((g for g in m.groups() if g), "")
                sdk = _sdk_of(dep)
                if sdk:
                    item = found.setdefault(sdk, Item("integration", sdk, path, i + 1,
                                                      detail={"packages": [], "used_in": []}))
                    if dep not in item.detail["packages"]:
                        item.detail["packages"].append(dep)
    if found:
        keys = {sdk: [p.lower().rstrip("/-") for p in item.detail["packages"]] + list(IMPORT_NAMES.get(sdk, ()))
                for sdk, item in found.items()}
        for path, fv in ws.files.items():
            if fv.role != "source":
                continue
            imports = _imports(fv)
            for sdk, item in found.items():
                hit = next((n for n, mod in imports if any(_module_is(mod, k) for k in keys[sdk])), None)
                if hit is not None and len(item.detail["used_in"]) < 20:
                    item.detail["used_in"].append(f"{path}:{hit}")
    return sorted(found.values(), key=lambda x: x.name)


_IMPORT_STMT = {
    "python": re.compile(r"^\s*(?:from\s+([\w.]+)\s+import\b|import\s+([\w.]+))"),
    "brace": re.compile(r"""\bfrom\s+['"]([^'"]+)['"]|\brequire\s*\(\s*['"]([^'"]+)['"]|^\s*import\s+['"]([^'"]+)['"]|"""
                        r"""\bimport\s*\(\s*['"]([^'"]+)['"]"""),
    "php": re.compile(r"^\s*use\s+([\w\\]+)"),
    "ruby": re.compile(r"""^\s*require\s+['"]([^'"]+)['"]"""),
    "go": re.compile(r"""^\s*(?:import\s+)?(?:\w+\s+)?"([\w./-]+)"\s*$"""),
    "java": re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)"),
}


def _imports(fv: FileView) -> list[tuple[int, str]]:
    """(line, imported module) for each import statement; text inside Python strings is not an import."""
    lang = fv.language or ""
    rx = _IMPORT_STMT.get(lang) or (_IMPORT_STMT["brace"] if lang in ("typescript", "javascript") else
                                    _IMPORT_STMT["java"] if lang in ("kotlin", "scala") else None)
    if rx is None:
        return []
    skip = _string_lines(fv) if lang == "python" else set()
    out = []
    for n, ln in enumerate(fv.lines, 1):
        if n in skip:
            continue
        for m in rx.finditer(ln):
            mod = next((g for g in m.groups() if g), None)
            if mod:
                out.append((n, mod.lower().replace("\\", "/")))
    return out


def _module_is(module: str, key: str) -> bool:
    key = key.replace("\\", "/")
    return module == key or module.startswith((key + ".", key + "/")) or (key.endswith("/") and module.startswith(key))


# --- tests and CI ---------------------------------------------------------------------------------------------------
_CI_PATH = re.compile(r"(?:^|/)(?:\.github/workflows/[^/]+\.ya?ml|\.gitlab-ci\.ya?ml|\.circleci/config\.ya?ml|"
                      r"Jenkinsfile|azure-pipelines\.ya?ml|bitbucket-pipelines\.ya?ml|\.buildkite/[^/]+\.ya?ml)$")


def _cases(fv: FileView) -> list[Any]:
    try:
        return _cases_python(fv) if fv.language == "python" else _cases_brace(fv)
    except Exception:  # noqa: BLE001 — an unparseable test file has no recognised cases
        return []


@dataclass
class _Call:
    method: str | None
    segs: list[str]
    case: str
    is_visit: bool


def _test_calls(ws: Workspace) -> tuple[list[Item], list[_Call]]:
    files: list[Item] = []
    calls: list[_Call] = []
    for path, fv in ws.files.items():
        if fv.role != "test":
            continue
        cases = _cases(fv)
        files.append(Item("test_file", path, path, 1, fv.language or "", {"cases": len(cases)}))
        for c in cases:
            for m in _HTTP_CALL.finditer(c.body):
                verb = (m.group("verb") or "").lower()
                method = (m.group("method") or "").lower() or (verb if verb in ("get", "post", "put", "patch",
                                                                                 "delete") else None)
                raw = m.group("path")
                if "://" in raw:
                    raw = "/" + raw.split("://", 1)[1].split("/", 1)[-1]
                raw = raw.split("?")[0]
                calls.append(_Call(method, _segments(raw), f"{path}::{c.name}", verb in ("goto", "visit")))
    return files, calls


def _level(tests: list[str], executed: list[dict[str, str]], runtime: list[dict[str, Any]]) -> str:
    if runtime:
        return "runtime"
    if executed:
        return "executed_test"
    return "test" if tests else "none"


def _attach_evidence(items: list[Item], calls: list[_Call], runs: list[TestRunResult],
                     runtime: list[RuntimeObservation]) -> None:
    run_by_case: dict[str, list[TestRunResult]] = {}
    for r in runs:
        run_by_case.setdefault(r.name, []).append(r)
    admitted, _ = admit(runtime)
    for it in items:
        segs = _segments(it.name)
        method = it.detail.get("method")
        certain = it.detail.get("path_certain", it.kind == "page")

        def hits(req_method: str | None, req_segs: list[str], method: str | None = method, segs: list[str] = segs,
                 certain: bool = certain) -> bool:
            if certain:
                return _exact(req_method, req_segs, method, segs)
            return _served(req_method, req_segs, [(method, segs)])
        tests = sorted({c.case for c in calls if (c.is_visit or it.kind == "route") and hits(c.method, c.segs)})
        executed = []
        for case in tests:
            path, name = case.split("::", 1)
            for r in run_by_case.get(name, []):
                if r.path in (None, path) or (r.path and path.endswith(r.path)):
                    executed.append({"test": case, "outcome": r.outcome, "source": r.source})
        observed = []
        for o in admitted:
            if not o.target:
                continue
            tpath = "/" + o.target.split("://", 1)[-1].split("/", 1)[-1] if "://" in o.target else o.target
            if hits(None, _segments(tpath.split("?")[0])):
                observed.append({"result": o.result, "method": o.method, "artifact": o.artifact})
        failing = any(e["outcome"] in ("failed", "error") for e in executed) or any(
            o["result"] == "fail" for o in observed)
        it.evidence = {"level": _level(tests, executed, observed), "failing": failing,
                       "path_match": "exact" if certain else "suffix (the route may sit under an unknown prefix)",
                       "tests": tests[:20], "tests_total": len(tests),
                       "executed": executed[:20], "runtime": observed[:20]}


# --- routes ---------------------------------------------------------------------------------------------------------
_CLIENT_RECEIVER = re.compile(r"\b(?:client|http|httpx|requests|session|axios|ky|got|superagent|request|fetcher|"
                              r"api[A-Z]?\w*Client|\w*[Cc]lient|instance|agent|supertest|chai)\s*\.\s*"
                              r"(?:get|post|put|patch|delete|all|route)\s*\(")


def _string_lines(fv: FileView) -> set[int]:
    """1-based lines that lie inside a Python triple-quoted string (fixtures, generated code, docstrings)."""
    inside: set[int] = set()
    quote: str | None = None
    for n, ln in enumerate(fv.lines, 1):
        if quote is not None:
            inside.add(n)
        for m in re.finditer(r'"""|\'\'\'', ln):
            if quote is None:
                quote = m.group(0)
            elif m.group(0) == quote:
                quote = None
    return inside


def _served_route(r: RouteDef, ws: Workspace, strings: dict[str, set[int]]) -> bool:
    """The engine's route table errs towards "served" (it only has to avoid false 'route missing' findings); the
    inventory lists what the application serves, so it drops matches that are not registrations."""
    fv = ws.files.get(r.file)
    line = fv.line(r.line).strip() if fv else ""
    if fv is not None and fv.language == "python":
        if r.file not in strings:
            strings[r.file] = _string_lines(fv)
        if r.line in strings[r.file]:
            return False          # inside a triple-quoted string
        if re.match(r"""[rbuf]*['"]""", line) or re.search(r"""\bf?['"][^'"]*\bpath\s*\(""", line):
            return False          # the registration is itself text in a string literal
    if r.framework == "express-style":
        if line.startswith("@"):
            return False          # a decorator, already listed by the decorator pattern
        if fv is not None and fv.language == "python":
            return False          # Python registers routes with decorators; x.get('/p') there is an HTTP client
        if _CLIENT_RECEIVER.search(line):
            return False
    if r.framework == "decorator" and fv is not None and fv.language == "python":
        nxt = next((fv.line(j).strip() for j in range(r.line + 1, r.line + 12)
                    if fv.line(j).strip() and not fv.line(j).strip().startswith(("@", ")", "]", "#"))), "")
        if not nxt.startswith(("def ", "async def ")) and not _continues_call(fv, r.line):
            return False          # e.g. an example in a docstring, not a decorator on a function
    if r.framework == "django" and fv is not None and "urlpatterns" not in fv.text:
        return False
    if r.framework == "laravel" and not r.file.endswith(".php"):
        return False
    return not (r.framework == "rails" and not r.file.endswith(".rb"))


_ROUTER_DEF = re.compile(r"^\s*(\w+)\s*(?::\s*[\w.]+\s*)?=\s*(?:fastapi\.)?(APIRouter|FastAPI|Blueprint|Flask)\s*\(",
                         re.MULTILINE)
_PREFIX_ARG = re.compile(r"\b(?:url_)?prefix\s*=\s*['\"]([^'\"]*)['\"]")
_JS_APP_DEF = re.compile(r"\b(?:const|let|var)\s+(\w+)\s*=\s*(?:express|fastify|Fastify)\s*\(|"
                         r"\b(?:const|let|var)\s+(\w+)\s*=\s*new\s+Hono\s*\(")
_PREFIXED_MOUNT = re.compile(r"\binclude_router\s*\([^)]*\bprefix\s*=|\bregister_blueprint\s*\([^)]*url_prefix\s*=")


_EMPTY_DECORATOR = re.compile(r"^\s*@\w+\s*\.\s*(get|post|put|patch|delete|api_route|route)\s*\(\s*(['\"])\2")


def _empty_path_routes(ws: Workspace) -> list[RouteDef]:
    """`@router.get("")`: the route is the router's prefix itself. The engine's route table cannot use these (it
    does not know prefixes), so only the inventory adds them."""
    out = []
    for path, fv in ws.files.items():
        if fv.role != "source" or fv.language != "python":
            continue
        for i, ln in enumerate(fv.lines):
            m = _EMPTY_DECORATOR.match(ln)
            if m:
                verb = m.group(1)
                out.append(RouteDef(verb if verb not in ("route", "api_route") else None, [], "", path, i + 1,
                                    "decorator"))
    return out


def _continues_call(fv: FileView, line: int) -> bool:
    """A decorator whose arguments span several lines: find the def after its closing line."""
    text = "\n".join(fv.lines[line - 1:line + 30])
    start = text.find("(")
    if start < 0:
        return False
    args = _balanced_args(text, start + 1)
    after = text[start + 1 + len(args) + 1:].lstrip()
    while after.startswith("@"):
        after = after.split("\n", 1)[1].lstrip() if "\n" in after else ""
    return after.startswith(("def ", "async def "))


def _full_path(r: RouteDef, ws: Workspace, mounts_with_prefix: bool) -> tuple[str, bool]:
    """(path as served, whether that is certain). Certain: Next.js file routes; a FastAPI/Flask object whose prefix
    is declared in the same file when nothing in the repository mounts routers under a further prefix; an Express/
    Fastify/Hono app object (not a router) created in the same file. Anything else may sit under a mount prefix."""
    raw = r.path if r.path.startswith("/") else "/" + r.path
    if r.framework == "nextjs":
        return raw, True
    fv = ws.files.get(r.file)
    if fv is None:
        return raw, False
    line = fv.line(r.line).strip()
    obj = re.match(r"@?(\w+)\s*\.", line)
    if r.framework == "decorator" and obj:
        for d in _ROUTER_DEF.finditer(fv.text):
            if d.group(1) != obj.group(1):
                continue
            if d.group(2) in ("FastAPI", "Flask"):
                return raw, True           # the application object itself: nothing can mount it under a prefix
            args = _balanced_args(fv.text, d.end())
            # only the router's own keyword arguments, not a prefix= inside a nested call
            top = [a for a in _top_level_items(args) if re.match(r"(?:url_)?prefix\s*=", a)]
            pre = _PREFIX_ARG.search(top[0]) if top else None
            tail = "" if r.path == "" else raw
            # the router's own prefix is known; a mount elsewhere may add another one in front of it
            return ((pre.group(1).rstrip("/") if pre else "") + tail) or "/", not mounts_with_prefix
    if r.framework == "express-style" and obj:
        for m in _JS_APP_DEF.finditer(fv.text):
            if obj.group(1) in (m.group(1), m.group(2)):
                return raw, True
    return raw, False


def _exact(method: str | None, segs: list[str], route_method: str | None, route_segs: list[str]) -> bool:
    if method and route_method and method != route_method:
        return False
    return len(segs) == len(route_segs) and all(a == "*" or b == "*" or a == b
                                                 for a, b in zip(segs, route_segs, strict=True))


# --- entry point ----------------------------------------------------------------------------------------------------
def build_inventory(snapshot: RepoSnapshot, *, test_runs: list[TestRunResult] | None = None,
                    runtime: list[RuntimeObservation] | None = None) -> dict[str, Any]:
    ws = materialise(parse_diff(""), snapshot)
    mounts_with_prefix = any(_PREFIXED_MOUNT.search(fv.text) for fv in ws.files.values() if fv.role == "source")
    routes: list[Item] = []
    strings: dict[str, set[int]] = {}
    for r in located_routes(ws) + _empty_path_routes(ws):
        if not _served_route(r, ws, strings):
            continue
        full, certain = _full_path(r, ws, mounts_with_prefix)
        routes.append(Item("route", full, r.file, r.line, r.framework,
                           {"method": r.method, "path": r.path, "path_certain": certain}))
    pages = _pages(ws)
    test_files, calls = _test_calls(ws)
    _attach_evidence(routes + pages, calls, list(test_runs or []), list(runtime or []))
    all_paths = list(snapshot.all_paths or snapshot.files)
    ci = [Item("ci", p, p, 1) for p in all_paths if _CI_PATH.search(p)]
    items = routes + pages + _jobs(ws) + _models(ws) + _migrations(all_paths) + _env_vars(ws) + _feature_flags(ws) + \
        _integrations(ws) + test_files + ci
    manifest = snapshot.manifest
    limitations = [
        ("Items are found by recognising framework patterns: a listed item is a candidate, and parts built in ways "
         "the patterns do not recognise are missing."),
        ("'test' evidence means a test sends a request to a matching path; it does not show the test checks the "
         "right behaviour."),
        ("Routes a framework adds by itself (e.g. FastAPI /docs, /redoc, /openapi.json; Django admin) are not "
         "declared in the code and are not listed."),
    ]
    if not snapshot.complete:
        limitations.append("The repository snapshot is partial: every count is a lower bound.")
    if manifest is not None:
        limitations += manifest.limitations()
        unread = [p for p, e in manifest.entries.items() if p.endswith((".prisma", ".sql", ".graphql"))
                  and e.status != "included"]
        if unread:
            limitations.append(f"{len(unread)} schema file(s) (.prisma/.sql/.graphql) are not read: data models "
                               "declared only there are not listed.")
    by_kind: dict[str, int] = {}
    for it in items:
        by_kind[it.kind] = by_kind.get(it.kind, 0) + 1
    exercised = [it for it in routes + pages if it.evidence]
    levels = {lv: sum(1 for it in exercised if it.evidence and it.evidence["level"] == lv) for lv in LEVELS}
    gaps = {
        "routes_without_tests": [f"{it.detail.get('method') or 'any'} {it.name} ({it.file}:{it.line})"
                                 for it in routes if it.evidence and it.evidence["level"] == "none"][:200],
        "pages_without_tests": [f"{it.name} ({it.file})" for it in pages
                                if it.evidence and it.evidence["level"] == "none"][:200],
        "failing": [f"{it.kind} {it.name} ({it.file}:{it.line})" for it in routes + pages
                    if it.evidence and it.evidence["failing"]],
        "env_vars_not_declared": [it.name for it in items if it.kind == "env_var" and not it.detail.get("declared_in")],
        "integrations_not_imported": [it.name for it in items
                                      if it.kind == "integration" and not it.detail.get("used_in")],
        "flags_not_resolved": [it.name for it in items if it.kind == "feature_flag"
                               and it.detail.get("production_state") == FLAG_UNRESOLVED],
        "no_ci_configuration": not ci,
    }
    return {
        "snapshot": manifest.summary() if manifest else {"revision": snapshot.revision, "manifest": None},
        "complete": bool(snapshot.complete),
        "counts": by_kind,
        "evidence_levels": levels,
        "gaps": gaps,
        "limitations": limitations,
        "items": [asdict(it) for it in items],
    }
