"""Application-wide inventory: routes, pages, jobs, models, migrations, env vars, integrations, tests and CI are
listed with file and line, and routes/pages carry the strongest evidence that exists for them, never more."""
from __future__ import annotations

import json

from app.verification.v3.inventory import build_inventory
from app.verification.v3.manifest import SnapshotManifest
from app.verification.v3.model import RepoSnapshot, RuntimeObservation
from app.verification.v3.model import TestRunResult as Run


def _snap(files: dict[str, str], *, extra_paths: list[str] | None = None, complete: bool = True) -> RepoSnapshot:
    return RepoSnapshot(files=dict(files), complete=complete, all_paths=sorted([*files, *(extra_paths or [])]),
                        revision="a" * 40)


def _items(inv: dict, kind: str) -> list[dict]:
    return [i for i in inv["items"] if i["kind"] == kind]


def _names(inv: dict, kind: str) -> set[str]:
    return {i["name"] for i in _items(inv, kind)}


FASTAPI_APP = {
    "app/main.py": (
        "from fastapi import FastAPI\nfrom app.routers import coupons\n\napp = FastAPI()\n"
        "app.include_router(coupons.router)\n\n\n@app.get('/health')\ndef health():\n    return {}\n"
    ),
    "app/routers/coupons.py": (
        "import os\nfrom fastapi import APIRouter\n\nrouter = APIRouter(\n    prefix='/coupons',\n    tags=['c'],\n)\n\n\n"
        "@router.get('')\ndef list_coupons():\n    return []\n\n\n"
        "@router.post('/{code}/redeem')\nasync def redeem(code: str):\n"
        "    key = os.getenv('COUPON_SECRET')\n    return {'ok': bool(key)}\n"
    ),
    "app/jira.py": "async def search(client):\n    return await client.get('/rest/api/3/search')\n",
    "app/docs_example.py": '"""Register with:\n\n    @router.get("/example")\n"""\nX = 1\n',
    "tools/build_fixture.py": (
        'URLS = """\nurlpatterns = [\n    path("orders/", views.orders),\n]\n"""\n'
        "LINES = [f\"    path('mod{i}/x/', v),\" for i in range(3)]\n"
    ),
    "tests/test_coupons.py": (
        "def test_list(client):\n    assert client.get('/coupons').status_code == 200\n\n\n"
        "def test_health(client):\n    assert client.get('/health').status_code == 200\n"
    ),
}


def test_routes_are_registrations_with_their_router_prefix():
    inv = build_inventory(_snap(FASTAPI_APP))
    routes = {(i["detail"]["method"], i["name"]): i for i in _items(inv, "route")}
    assert set(routes) == {("get", "/health"), ("get", "/coupons"), ("post", "/coupons/{code}/redeem")}
    # an HTTP client call and a docstring example are not routes the application serves
    assert all(not i["file"].endswith(("jira.py", "docs_example.py", "build_fixture.py"))
               for i in _items(inv, "route"))
    assert routes[("post", "/coupons/{code}/redeem")]["line"] == 15
    assert all(i["detail"]["path_certain"] for i in routes.values())


def test_route_evidence_levels_need_the_matching_request():
    inv = build_inventory(_snap(FASTAPI_APP))
    level = {i["name"]: i["evidence"]["level"] for i in _items(inv, "route")}
    assert level == {"/health": "test", "/coupons": "test", "/coupons/{code}/redeem": "none"}
    assert any("/coupons/{code}/redeem" in g for g in inv["gaps"]["routes_without_tests"])


def test_a_prefix_route_is_not_satisfied_by_a_test_of_a_longer_path():
    files = dict(FASTAPI_APP)
    files["tests/test_coupons.py"] = "def test_redeem(client):\n    client.post('/coupons/X/redeem')\n"
    inv = build_inventory(_snap(files))
    level = {(i["detail"]["method"], i["name"]): i["evidence"]["level"] for i in _items(inv, "route")}
    assert level[("post", "/coupons/{code}/redeem")] == "test"
    assert level[("get", "/coupons")] == "none"


