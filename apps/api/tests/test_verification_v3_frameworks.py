"""Framework wiring (ADR-0008): Next.js, FastAPI, Flask and Express patterns, each in a live and a dead variant.

A dead variant reported as live is a false approval risk; a live variant reported dead would contradict correct
code. Both directions are asserted."""
from __future__ import annotations

import pytest

from app.verification.v3.changes import materialise, parse_diff
from app.verification.v3.pipeline import verify
from app.verification.v3.reachability import analyse_reachability
from app.verification.v3.symbols import build_index
from tests.test_verification_v3 import bundle


def _state(files: dict[str, str], changed: dict[str, str], name: str, path: str) -> str:
    base = {k: v for k, v in files.items() if k not in changed}
    b = bundle(base, changed, ["x"])
    ws = materialise(parse_diff(b.diff_text), b.snapshot)
    idx = build_index(ws)
    target = next(s for s in idx.all_symbols() if s.name == name and s.path == path)
    return analyse_reachability(ws, idx, [target]).by_symbol[target.key].state


CASES = []
PKG = {"package.json": '{"dependencies":{"next":"15.0.0","react":"19.0.0"}}'}
CASES = []

# --- Next.js -------------------------------------------------------------------------
action = "'use server'\n\nexport async function deleteProject(formData: FormData) {\n  await db.project.delete({ where: { id: String(formData.get('id')) } })\n}\n"
page_wired = "import { deleteProject } from './actions'\n\nexport default function Page() {\n  return <form action={deleteProject}><button>Delete</button></form>\n}\n"
page_dead = "export default function Page() {\n  return <form><button>Delete</button></form>\n}\n"
CASES.append(("next server action", {**PKG, "app/projects/page.tsx": page_wired}, {"app/projects/actions.ts": action}, "deleteProject", "app/projects/actions.ts", True))
CASES.append(("next server action", {**PKG, "app/projects/page.tsx": page_dead}, {"app/projects/actions.ts": action}, "deleteProject", "app/projects/actions.ts", False))
handler = "export async function POST(req: Request) {\n  const body = await req.json()\n  return Response.json(await createInvoice(body))\n}\n"
CASES.append(("next route handler", PKG, {"app/api/invoices/route.ts": handler}, "POST", "app/api/invoices/route.ts", True))
CASES.append(("next route handler", PKG, {"app/api/invoices/handler.ts": handler}, "POST", "app/api/invoices/handler.ts", False))
CASES.append(("next private folder", PKG, {"app/_lib/route.ts": handler}, "POST", "app/_lib/route.ts", False))
CASES.append(("next route group page", PKG, {"app/(marketing)/pricing/page.tsx": "export default function Pricing() {\n  return <h1>Pricing</h1>\n}\n"}, "Pricing", "app/(marketing)/pricing/page.tsx", True))
comp = "export function DiscountBanner() {\n  return <div>10% off</div>\n}\n"
CASES.append(("next component rendered", {**PKG, "app/page.tsx": "import { DiscountBanner } from '@/components/DiscountBanner'\n\nexport default function Home() {\n  return <DiscountBanner />\n}\n"}, {"components/DiscountBanner.tsx": comp}, "DiscountBanner", "components/DiscountBanner.tsx", True))
CASES.append(("next component unrendered", {**PKG, "app/page.tsx": "export default function Home() {\n  return <main />\n}\n"}, {"components/DiscountBanner.tsx": comp}, "DiscountBanner", "components/DiscountBanner.tsx", False))
mw = "import { NextResponse } from 'next/server'\n\nexport function middleware(req) {\n  if (!req.cookies.get('session')) return NextResponse.redirect(new URL('/login', req.url))\n}\n\nexport const config = { matcher: ['/dashboard/:path*'] }\n"
CASES.append(("next middleware", PKG, {"middleware.ts": mw}, "middleware", "middleware.ts", True))
CASES.append(("next middleware misplaced", PKG, {"lib/middleware-auth.ts": mw}, "middleware", "lib/middleware-auth.ts", False))
CASES.append(("pages api route", PKG, {"pages/api/export.ts": "export default function handler(req, res) {\n  res.json({ ok: true })\n}\n"}, "handler", "pages/api/export.ts", True))

# --- FastAPI ------------------------------------------------------------------------
REQ = {"requirements.txt": "fastapi==0.115\n"}
items = "from fastapi import APIRouter\n\nrouter = APIRouter()\n\n\n@router.post('/items')\ndef create_item(item: dict):\n    return save_item(item)\n"
main_wired = "from fastapi import FastAPI\n\nfrom app.routers import items\n\napp = FastAPI()\napp.include_router(items.router)\n"
main_dead = "from fastapi import FastAPI\n\napp = FastAPI()\n"
CASES.append(("fastapi router included", {**REQ, "app/__init__.py": "", "app/routers/__init__.py": "", "app/main.py": main_wired}, {"app/routers/items.py": items}, "create_item", "app/routers/items.py", True))
CASES.append(("fastapi router not included", {**REQ, "app/__init__.py": "", "app/routers/__init__.py": "", "app/main.py": main_dead}, {"app/routers/items.py": items}, "create_item", "app/routers/items.py", False))
dep = "from fastapi import Depends, HTTPException\n\n\ndef require_admin(user=Depends(current_user)):\n    if user.role != 'admin':\n        raise HTTPException(status_code=403)\n    return user\n"
ep_uses = "from fastapi import FastAPI, Depends\n\nfrom app.auth import require_admin\n\napp = FastAPI()\n\n\n@app.delete('/customers/{cid}')\ndef delete_customer(cid: int, admin=Depends(require_admin)):\n    return remove(cid)\n"
ep_not = "from fastapi import FastAPI\n\napp = FastAPI()\n\n\n@app.delete('/customers/{cid}')\ndef delete_customer(cid: int):\n    return remove(cid)\n"
CASES.append(("fastapi dependency used", {**REQ, "app/__init__.py": "", "app/main.py": ep_uses}, {"app/auth.py": dep}, "require_admin", "app/auth.py", True))
CASES.append(("fastapi dependency unused", {**REQ, "app/__init__.py": "", "app/main.py": ep_not}, {"app/auth.py": dep}, "require_admin", "app/auth.py", False))

