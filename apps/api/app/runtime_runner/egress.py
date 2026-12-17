"""Default-deny egress allowlists (ADR-0009).

A job may reach only the package registries it names, from this fixed list,
plus the host of its confirmed test target. Users never supply hostnames.
The runner fleet enforces the list (host nftables + filtering DNS); the API
decides it.
"""
from __future__ import annotations

from urllib.parse import urlparse

REGISTRIES: dict[str, tuple[str, ...]] = {
    "pypi": ("pypi.org", "files.pythonhosted.org"),
    "npm": ("registry.npmjs.org",),
    "yarn": ("registry.yarnpkg.com",),
    "crates": ("crates.io", "static.crates.io", "index.crates.io"),
    "go": ("proxy.golang.org", "sum.golang.org"),
    "maven": ("repo.maven.apache.org", "repo1.maven.org"),
    "rubygems": ("rubygems.org", "index.rubygems.org"),
    "packagist": ("repo.packagist.org",),
    "nuget": ("api.nuget.org",),
}
# Playwright browsers ship inside the runner image, so no CDN is allowlisted.
# GitHub is reached only by the fleet control plane for the checkout, never by the guest.


class EgressError(ValueError):
    pass


def egress_allowlist(registries: list[str], target_url: str | None = None) -> list[str]:
    hosts: list[str] = []
    for name in registries:
        if name not in REGISTRIES:
            raise EgressError(f"Unknown package registry '{name}'. Allowed: {', '.join(sorted(REGISTRIES))}.")
        hosts.extend(REGISTRIES[name])
    if target_url:
        host = (urlparse(target_url).hostname or "").lower()
        if not host:
            raise EgressError("The test target has no hostname.")
        hosts.append(host)
    return sorted(set(hosts))