def test_executed_and_runtime_evidence_only_when_supplied_and_admissible():
    runs = [Run("test_list", "tests/test_coupons.py", "passed"),
            Run("test_health", "tests/test_coupons.py", "failed")]
    runtime = [RuntimeObservation(None, "pass", "http_probe", target="https://staging.example.test/coupons/A/redeem",
                                  authorized=True, artifact="sha256:" + "b" * 64),
               RuntimeObservation(None, "pass", "http_probe", target="https://staging.example.test/health",
                                  authorized=False, artifact="sha256:" + "c" * 64),
               RuntimeObservation(None, "pass", "http_probe", target="https://staging.example.test/health",
                                  authorized=True, artifact=None)]
    inv = build_inventory(_snap(FASTAPI_APP), test_runs=runs, runtime=runtime)
    ev = {i["name"]: i["evidence"] for i in _items(inv, "route")}
    assert ev["/coupons"]["level"] == "executed_test" and not ev["/coupons"]["failing"]
    assert ev["/health"]["level"] == "executed_test" and ev["/health"]["failing"]   # unauthorized/unattested ignored
    assert ev["/coupons/{code}/redeem"]["level"] == "runtime"
    assert any("/health" in g for g in inv["gaps"]["failing"])


def test_a_run_of_a_same_named_test_in_another_file_is_not_evidence():
    runs = [Run("test_list", "tests/other/test_unrelated.py", "passed")]
    inv = build_inventory(_snap(FASTAPI_APP), test_runs=runs)
    ev = {i["name"]: i["evidence"] for i in _items(inv, "route")}
    assert ev["/coupons"]["level"] == "test"


def test_pages_for_next_nuxt_and_sveltekit():
    files = {
        "web/src/app/page.tsx": "export default function P() { return null }\n",
        "web/src/app/(marketing)/pricing/page.tsx": "export default function P() { return null }\n",
        "web/src/app/docs/[slug]/page.tsx": "export default function P() { return null }\n",
        "web/src/app/@modal/login/page.tsx": "export default function P() { return null }\n",
        "site/pages/index.tsx": "export default function P() { return null }\n",
        "site/pages/_app.tsx": "export default function A() { return null }\n",
        "site/pages/api/hello.ts": "export default function h() {}\n",
        "nuxt/pages/about.vue": "<template><div/></template>\n",
        "kit/src/routes/blog/+page.svelte": "<h1>x</h1>\n",
        "web/e2e/home.spec.ts": "test('home', async ({ page }) => {\n  await page.goto('/pricing')\n})\n",
    }
    inv = build_inventory(_snap(files))
    pages = {(i["name"], i["framework"]) for i in _items(inv, "page")}
    assert pages == {("/", "nextjs"), ("/pricing", "nextjs"), ("/docs/[slug]", "nextjs"), ("/login", "nextjs"),
                     ("/about", "nuxt"), ("/blog", "sveltekit")}
    level = {i["name"]: i["evidence"]["level"] for i in _items(inv, "page")}
    assert level["/pricing"] == "test" and level["/about"] == "none"


def test_jobs_across_frameworks_name_the_function_not_its_wrapper():
    files = {
        "app/worker.py": (
            "from arq import cron, func\nfrom typing import Any, cast\n\n"
            "class WorkerSettings:\n    functions = [\n        wrap('x')(ingest.ingest_push),\n"
            "        func(run_job, max_tries=1),\n    ]\n"
            "    cron_jobs = [cron(cast(Any, wrap('s')(sweep_outbox)), second=0)]\n"
        ),
        "app/tasks.py": "from celery import shared_task\n\n\n@shared_task\ndef send_digest():\n    pass\n",
        "src/jobs/Report.java": (
            "class Report {\n  @Scheduled(cron = \"0 0 * * *\")\n  public void nightly() {}\n}\n"
        ),
        "app/Jobs/SendMail.php": "<?php\nclass SendMail implements ShouldQueue\n{\n}\n",
        "app/jobs/cleanup_job.rb": "class CleanupJob < ApplicationJob\n  def perform; end\nend\n",
        "src/queue.ts": "const w = new Worker('emails', async job => {})\ncron.schedule('* * * * *', tick)\n",
    }
    inv = build_inventory(_snap(files))
    assert _names(inv, "job") >= {"ingest_push", "run_job", "sweep_outbox", "send_digest", "nightly", "SendMail",
                                  "CleanupJob", "emails", "* * * * *"}
    assert not _names(inv, "job") & {"cast", "max_tries", "wrap", "func", "Any"}