# --- Express -------------------------------------------------------------------------
EPKG = {"package.json": '{"dependencies":{"express":"4.19.0"}}'}
orders = "const express = require('express')\nconst router = express.Router()\n\nrouter.post('/orders', function createOrder(req, res) {\n  res.json(save(req.body))\n})\n\nfunction createOrderHandler(req, res) {\n  res.json(save(req.body))\n}\nrouter.put('/orders/:id', createOrderHandler)\n\nmodule.exports = router\n"
app_wired = "const express = require('express')\nconst orders = require('./routes/orders')\n\nconst app = express()\napp.use('/api', orders)\napp.listen(3000)\n"
app_dead = "const express = require('express')\n\nconst app = express()\napp.listen(3000)\n"
CASES.append(("express router mounted", {**EPKG, "src/app.js": app_wired}, {"src/routes/orders.js": orders}, "createOrderHandler", "src/routes/orders.js", True))
CASES.append(("express router not mounted", {**EPKG, "src/app.js": app_dead}, {"src/routes/orders.js": orders}, "createOrderHandler", "src/routes/orders.js", False))
mwx = "function requireAdmin(req, res, next) {\n  if (req.user?.role !== 'admin') return res.status(403).end()\n  next()\n}\nmodule.exports = { requireAdmin }\n"
app_mw = "const express = require('express')\nconst { requireAdmin } = require('./middleware/admin')\n\nconst app = express()\napp.delete('/customers/:id', requireAdmin, (req, res) => res.end())\napp.listen(3000)\n"
app_nomw = "const express = require('express')\n\nconst app = express()\napp.delete('/customers/:id', (req, res) => res.end())\napp.listen(3000)\n"
CASES.append(("express middleware applied", {**EPKG, "src/app.js": app_mw}, {"src/middleware/admin.js": mwx}, "requireAdmin", "src/middleware/admin.js", True))
CASES.append(("express middleware not applied", {**EPKG, "src/app.js": app_nomw}, {"src/middleware/admin.js": mwx}, "requireAdmin", "src/middleware/admin.js", False))



MORE = []
B = {**REQ, "app/__init__.py": "", "app/routers/__init__.py": ""}
MORE.append(("fastapi aliased router import", {**B, "app/main.py": "from fastapi import FastAPI\n\nfrom app.routers.items import router as items_router\n\napp = FastAPI()\napp.include_router(items_router, prefix='/v1')\n"}, {"app/routers/items.py": items}, "create_item", "app/routers/items.py", True))
MORE.append(("fastapi imported not mounted", {**B, "app/main.py": "from fastapi import FastAPI\n\nfrom app.routers import items  # noqa: F401\n\napp = FastAPI()\n"}, {"app/routers/items.py": items}, "create_item", "app/routers/items.py", False))
MORE.append(("fastapi nested router", {**B, "app/routers/api.py": "from fastapi import APIRouter\n\nfrom app.routers import items\n\napi = APIRouter()\napi.include_router(items.router)\n", "app/main.py": "from fastapi import FastAPI\n\nfrom app.routers.api import api\n\napp = FastAPI()\napp.include_router(api)\n"}, {"app/routers/items.py": items}, "create_item", "app/routers/items.py", True))
MORE.append(("fastapi nested router unmounted", {**B, "app/routers/api.py": "from fastapi import APIRouter\n\nfrom app.routers import items\n\napi = APIRouter()\napi.include_router(items.router)\n", "app/main.py": "from fastapi import FastAPI\n\napp = FastAPI()\n"}, {"app/routers/items.py": items}, "create_item", "app/routers/items.py", False))
bp = "from flask import Blueprint\n\nbp = Blueprint('items', __name__)\n\n\n@bp.route('/items', methods=['POST'])\ndef create_item():\n    return save()\n"
MORE.append(("flask blueprint registered", {"requirements.txt": "flask\n", "app/__init__.py": "from flask import Flask\n\nfrom app.items import bp\n\napp = Flask(__name__)\napp.register_blueprint(bp)\n"}, {"app/items.py": bp}, "create_item", "app/items.py", True))
MORE.append(("flask blueprint unregistered", {"requirements.txt": "flask\n", "app/__init__.py": "from flask import Flask\n\napp = Flask(__name__)\n"}, {"app/items.py": bp}, "create_item", "app/items.py", False))
MORE.append(("express inline require mount", {**EPKG, "src/app.js": "const express = require('express')\n\nconst app = express()\napp.use('/api', require('./routes/orders'))\napp.listen(3000)\n"}, {"src/routes/orders.js": orders}, "createOrderHandler", "src/routes/orders.js", True))
MORE.append(("express esm router mounted", {**EPKG, "src/app.ts": "import express from 'express'\nimport orders from './routes/orders'\n\nconst app = express()\napp.use('/api', orders)\napp.listen(3000)\n"}, {"src/routes/orders.ts": orders.replace("const express = require('express')\n", "import express from 'express'\n").replace("module.exports = router", "export default router")}, "createOrderHandler", "src/routes/orders.ts", True))
MORE.append(("next monorepo app router", {"apps/web/package.json": '{"dependencies":{"next":"15"}}', "packages/ui/package.json": '{"name":"ui"}'}, {"apps/web/src/app/billing/page.tsx": "export default function Billing() {\n  return <h1/>\n}\n"}, "Billing", "apps/web/src/app/billing/page.tsx", True))
MORE.append(("next-like path outside next app", {"apps/web/package.json": '{"dependencies":{"next":"15"}}', "packages/ui/package.json": '{"name":"ui"}'}, {"packages/ui/app/page.tsx": "export default function NotARoute() {\n  return <h1/>\n}\n"}, "NotARoute", "packages/ui/app/page.tsx", False))


