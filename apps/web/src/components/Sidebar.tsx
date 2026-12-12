"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  Activity,
  BarChart3,
  CalendarCheck2,
  ChevronDown,
  CreditCard,
  FileCheck2,
  FileText,
  GitCommitVertical,
  GitFork,
  GitPullRequest,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  Settings,
  ShieldCheck,
  Target,
  Terminal,
  Timer,
  TrendingUp,
  Users,
  X,
  type LucideIcon,
 Rocket } from "lucide-react";
import { api, type CurrentUser } from "@/lib/api";
import { bootstrapSession, decodeAccessTokenClaims, getAccessToken, logout } from "@/lib/auth";
import { MARKETING_URL } from "@/lib/config";
import { isNavLinkVisible, useModuleFlags } from "@/lib/moduleFlags";
import { CookiePreferencesButton } from "./CookieConsent";

type NavLink = { href: string; label: string; icon: LucideIcon; roles?: string[] };
type NavGroup = { label: string; links: NavLink[] };

export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Assurance",
    links: [
      { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
      { href: "/onboarding", label: "Setup", icon: Rocket },
      { href: "/assurance", label: "Requirements & Audits", icon: FileCheck2 },
      { href: "/dev", label: "My Queue", icon: Terminal },
      { href: "/reports", label: "Assurance Reports", icon: FileText },
      { href: "/orphan-commits", label: "Orphan Work", icon: GitCommitVertical },
      { href: "/chat", label: "Ask Codebase", icon: MessageSquareText },
    ],
  },
  {
    label: "Verification & Flow",
    links: [
      { href: "/reviewers", label: "PR Assurance", icon: GitPullRequest },
      { href: "/sprints", label: "Delivery & Sprints", icon: Timer },
      { href: "/multi-repo", label: "Cross-Repo", icon: GitFork },
      { href: "/insights", label: "DORA & Flow", icon: Activity },
      { href: "/accuracy", label: "Calibration", icon: Target },
    ],
  },
  {
    label: "Governance",
    links: [
      { href: "/audit", label: "Audit Trail", icon: ShieldCheck, roles: ["owner", "workspace_admin", "manager"] },
      { href: "/billing", label: "Billing", icon: CreditCard, roles: ["owner", "workspace_admin"] },
      { href: "/settings", label: "Settings", icon: Settings, roles: ["owner", "workspace_admin"] },
    ],
  },
];

export const OPTIONAL_NAV_GROUP: NavGroup = {
  label: "Optional Modules",
  links: [
    { href: "/analytics", label: "Allocation & CapEx", icon: BarChart3 },
    { href: "/standup", label: "Standups", icon: CalendarCheck2 },
    { href: "/team", label: "Team & DevEx", icon: Users },
    { href: "/roi", label: "Time & ROI", icon: TrendingUp },
  ],
};

function Logo() {
  return (
    <Link href="/dashboard" className="flex shrink-0 items-center gap-2.5 text-lg font-bold tracking-tight text-[var(--foreground)]">
      <span className="flex h-8 w-8 items-center justify-center rounded-xl border border-[#cde0e4] bg-gradient-to-br from-white to-[#eef5f6] shadow-2xs">
        <Image src="/verisprint-color-logo.svg" alt="VeriSprint Logo" width={22} height={20} className="h-5 w-auto" />
      </span>
      <span>VeriSprint</span>
    </Link>
  );
}

function NavContent({
  visibleGroups,
  pathname,
  onNavigate,
}: {
  visibleGroups: NavGroup[];
  pathname: string | null;
  onNavigate?: () => void;
}) {
  const flags = useModuleFlags();
  const groups = visibleGroups
    .map((group) => ({ ...group, links: group.links.filter((link) => isNavLinkVisible(link.href, flags)) }))
    .filter((group) => group.links.length > 0);
  const optionalLinks = OPTIONAL_NAV_GROUP.links.filter((link) => isNavLinkVisible(link.href, flags));
  const isOptionalActive = optionalLinks.some(
    (link) => pathname === link.href || (pathname?.startsWith(link.href + "/") ?? false),
  );
  const [showOptional, setShowOptional] = useState(isOptionalActive);
  const optionalExpanded = showOptional || isOptionalActive;

  return (
    <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
      {groups.map((group) => (
        <div key={group.label}>
          <p className="px-3 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--text-dim)]">
            {group.label}
          </p>
          <div className="mt-1.5 space-y-0.5">
            {group.links.map((link) => {
              const active = pathname === link.href || (pathname?.startsWith(link.href + "/") ?? false);
              const Icon = link.icon;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  onClick={onNavigate}
                  className={`relative flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "text-white font-semibold"
                      : "text-[var(--text-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)]"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="sidebar-active-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 34 }}
                      className="absolute inset-0 rounded-xl bg-[#014251] shadow-xs"
                      aria-hidden
                    />
                  )}
                  <Icon
                    className={`relative z-10 h-4 w-4 shrink-0 ${
                      active ? "text-emerald-200" : "text-[var(--text-dim)]"
                    }`}
                    aria-hidden
                  />
                  <span className="relative z-10 truncate">{link.label}</span>
                </Link>
              );
            })}
          </div>
        </div>
      ))}

      {optionalLinks.length > 0 && (
      <div className="border-t border-[var(--line)] pt-3">
        <button
          type="button"
          onClick={() => setShowOptional((prev) => !prev)}
          aria-expanded={optionalExpanded}
          className="flex w-full items-center justify-between rounded-lg px-3 py-1.5 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--text-dim)] transition-colors hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] cursor-pointer"
        >
          <span>{OPTIONAL_NAV_GROUP.label}</span>
          <ChevronDown
            className={`h-3.5 w-3.5 transition-transform ${optionalExpanded ? "rotate-180" : ""}`}
            aria-hidden
          />
        </button>
        {optionalExpanded && (
          <div className="mt-1.5 space-y-0.5">
            {optionalLinks.map((link) => {
              const active = pathname === link.href || (pathname?.startsWith(link.href + "/") ?? false);
              const Icon = link.icon;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  onClick={onNavigate}
                  className={`relative flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "text-white font-semibold"
                      : "text-[var(--text-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)]"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="sidebar-active-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 34 }}
                      className="absolute inset-0 rounded-xl bg-[#014251] shadow-xs"
                      aria-hidden
                    />
                  )}
                  <Icon
                    className={`relative z-10 h-4 w-4 shrink-0 ${
                      active ? "text-emerald-200" : "text-[var(--text-dim)]"
                    }`}
                    aria-hidden
                  />
                  <span className="relative z-10 truncate">{link.label}</span>
                </Link>
              );
            })}
          </div>
        )}
      </div>
      )}
    </nav>
  );
}