def test_models_and_migrations():
    files = {
        "app/models.py": (
            "class Base(DeclarativeBase):\n    pass\n\n\nclass User(Base):\n    __tablename__ = 'users'\n\n\n"
            "class Helper:\n    pass\n"
        ),
        "shop/models.py": "from django.db import models\n\n\nclass Order(models.Model):\n    pass\n",
        "src/entity/Invoice.ts": "@Entity()\nexport class Invoice {\n}\n",
        "app/models/post.rb": "class Post < ApplicationRecord\nend\n",
    }
    extra = ["alembic/versions/0001_init.py", "shop/migrations/0002_order.py", "db/migrate/20240101_create_posts.rb",
             "prisma/migrations/20240101_init/migration.sql", "prisma/schema.prisma"]
    inv = build_inventory(_snap(files, extra_paths=extra))
    assert _names(inv, "model") == {"User", "Order", "Invoice", "Post"}
    assert {(i["framework"], i["name"]) for i in _items(inv, "migration")} == {
        ("alembic", "0001_init.py"), ("django", "0002_order.py"), ("rails", "20240101_create_posts.rb"),
        ("prisma", "20240101_init")}


def test_env_vars_read_but_declared_nowhere_are_gaps():
    files = {
        "app/config.py": "import os\nA = os.getenv('DATABASE_URL')\nB = os.environ['SECRET_KEY']\n",
        "web/src/lib/api.ts": "const u = process.env.NEXT_PUBLIC_API_URL\nconst v = import.meta.env.VITE_MODE\n",
        "app/settings.py": (
            "from pydantic_settings import BaseSettings\n\n\nclass S(BaseSettings):\n"
            "    token: str = Field('', alias='GITHUB_TOKEN')\n"
        ),
        ".env.example": "DATABASE_URL=postgres://\n",
        ".env.production.example": "NEXT_PUBLIC_API_URL=\n",
        "docker-compose.yml": "services:\n  api:\n    environment:\n      - SECRET_KEY=${SECRET_KEY}\n",
    }
    inv = build_inventory(_snap(files))
    assert _names(inv, "env_var") == {"DATABASE_URL", "SECRET_KEY", "NEXT_PUBLIC_API_URL", "VITE_MODE", "GITHUB_TOKEN"}
    assert sorted(inv["gaps"]["env_vars_not_declared"]) == ["GITHUB_TOKEN", "VITE_MODE"]


def test_integrations_come_from_manifests_with_the_files_that_import_them():
    files = {
        "api/pyproject.toml": "[project]\ndependencies = [\n  \"stripe>=9\",\n  \"boto3\",\n  \"fastapi\",\n]\n",
        "web/package.json": json.dumps({"dependencies": {"@sentry/nextjs": "^8", "react": "^18"}}, indent=1),
        "api/app/billing.py": "import stripe\n\nstripe.api_key = ''\n",
        "web/src/sentry.ts": "import * as Sentry from '@sentry/nextjs'\n",
        "api/app/notes.py": "# stripe is mentioned in a comment only\nX = 'stripe'\n",
    }
    inv = build_inventory(_snap(files))
    found = {i["name"]: i for i in _items(inv, "integration")}
    assert set(found) == {"Stripe", "AWS", "Sentry"}
    assert found["Stripe"]["detail"]["used_in"] == ["api/app/billing.py:1"]
    assert found["Sentry"]["detail"]["used_in"] == ["web/src/sentry.ts:1"]
    assert found["AWS"]["detail"]["used_in"] == []
    assert sorted(inv["gaps"]["integrations_not_imported"]) == ["AWS"]


def test_an_sdk_imported_under_another_name_is_found():
    files = {"requirements.txt": "PyGithub>=2\nsentry-sdk[fastapi]>=3\n",
             "app/gh.py": "from github import Github\n", "app/obs.py": "import sentry_sdk\n"}
    inv = build_inventory(_snap(files))
    used = {i["name"]: i["detail"]["used_in"] for i in _items(inv, "integration")}
    assert used == {"GitHub": ["app/gh.py:1"], "Sentry": ["app/obs.py:1"]}


def test_tests_and_ci_and_the_no_ci_gap():
    files = dict(FASTAPI_APP)
    inv = build_inventory(_snap(files))
    assert inv["gaps"]["no_ci_configuration"] is True
    assert {i["name"]: i["detail"]["cases"] for i in _items(inv, "test_file")} == {"tests/test_coupons.py": 2}
    inv2 = build_inventory(_snap(files, extra_paths=[".github/workflows/ci.yml", ".gitlab-ci.yml"]))
    assert _names(inv2, "ci") == {".github/workflows/ci.yml", ".gitlab-ci.yml"}
    assert inv2["gaps"]["no_ci_configuration"] is False