@pytest.mark.parametrize("label,base,changed,name,path,live", CASES + MORE,
                         ids=[f"{c[0]}-{'live' if c[5] else 'dead'}" for c in CASES + MORE])
def test_framework_wiring(label, base, changed, name, path, live):
    state = _state({**base, **changed}, changed, name, path)
    assert (state in ("reachable", "entrypoint")) == live, state


# --- frontend -> backend: client calls to routes that do not exist ---------------------------------------------
_NEXT = {"package.json": '{"dependencies":{"next":"15.0.0","react":"19.0.0"}}',
         "app/page.tsx": ("import { ApplyDiscount } from '@/components/ApplyDiscount'\n\n"
                          "export default function Home() {\n  return <ApplyDiscount />\n}\n")}
_BUTTON = ("'use client'\n\nexport function ApplyDiscount() {\n  async function apply(code: string) {\n"
           "    const res = await fetch('/api/discounts', { method: 'POST', body: JSON.stringify({ code }) })\n"
           "    return res.json()\n  }\n  return <button onClick={() => apply('SAVE10')}>Apply SAVE10</button>\n}\n")
_ROUTE = "export async function POST(req: Request) {\n  return Response.json({ rate: 0.1 })\n}\n"
_CRIT = ["Clicking Apply sends the SAVE10 discount code to the discounts API"]


def _dangling(files: dict[str, str], *, base: dict[str, str] = _NEXT, complete: bool = True):
    v = verify(bundle(base, files, _CRIT, complete=complete))
    return v, [f for f in v.findings if f.kind == "dangling_api_call"]


def test_a_button_calling_a_route_that_exists_is_not_flagged():
    _, found = _dangling({"components/ApplyDiscount.tsx": _BUTTON, "app/api/discounts/route.ts": _ROUTE})
    assert not found
    _, found = _dangling({"components/ApplyDiscount.tsx": _BUTTON.replace("/api/discounts", "/api/discounts/${code}"),
                          "app/api/discounts/[code]/route.ts": _ROUTE})
    assert not found                                         # dynamic segments match


@pytest.mark.parametrize("routes", [{}, {"app/api/coupons/route.ts": _ROUTE},
                                    {"app/api/discounts/route.ts": _ROUTE.replace("POST", "GET")},
                                    {"app/api/_private/discounts/route.ts": _ROUTE}],
                         ids=["no-api", "other-path", "wrong-method", "private-folder"])
def test_a_button_calling_a_route_nothing_serves_contradicts(routes):
    v, found = _dangling({"components/ApplyDiscount.tsx": _BUTTON, **routes})
    assert len(found) == 1 and "/api/discounts" in found[0].detail
    assert v.status != "verified"


def test_dangling_calls_are_not_claimed_without_the_whole_picture():
    v, found = _dangling({"components/ApplyDiscount.tsx": _BUTTON}, complete=False)
    assert not found and any("snapshot is partial" in x for x in v.limitations)
    proxied = {**_NEXT, "next.config.js": "module.exports = { async rewrites() { return [{ source: '/api/:p*', "
                                          "destination: 'https://api.example.com/:p*' }] } }\n"}
    v, found = _dangling({"components/ApplyDiscount.tsx": _BUTTON}, base=proxied)
    assert not found and any("proxies" in x for x in v.limitations)
    spa = {"package.json": '{"dependencies":{"react":"19.0.0","vite":"5"}}',
           "src/main.tsx": "import { ApplyDiscount } from './ApplyDiscount'\nexport default ApplyDiscount\n"}
    v, found = _dangling({"src/ApplyDiscount.tsx": _BUTTON}, base=spa)
    assert not found                     # a SPA's API is another service: an empty route table proves nothing


def test_express_routes_under_a_mount_prefix_serve_client_calls():
    server = {"package.json": '{"dependencies":{"next":"15.0.0","express":"4"}}',
              "server/app.js": ("const express = require('express')\nconst app = express()\n"
                                "app.use('/api', require('./discounts'))\napp.listen(3000)\n"),
              "server/discounts.js": ("const router = require('express').Router()\n"
                                      "router.post('/discounts', (req, res) => res.json({}))\nmodule.exports = router\n"),
              "app/page.tsx": _NEXT["app/page.tsx"]}
    _, found = _dangling({"components/ApplyDiscount.tsx": _BUTTON}, base=server)
    assert not found


# --- method calls resolved by receiver type ---------------------------------------------------------------------
# Same-named methods on different classes: only the receiver's type says which one runs. A dead method reported
# live is a false-approval risk; "unknown" is acceptable for a dead one (never proof), never for a live one.
DJ = ('from django.urls import path\n\nfrom app.services import {imp}\n\n\n'
      'def view(request):\n{body}\n\n\nurlpatterns = [path("x/", view)]\n')
SVC_SAME_FILE = ("class ReportService:\n    def export(self):\n        return 'report'\n\n\n"
                 "class OrderService:\n    def export(self):\n        return 'orders'\n")
NEST_CTRL = ("import {{ Controller, Get }} from '@nestjs/common'\nimport {{ OrdersService }} from './orders.service'\n"
             "import {{ InvoicesService }} from './invoices.service'\n\n@Controller('orders')\nexport class OrdersController {{\n"
             "  constructor(private readonly orders: OrdersService, private readonly invoices: InvoicesService) {{}}\n\n"
             "  @Get('export')\n  exportOrders() {{\n    return this.{field}.export()\n  }}\n}}\n")
NEST = {"package.json": '{"dependencies":{"@nestjs/core":"10"}}',
        "src/main.ts": "import { NestFactory } from '@nestjs/core'\nimport { AppModule } from './app.module'\nNestFactory.create(AppModule)\n",
        "src/app.module.ts": "import { OrdersController } from './orders.controller'\nexport class AppModule { controllers = [OrdersController] }\n",
        "src/orders.service.ts": "export class OrdersService {\n  export() {\n    return 'orders'\n  }\n}\n",
        "src/invoices.service.ts": "export class InvoicesService {\n  export() {\n    return 'invoices'\n  }\n}\n"}