function UserProfilePill({ user, role }: { user: CurrentUser | null; role: string | null }) {
  if (!user && !role) return null;
  const displayName = user?.name || user?.github_login || user?.email || "Workspace member";
  const handle = user?.github_login ? `@${user.github_login}` : user?.email ?? role?.replace("_", " ");
  const initials = displayName
    .split(/\s+/)
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="mb-2 flex items-center gap-2.5 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-2.5">
      {user?.avatar_url ? (
        <Image
          src={user.avatar_url}
          alt={displayName}
          width={32}
          height={32}
          unoptimized
          className="h-8 w-8 shrink-0 rounded-full border border-[var(--line)] object-cover"
        />
      ) : (
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#014251] text-xs font-bold text-white">
          {initials}
        </span>
      )}
      <div className="min-w-0 flex-1">
        <p className="truncate text-xs font-semibold text-[var(--foreground)]">{displayName}</p>
        {handle && <p className="truncate font-mono text-[10px] text-[var(--text-dim)]">{handle}</p>}
      </div>
    </div>
  );
}

export function Sidebar() {
  const router = useRouter();
  const pathname = usePathname();
  const [loggedIn, setLoggedIn] = useState(false);
  const [role, setRole] = useState<string | null>(null);
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    queueMicrotask(async () => {
      let token = getAccessToken();
      if (!token) token = await bootstrapSession();
      if (cancelled) return;
      setLoggedIn(!!token);
      setRole(decodeAccessTokenClaims()?.role ?? null);
      setMobileOpen(false);
      if (token && !user) {
        api
          .me()
          .then((me) => {
            if (!cancelled) setUser(me);
          })
          .catch(() => {});
      }
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);

  const visibleGroups = NAV_GROUPS.map((group) => ({
    ...group,
    links: group.links.filter((link) => !link.roles || link.roles.includes(role ?? "")),
  })).filter((group) => group.links.length > 0);

  const footer = (onNavigate?: () => void) => (
    <div className="shrink-0 space-y-1 border-t border-[var(--line)] p-3">
      {loggedIn ? (
        <>
          <UserProfilePill user={user} role={role} />
          <button
            type="button"
            onClick={async () => {
              onNavigate?.();
              await logout();
              router.push("/login");
            }}
            className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-sm font-semibold text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] cursor-pointer"
          >
            <LogOut className="h-4 w-4 text-[var(--text-dim)]" aria-hidden />
            Log out
          </button>
        </>
      ) : (
        <Link
          href="/login"
          onClick={onNavigate}
          className="block rounded-full bg-[#014251] px-4 py-2 text-center text-sm font-semibold text-white transition-all hover:bg-[#025b6f]"
        >
          Sign in
        </Link>
      )}
      <div className="flex items-center justify-between px-1 pt-0.5">
        <CookiePreferencesButton className="rounded-lg px-2 py-1 text-left text-[11px] font-medium text-[var(--text-dim)] transition-colors hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] cursor-pointer" />
        <a
          href={MARKETING_URL}
          className="rounded-lg px-2 py-1 text-[11px] font-medium text-[var(--text-dim)] transition-colors hover:text-[var(--foreground)]"
        >
          Site ↗
        </a>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-40 lg:flex lg:w-64 lg:flex-col lg:border-r lg:border-[var(--line)] lg:bg-[var(--surface)]">
        <div className="shrink-0 border-b border-[var(--line)] px-4 py-4">
          <Logo />
        </div>
        <NavContent visibleGroups={visibleGroups} pathname={pathname} />
        {footer()}
      </aside>

      <header className="glass-nav sticky top-0 z-50 flex items-center justify-between gap-3 px-4 py-3 lg:hidden">
        <Logo />
        <button
          type="button"
          onClick={() => setMobileOpen(true)}
          aria-label="Open menu"
          className="rounded-xl border border-[var(--line)] bg-white p-2 text-[var(--text-muted)] hover:bg-[var(--surface-raised)]"
        >
          <Menu className="h-5 w-5" aria-hidden />
        </button>
      </header>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-[#111111]/35 backdrop-blur-xs" onClick={() => setMobileOpen(false)} aria-hidden />
          <div className="absolute inset-y-0 left-0 flex w-72 flex-col bg-[var(--surface)] shadow-xl">
            <div className="flex shrink-0 items-center justify-between border-b border-[var(--line)] px-4 py-4">
              <Logo />
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close menu"
                className="rounded-xl p-2 text-[var(--text-muted)] hover:bg-[var(--surface-raised)]"
              >
                <X className="h-5 w-5" aria-hidden />
              </button>
            </div>
            <NavContent visibleGroups={visibleGroups} pathname={pathname} onNavigate={() => setMobileOpen(false)} />
            {footer(() => setMobileOpen(false))}
          </div>
        </div>
      )}
    </>
  );
}