def test_partial_snapshot_says_counts_are_lower_bounds_and_names_unread_schema_files():
    m = SnapshotManifest(revision="a" * 40)
    for p, t in FASTAPI_APP.items():
        m.record(p, "included", content=t.encode())
    m.record("app/routers/big.py", "not_fetched", size=10)
    m.record("prisma/schema.prisma", "unsupported_language", size=10)
    snap = RepoSnapshot(files=dict(FASTAPI_APP), complete=False, all_paths=sorted([*FASTAPI_APP, "prisma/schema.prisma",
                                                                                     "app/routers/big.py"]),
                        revision="a" * 40, manifest=m)
    inv = build_inventory(snap)
    text = " ".join(inv["limitations"])
    assert inv["complete"] is False
    assert "lower bound" in text and "app/routers/big.py" in text and "schema file" in text
    assert inv["snapshot"]["digest"] == m.digest()


def test_router_mounted_under_a_further_prefix_is_not_claimed_exact():
    files = dict(FASTAPI_APP)
    files["app/main.py"] = files["app/main.py"].replace("app.include_router(coupons.router)",
                                                        "app.include_router(coupons.router, prefix='/v1')")
    files["tests/test_coupons.py"] = "def test_list(client):\n    client.get('/v1/coupons')\n"
    inv = build_inventory(_snap(files))
    coupons = next(i for i in _items(inv, "route") if i["name"] == "/coupons")
    assert coupons["detail"]["path_certain"] is False
    assert coupons["evidence"]["level"] == "test"            # suffix match, and the evidence says so
    assert coupons["evidence"]["path_match"].startswith("suffix")


def test_express_app_routes_and_client_calls():
    files = {
        "server/index.js": (
            "const express = require('express')\nconst app = express()\n"
            "app.get('/api/items', list)\napp.post('/api/items/:id', save)\n"
            "const r = await axios.get('/api/remote')\nconst s = await apiClient.post('/api/other')\n"
        ),
        "server/items.test.js": "it('lists', async () => {\n  await request(app).get('/api/items')\n})\n",
    }
    inv = build_inventory(_snap(files))
    routes = {(i["detail"]["method"], i["name"]): i for i in _items(inv, "route")}
    assert set(routes) == {("get", "/api/items"), ("post", "/api/items/:id")}
    assert routes[("get", "/api/items")]["evidence"]["level"] == "test"
    assert routes[("post", "/api/items/:id")]["evidence"]["level"] == "none"


def test_inventory_is_deterministic_and_serialisable():
    a = build_inventory(_snap(FASTAPI_APP))
    b = build_inventory(_snap(dict(reversed(list(FASTAPI_APP.items())))))
    key = lambda inv: sorted(json.dumps(i, sort_keys=True) for i in inv["items"])
    assert key(a) == key(b)
    json.dumps(a)


def test_feature_flags_with_their_production_state_from_the_engine_resolver():
    files = {
        "app/checkout.py": (
            "from app.config import settings\n\n\ndef pay():\n    if settings.enable_wallet:\n        return 1\n"
            "    if settings.beta_coupons:\n        return 2\n    if settings.stripe_api_key:\n        return 3\n"
        ),
        "app/config.py": "class Settings:\n    enable_wallet: bool = False\n",
        "config/production.yml": "beta_coupons: true\n",
        "app/routers/changelog.py": (
            "@router.get('', dependencies=[Depends(require_feature_flag('visual_changelog'))])\ndef get():\n    pass\n"
        ),
        "app/flags_admin.py": "def create_feature_flag(db, key: str):\n    pass\n",
        "tools/corpus.py": 'SRC = """\nif settings.enable_fixture:\n    pass\n"""\n',
    }
    inv = build_inventory(_snap(files))
    flags = {i["name"]: i["detail"]["production_state"] for i in _items(inv, "feature_flag")}
    # an API key is not a feature flag; a flag inside a string literal is not one this application checks
    assert flags == {"enable_wallet": "disabled", "beta_coupons": "enabled", "visual_changelog": "unresolved"}
    assert inv["gaps"]["flags_not_resolved"] == ["visual_changelog"]