INH = ("class BaseRepo:\n    def save(self, x):\n        return x\n\n\nclass OrderRepo(BaseRepo):\n    pass\n\n\n"
       "class AuditRepo:\n    def save(self, x):\n        return None\n")
TYPED_CASES = [
 # (label, base, changed, name, path, expect)  expect: live | dead | not-live
 ("py same-file classes, typed live", {"app/__init__.py": "", "app/urls.py": DJ.format(imp="ReportService", body="    svc = ReportService()\n    return svc.export()")},
  {"app/services.py": SVC_SAME_FILE}, "export", "app/services.py:ReportService", "live"),
 ("py same-file classes, other dead", {"app/__init__.py": "", "app/urls.py": DJ.format(imp="ReportService", body="    svc = ReportService()\n    return svc.export()")},
  {"app/services.py": SVC_SAME_FILE}, "export", "app/services.py:OrderService", "not-live"),
 ("py annotated param (DI)", {"app/__init__.py": "", "app/urls.py": DJ.format(imp="OrderService", body="    return handle(request, OrderService())\n\n\ndef handle(request, svc: OrderService):\n    return svc.export()")},
  {"app/services.py": SVC_SAME_FILE}, "export", "app/services.py:OrderService", "live"),
 ("py annotated param, other dead", {"app/__init__.py": "", "app/urls.py": DJ.format(imp="OrderService", body="    return handle(request, OrderService())\n\n\ndef handle(request, svc: OrderService):\n    return svc.export()")},
  {"app/services.py": SVC_SAME_FILE}, "export", "app/services.py:ReportService", "not-live"),
 ("py inherited method live", {"app/__init__.py": "", "app/urls.py": DJ.format(imp="OrderRepo", body="    return OrderRepo().save(request)")},
  {"app/services.py": INH}, "save", "app/services.py:BaseRepo", "live"),
 ("py unrelated same-name dead", {"app/__init__.py": "", "app/urls.py": DJ.format(imp="OrderRepo", body="    return OrderRepo().save(request)")},
  {"app/services.py": INH}, "save", "app/services.py:AuditRepo", "not-live"),
 ("py self attr typed", {"app/__init__.py": "", "app/urls.py": DJ.format(imp="ReportService, OrderService", body="    return Facade().run()\n\n\nclass Facade:\n    def __init__(self):\n        self.reports = ReportService()\n\n    def run(self):\n        return self.reports.export()")},
  {"app/services.py": SVC_SAME_FILE}, "export", "app/services.py:OrderService", "not-live"),
 ("py untyped receiver stays by-name", {"app/__init__.py": "", "app/urls.py": DJ.format(imp="ReportService", body="    return run(ReportService())\n\n\ndef run(svc):\n    return svc.export()")},
  {"app/services.py": SVC_SAME_FILE}, "export", "app/services.py:ReportService", "live"),
 ("nest DI typed live", NEST, {"src/orders.controller.ts": NEST_CTRL.format(field="orders")}, "export", "src/orders.service.ts:OrdersService", "live"),
 ("nest DI other dead", NEST, {"src/orders.controller.ts": NEST_CTRL.format(field="orders")}, "export", "src/invoices.service.ts:InvoicesService", "not-live"),
 ("nest DI swapped live", NEST, {"src/orders.controller.ts": NEST_CTRL.format(field="invoices")}, "export", "src/invoices.service.ts:InvoicesService", "live"),
]


@pytest.mark.parametrize("label,base,changed,name,where,expect", TYPED_CASES, ids=[c[0] for c in TYPED_CASES])
def test_method_calls_resolve_by_receiver_type(label, base, changed, name, where, expect):
    path, cls = where.split(":")
    b = bundle({k: v for k, v in base.items() if k not in changed}, changed, ["x"])
    ws = materialise(parse_diff(b.diff_text), b.snapshot)
    idx = build_index(ws)
    target = next(s for s in idx.all_symbols() if s.name == name and s.path == path and s.parent == cls)
    state = analyse_reachability(ws, idx, [target]).by_symbol[target.key].state
    assert (state in ("reachable", "entrypoint")) == (expect == "live"), state


def test_an_injected_service_does_not_make_its_uncalled_methods_live():
    """Injection makes the class reachable; only the called method is proven live, the rest are `unknown`."""
    b = bundle({k: v for k, v in NEST.items()}, {"src/orders.controller.ts": NEST_CTRL.format(field="orders")}, ["x"])
    ws = materialise(parse_diff(b.diff_text), b.snapshot)
    idx = build_index(ws)
    target = next(s for s in idx.all_symbols() if s.name == "export" and s.parent == "InvoicesService")
    assert analyse_reachability(ws, idx, [target]).by_symbol[target.key].state == "unknown"


def test_receiver_types_are_inferred_from_constructors_annotations_and_injection():
    from app.verification.v3.symbols import FUNCTION_REF, UNTYPED
    py = ("from app import utils\n\n\nclass Facade:\n    def __init__(self, repo: 'OrderRepo'):\n"
          "        self.repo = repo\n        self.cache = Cache()\n\n    def run(self, x, svc: Optional[Svc] = None):\n"
          "        other = Svc()\n        utils.export(x)\n        x.save()\n        other.ping()\n"
          "        self.cache.get(x)\n        return self.repo.save(svc.go())\n")
    b = bundle({}, {"app/facade.py": py}, ["x"])
    idx = build_index(materialise(parse_diff(b.diff_text), b.snapshot))
    run = next(s for s in idx.all_symbols() if s.name == "run")
    rt = run.receiver_types
    assert rt["export"] == {FUNCTION_REF} and rt["ping"] == {"Svc"} and rt["go"] == {"Svc"}
    assert rt["get"] == {"Cache"} and rt["save"] == {UNTYPED, "OrderRepo"}    # x.save() is untyped: by name


# --- Django and Laravel: what the framework loads itself ------------------------------------------------------
DJANGO_BASE = {"manage.py": "import os\nimport sys\n\n\ndef main():\n    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'proj.settings')\n    from django.core.management import execute_from_command_line\n    execute_from_command_line(sys.argv)\n\n\nif __name__ == '__main__':\n    main()\n",
      "proj/__init__.py": "", "shop/__init__.py": "",
      "proj/settings.py": "ROOT_URLCONF = 'proj.urls'\nINSTALLED_APPS = ['shop.apps.ShopConfig']\nMIDDLEWARE = ['django.middleware.common.CommonMiddleware']\n",
      "proj/urls.py": "from django.urls import include, path\n\nurlpatterns = [path('shop/', include('shop.urls'))]\n",
      "shop/apps.py": "from django.apps import AppConfig\n\n\nclass ShopConfig(AppConfig):\n    name = 'shop'\n"}
VIEWS = "from django.http import JsonResponse\n\n\ndef checkout(request):\n    return JsonResponse({'ok': True})\n"
CBV = ("from django.http import JsonResponse\nfrom django.views import View\n\n\nclass CheckoutView(View):\n"
       "    def post(self, request):\n        return JsonResponse({'ok': True})\n")
VS = ("from rest_framework import viewsets\nfrom rest_framework.decorators import action\nfrom rest_framework.response import Response\n\n\n"
      "class OrderViewSet(viewsets.ViewSet):\n    @action(detail=True, methods=['post'])\n    def refund(self, request, pk=None):\n        return Response({'refunded': pk})\n")
SIG = ("from django.db.models.signals import post_save\nfrom django.dispatch import receiver\n\n\n"
       "@receiver(post_save, sender='shop.Order')\ndef notify_warehouse(sender, instance, **kwargs):\n    return instance\n")
CMD = ("from django.core.management.base import BaseCommand\n\n\nclass Command(BaseCommand):\n"
       "    def handle(self, *args, **options):\n        prune_carts()\n\n\ndef prune_carts():\n    return 0\n")
MW = ("class AuditMiddleware:\n    def __init__(self, get_response):\n        self.get_response = get_response\n\n"
      "    def __call__(self, request):\n        return audit_request(self.get_response(request))\n\n\ndef audit_request(resp):\n    return resp\n")
DJANGO_CASES = []
DJANGO_CASES += [("dj include live", {**DJANGO_BASE, "shop/urls.py": "from django.urls import path\n\nfrom shop import views\n\nurlpatterns = [path('checkout/', views.checkout)]\n"},
       {"shop/views.py": VIEWS}, "checkout", "shop/views.py", True)]
DJANGO_CASES += [("dj app urls not included", {**DJANGO_BASE, "proj/urls.py": "from django.urls import path\n\nurlpatterns = []\n",
        "shop/urls.py": "from django.urls import path\n\nfrom shop import views\n\nurlpatterns = [path('checkout/', views.checkout)]\n"},
       {"shop/views.py": VIEWS}, "checkout", "shop/views.py", False)]
DJANGO_CASES += [("dj CBV routed", {**DJANGO_BASE, "shop/urls.py": "from django.urls import path\n\nfrom shop.views import CheckoutView\n\nurlpatterns = [path('checkout/', CheckoutView.as_view())]\n"},
       {"shop/views.py": CBV}, "post", "shop/views.py", True)]
DJANGO_CASES += [("dj CBV not routed", {**DJANGO_BASE, "shop/urls.py": "from django.urls import path\n\nurlpatterns = []\n"},
       {"shop/views.py": CBV}, "post", "shop/views.py", False)]
DJANGO_CASES += [("dj DRF router registered", {**DJANGO_BASE, "shop/urls.py": "from rest_framework.routers import DefaultRouter\n\nfrom shop.views import OrderViewSet\n\nrouter = DefaultRouter()\nrouter.register('orders', OrderViewSet, basename='order')\nurlpatterns = router.urls\n"},
       {"shop/views.py": VS}, "refund", "shop/views.py", True)]
DJANGO_CASES += [("dj DRF viewset not registered", {**DJANGO_BASE, "shop/urls.py": "from rest_framework.routers import DefaultRouter\n\nrouter = DefaultRouter()\nurlpatterns = router.urls\n"},
       {"shop/views.py": VS}, "refund", "shop/views.py", False)]
DJANGO_CASES += [("dj signal imported in ready()", {**DJANGO_BASE, "shop/apps.py": "from django.apps import AppConfig\n\n\nclass ShopConfig(AppConfig):\n    name = 'shop'\n\n    def ready(self):\n        from shop import signals  # noqa: F401\n",
        "shop/urls.py": "urlpatterns = []\n"}, {"shop/signals.py": SIG}, "notify_warehouse", "shop/signals.py", True)]
DJANGO_CASES += [("dj signal module never imported", {**DJANGO_BASE, "shop/urls.py": "urlpatterns = []\n"}, {"shop/signals.py": SIG}, "notify_warehouse", "shop/signals.py", False)]
DJANGO_CASES += [("dj management command", {**DJANGO_BASE, "shop/urls.py": "urlpatterns = []\n", "shop/management/__init__.py": "", "shop/management/commands/__init__.py": ""},
       {"shop/management/commands/prune_carts.py": CMD}, "prune_carts", "shop/management/commands/prune_carts.py", True)]
DJANGO_CASES += [("dj command outside commands/", {**DJANGO_BASE, "shop/urls.py": "urlpatterns = []\n"}, {"shop/prune.py": CMD}, "prune_carts", "shop/prune.py", False)]
DJANGO_CASES += [("dj middleware in settings", {**DJANGO_BASE, "proj/settings.py": DJANGO_BASE["proj/settings.py"].replace("'django.middleware.common.CommonMiddleware'", "'django.middleware.common.CommonMiddleware', 'shop.middleware.AuditMiddleware'"),
        "shop/urls.py": "urlpatterns = []\n"}, {"shop/middleware.py": MW}, "audit_request", "shop/middleware.py", True)]
DJANGO_CASES += [("dj middleware not in settings", {**DJANGO_BASE, "shop/urls.py": "urlpatterns = []\n"}, {"shop/middleware.py": MW}, "audit_request", "shop/middleware.py", False)]

LV = {"composer.json": '{"require":{"laravel/framework":"^11.0"}}',
      "app/Http/Controllers/Controller.php": "<?php\n\nnamespace App\\Http\\Controllers;\n\nabstract class Controller\n{\n}\n",
      "bootstrap/app.php": "<?php\n\nreturn Application::configure(basePath: dirname(__DIR__))\n    ->withRouting(web: __DIR__.'/../routes/web.php')\n    ->create();\n"}
CTRL = ("<?php\n\nnamespace App\\Http\\Controllers;\n\nuse App\\Jobs\\ProcessOrder;\n\nclass CheckoutController extends Controller\n{\n"
        "    public function store()\n    {\n        ProcessOrder::dispatch(1);\n        return response()->json(['ok' => true]);\n    }\n\n"
        "    public function refund()\n    {\n        return response()->json(['refunded' => true]);\n    }\n}\n")
JOB = ("<?php\n\nnamespace App\\Jobs;\n\nclass ProcessOrder\n{\n    use Dispatchable;\n\n    public function __construct(public int $id)\n    {\n    }\n\n"
       "    public function handle()\n    {\n        return reserveStock($this->id);\n    }\n}\n\nfunction reserveStock($id)\n{\n    return $id;\n}\n")
LIS = ("<?php\n\nnamespace App\\Listeners;\n\nclass SendReceipt\n{\n    public function handle($event)\n    {\n        return emailReceipt($event);\n    }\n}\n\nfunction emailReceipt($e)\n{\n    return $e;\n}\n")
ROUTE = "<?php\n\nuse App\\Http\\Controllers\\CheckoutController;\nuse Illuminate\\Support\\Facades\\Route;\n\nRoute::post('/checkout', [CheckoutController::class, 'store']);\n"
LARAVEL_CASES = []
LARAVEL_CASES += [("lv routed action", {**LV, "routes/web.php": ROUTE}, {"app/Http/Controllers/CheckoutController.php": CTRL}, "store", "app/Http/Controllers/CheckoutController.php", True)]
LARAVEL_CASES += [("lv unrouted action", {**LV, "routes/web.php": ROUTE}, {"app/Http/Controllers/CheckoutController.php": CTRL}, "refund", "app/Http/Controllers/CheckoutController.php", False)]
LARAVEL_CASES += [("lv controller not routed at all", {**LV, "routes/web.php": "<?php\n\nuse Illuminate\\Support\\Facades\\Route;\n\nRoute::get('/', fn () => 'hi');\n"},
       {"app/Http/Controllers/CheckoutController.php": CTRL}, "store", "app/Http/Controllers/CheckoutController.php", False)]
LARAVEL_CASES += [("lv resource route", {**LV, "routes/web.php": "<?php\n\nuse App\\Http\\Controllers\\CheckoutController;\nuse Illuminate\\Support\\Facades\\Route;\n\nRoute::resource('checkout', CheckoutController::class);\n"},
       {"app/Http/Controllers/CheckoutController.php": CTRL}, "store", "app/Http/Controllers/CheckoutController.php", True)]
LARAVEL_CASES += [("lv resource: custom action dead", {**LV, "routes/web.php": "<?php\n\nuse App\\Http\\Controllers\\CheckoutController;\nuse Illuminate\\Support\\Facades\\Route;\n\nRoute::resource('checkout', CheckoutController::class);\n"},
       {"app/Http/Controllers/CheckoutController.php": CTRL}, "refund", "app/Http/Controllers/CheckoutController.php", False)]
LARAVEL_CASES += [("lv dispatched job", {**LV, "routes/web.php": ROUTE, "app/Http/Controllers/CheckoutController.php": CTRL}, {"app/Jobs/ProcessOrder.php": JOB}, "reserveStock", "app/Jobs/ProcessOrder.php", True)]
LARAVEL_CASES += [("lv job never dispatched", {**LV, "routes/web.php": ROUTE, "app/Http/Controllers/CheckoutController.php": CTRL.replace("        ProcessOrder::dispatch(1);\n", "")},
       {"app/Jobs/ProcessOrder.php": JOB}, "reserveStock", "app/Jobs/ProcessOrder.php", False)]
LARAVEL_CASES += [("lv listener registered", {**LV, "routes/web.php": ROUTE, "app/Providers/EventServiceProvider.php": "<?php\n\nnamespace App\\Providers;\n\nuse App\\Listeners\\SendReceipt;\n\nclass EventServiceProvider extends ServiceProvider\n{\n    protected $listen = [\n        OrderPlaced::class => [SendReceipt::class],\n    ];\n}\n"},
       {"app/Listeners/SendReceipt.php": LIS}, "emailReceipt", "app/Listeners/SendReceipt.php", True)]
LARAVEL_CASES += [("lv listener not registered", {**LV, "routes/web.php": ROUTE, "app/Providers/EventServiceProvider.php": "<?php\n\nnamespace App\\Providers;\n\nclass EventServiceProvider extends ServiceProvider\n{\n    protected $listen = [];\n}\n"},
       {"app/Listeners/SendReceipt.php": LIS}, "emailReceipt", "app/Listeners/SendReceipt.php", False)]



@pytest.mark.parametrize("label,base,changed,name,path,live", DJANGO_CASES + LARAVEL_CASES,
                         ids=[f"{c[0]}-{'live' if c[5] else 'dead'}" for c in DJANGO_CASES + LARAVEL_CASES])
def test_django_and_laravel_wiring(label, base, changed, name, path, live):
    state = _state({**base, **changed}, changed, name, path)
    assert (state in ("reachable", "entrypoint")) == live, state


def test_django_rules_need_the_whole_repository():
    """On a partial view an include() or import may be outside it: every urls.py and receiver stays live."""
    from tests.test_verification_v3 import bundle as _bundle
    base = {**DJANGO_BASE, "proj/urls.py": "from django.urls import path\n\nurlpatterns = []\n",
            "shop/urls.py": "from django.urls import path\n\nfrom shop import views\n\nurlpatterns = [path('c/', views.checkout)]\n"}
    b = _bundle(base, {"shop/views.py": VIEWS}, ["x"], complete=False)
    ws = materialise(parse_diff(b.diff_text), b.snapshot)
    idx = build_index(ws)
    target = next(s for s in idx.all_symbols() if s.name == "checkout")
    assert analyse_reachability(ws, idx, [target]).by_symbol[target.key].state in ("reachable", "entrypoint")


# --- P1 frameworks: NestJS modules, Spring component scan, Go net/http and gin, Nuxt file conventions -------------
P1_CASES = []
# ---------------- NestJS ----------------
NEST_BASE = {"package.json": '{"dependencies":{"@nestjs/core":"10","@nestjs/common":"10"}}',
        "src/main.ts": "import { NestFactory } from '@nestjs/core'\nimport { AppModule } from './app.module'\n\nasync function bootstrap() {\n  const app = await NestFactory.create(AppModule)\n  await app.listen(3000)\n}\nbootstrap()\n"}
NEST_MOD = ("import {{ Module }} from '@nestjs/common'\nimport {{ OrdersController }} from './orders.controller'\nimport {{ OrdersService }} from './orders.service'\n\n"
       "@Module({{\n  controllers: [{ctrls}],\n  providers: [OrdersService],\n}})\nexport class AppModule {{}}\n")
NEST_MODULE_CTRL = ("import { Controller, Post, Param } from '@nestjs/common'\nimport { OrdersService } from './orders.service'\n\n@Controller('orders')\n"
        "export class OrdersController {\n  constructor(private readonly orders: OrdersService) {}\n\n  @Post(':id/refund')\n  refund(@Param('id') id: string) {\n    return this.orders.refund(id)\n  }\n}\n")
NEST_SVC = ("import { Injectable } from '@nestjs/common'\n\n@Injectable()\nexport class OrdersService {\n  refund(id: string) {\n    return issueRefund(id)\n  }\n\n  archive(id: string) {\n    return id\n  }\n}\n\n"
       "function issueRefund(id: string) {\n  return { id, refunded: true }\n}\n")
P1_CASES += [("nest controller in module", {**NEST_BASE, "src/app.module.ts": NEST_MOD.format(ctrls="OrdersController"), "src/orders.controller.ts": NEST_MODULE_CTRL}, {"src/orders.service.ts": NEST_SVC}, "issueRefund", "src/orders.service.ts", True)]
P1_CASES += [("nest controller not in module", {**NEST_BASE, "src/app.module.ts": NEST_MOD.format(ctrls=""), "src/orders.controller.ts": NEST_MODULE_CTRL}, {"src/orders.service.ts": NEST_SVC}, "issueRefund", "src/orders.service.ts", False)]
P1_CASES += [("nest uncalled service method", {**NEST_BASE, "src/app.module.ts": NEST_MOD.format(ctrls="OrdersController"), "src/orders.controller.ts": NEST_MODULE_CTRL}, {"src/orders.service.ts": NEST_SVC}, "archive", "src/orders.service.ts", False)]
# ---------------- Spring Boot ----------------
SPRING_APP_SRC = ("package com.shop;\n\nimport org.springframework.boot.SpringApplication;\nimport org.springframework.boot.autoconfigure.SpringBootApplication;\n\n"
       "@SpringBootApplication\npublic class ShopApplication {\n    public static void main(String[] args) {\n        SpringApplication.run(ShopApplication.class, args);\n    }\n}\n")
SPRING_CTRL = ("package com.shop.web;\n\nimport org.springframework.web.bind.annotation.*;\nimport com.shop.service.RefundService;\n\n@RestController\n@RequestMapping(\"/orders\")\n"
         "public class OrderController {\n    private final RefundService refunds;\n\n    public OrderController(RefundService refunds) {\n        this.refunds = refunds;\n    }\n\n"
         "    @PostMapping(\"/{id}/refund\")\n    public String refund(@PathVariable String id) {\n        return refunds.issue(id);\n    }\n}\n")
SPRING_SVC = ("package com.shop.service;\n\nimport org.springframework.stereotype.Service;\n\n@Service\npublic class RefundService {\n    public String issue(String id) {\n        return \"refunded \" + id;\n    }\n\n"
        "    public String audit(String id) {\n        return id;\n    }\n}\n")
SPRING_BASE = {"pom.xml": "<project><artifactId>shop</artifactId></project>", "src/main/java/com/shop/ShopApplication.java": SPRING_APP_SRC}
P1_CASES += [("spring controller -> service", {**SPRING_BASE, "src/main/java/com/shop/web/OrderController.java": SPRING_CTRL}, {"src/main/java/com/shop/service/RefundService.java": SPRING_SVC}, "issue", "src/main/java/com/shop/service/RefundService.java", True)]
P1_CASES += [("spring uncalled service method", {**SPRING_BASE, "src/main/java/com/shop/web/OrderController.java": SPRING_CTRL}, {"src/main/java/com/shop/service/RefundService.java": SPRING_SVC}, "audit", "src/main/java/com/shop/service/RefundService.java", False)]
P1_CASES += [("spring service nobody injects", SPRING_BASE, {"src/main/java/com/shop/service/RefundService.java": SPRING_SVC}, "issue", "src/main/java/com/shop/service/RefundService.java", False)]
P1_CASES += [("spring controller outside scan pkg", {**SPRING_BASE, "src/main/java/org/other/web/OrderController.java": SPRING_CTRL.replace("package com.shop.web;", "package org.other.web;")},
       {"src/main/java/com/shop/service/RefundService.java": SPRING_SVC}, "issue", "src/main/java/com/shop/service/RefundService.java", False)]
SPRING_SCHED = ("package com.shop.jobs;\n\nimport org.springframework.scheduling.annotation.Scheduled;\nimport org.springframework.stereotype.Component;\n\n@Component\npublic class Cleanup {\n"
         "    @Scheduled(cron = \"0 0 * * * *\")\n    public void purgeCarts() {\n        CartStore.purge();\n    }\n}\n")
P1_CASES += [("spring @Scheduled", SPRING_BASE, {"src/main/java/com/shop/jobs/Cleanup.java": SPRING_SCHED}, "purgeCarts", "src/main/java/com/shop/jobs/Cleanup.java", True)]
# ---------------- Go ----------------
GO_MAIN = ("package main\n\nimport (\n\t\"net/http\"\n\n\t\"example.com/shop/handlers\"\n)\n\nfunc main() {\n\tmux := http.NewServeMux()\n{reg}\thttp.ListenAndServe(\":8080\", mux)\n}\n")
GO_HANDLERS = ("package handlers\n\nimport \"net/http\"\n\nfunc Refund(w http.ResponseWriter, r *http.Request) {\n\tissueRefund(r.URL.Query().Get(\"id\"))\n\tw.WriteHeader(http.StatusOK)\n}\n\n"
       "func Archive(w http.ResponseWriter, r *http.Request) {\n\tw.WriteHeader(http.StatusOK)\n}\n\nfunc issueRefund(id string) string {\n\treturn id\n}\n")
GO_BASE = {"go.mod": "module example.com/shop\n\ngo 1.22\n"}
P1_CASES += [("go handler registered", {**GO_BASE, "cmd/shop/main.go": GO_MAIN.replace("{reg}", "\tmux.HandleFunc(\"POST /refund\", handlers.Refund)\n")}, {"handlers/orders.go": GO_HANDLERS}, "issueRefund", "handlers/orders.go", True)]
P1_CASES += [("go handler not registered", {**GO_BASE, "cmd/shop/main.go": GO_MAIN.replace("{reg}", "\tmux.HandleFunc(\"POST /refund\", handlers.Refund)\n")}, {"handlers/orders.go": GO_HANDLERS}, "Archive", "handlers/orders.go", False)]
GIN_MAIN = ("package main\n\nimport (\n\t\"github.com/gin-gonic/gin\"\n\n\t\"example.com/shop/handlers\"\n)\n\nfunc main() {\n\tr := gin.Default()\n{reg}\tr.Run()\n}\n")
GIN_HANDLERS = ("package handlers\n\nimport \"github.com/gin-gonic/gin\"\n\nfunc Refund(c *gin.Context) {\n\tc.JSON(200, issueRefund(c.Param(\"id\")))\n}\n\nfunc issueRefund(id string) string {\n\treturn id\n}\n")
P1_CASES += [("gin route registered", {**GO_BASE, "main.go": GIN_MAIN.replace("{reg}", "\tr.POST(\"/orders/:id/refund\", handlers.Refund)\n")}, {"handlers/orders.go": GIN_HANDLERS}, "issueRefund", "handlers/orders.go", True)]
P1_CASES += [("gin route missing", {**GO_BASE, "main.go": GIN_MAIN.replace("{reg}", "")}, {"handlers/orders.go": GIN_HANDLERS}, "issueRefund", "handlers/orders.go", False)]
# ---------------- Nuxt ----------------
NUXT_BASE = {"package.json": '{"dependencies":{"nuxt":"3.12.0","vue":"3"}}', "nuxt.config.ts": "export default defineNuxtConfig({})\n"}
NUXT_API = "export default defineEventHandler(async (event) => {\n  const body = await readBody(event)\n  return applyCoupon(body.code)\n})\n\nfunction applyCoupon(code: string) {\n  return { code, ok: true }\n}\n"
P1_CASES += [("nuxt server/api route", NUXT_BASE, {"server/api/coupons.post.ts": NUXT_API}, "applyCoupon", "server/api/coupons.post.ts", True)]
P1_CASES += [("nuxt file outside server/", NUXT_BASE, {"server/lib/coupons.ts": NUXT_API}, "applyCoupon", "server/lib/coupons.ts", False)]
NUXT_COMPOSABLE = "export function useCart() {\n  return { total: computeTotal() }\n}\n\nfunction computeTotal() {\n  return 0\n}\n"
NUXT_PAGE = "<script setup lang=\"ts\">\nconst cart = useCart()\n</script>\n\n<template>\n  <div>{{ cart.total }}</div>\n</template>\n"
P1_CASES += [("nuxt auto-imported composable used", {**NUXT_BASE, "pages/cart.vue": NUXT_PAGE}, {"composables/useCart.ts": NUXT_COMPOSABLE}, "computeTotal", "composables/useCart.ts", True)]
P1_CASES += [("nuxt composable unused", {**NUXT_BASE, "pages/cart.vue": NUXT_PAGE.replace("useCart()", "{ total: 0 }")}, {"composables/useCart.ts": NUXT_COMPOSABLE}, "computeTotal", "composables/useCart.ts", False)]



@pytest.mark.parametrize("label,base,changed,name,path,live", P1_CASES,
                         ids=[f"{c[0]}-{'live' if c[5] else 'dead'}" for c in P1_CASES])
def test_p1_framework_wiring(label, base, changed, name, path, live):
    state = _state({**base, **changed}, changed, name, path)
    assert (state in ("reachable", "entrypoint")) == live, state


def test_declaring_or_importing_is_not_using():
    """A class declaration line and an import line are not references to what they name."""
    idx_files = {"src/a.ts": "import { helper } from './b'\n\nexport class Widget {\n  run() {\n    return 1\n  }\n}\n",
                 "src/b.ts": "export function helper() {\n  return 2\n}\n"}
    from tests.test_verification_v3 import bundle as _bundle
    b = _bundle(idx_files, {}, ["x"])
    ws = materialise(parse_diff(b.diff_text), b.snapshot)
    refs = build_index(ws).files["src/a.ts"].module_refs
    assert "Widget" not in refs and "helper" not in refs
