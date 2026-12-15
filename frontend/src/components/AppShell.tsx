import { useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  Bell,
  CalendarDays,
  CheckSquare,
  Clock,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLicense } from "../context/LicenseContext";
import { StatusBadge } from "./StatusBadge";

interface AppShellProps {
  children: ReactNode;
}

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  visible: boolean;
}

const BREADCRUMB_TITLES: Record<string, string> = {
  "/": "Dashboard",
  "/timesheets": "Weekly Timesheet",
  "/leaves": "Leave & Holidays",
  "/approvals": "Approvals & Adjustments",
  "/admin": "Administration",
};

export function AppShell({ children }: AppShellProps) {
  const { user, hasPermission, hasAnyPermission, logout } = useAuth();
  const { setupStatus, licenseRenewalRequired } = useLicense();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  const canSeeApprovals = hasAnyPermission("timesheet:approve", "leave:approve");
  const canSeeAdmin = hasAnyPermission(
    "roles:read",
    "roles:manage",
    "users:read",
    "users:manage",
    "projects:manage",
    "settings:manage"
  );

  const navItems: NavItem[] = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, visible: true },
    {
      to: "/timesheets",
      label: "Timesheet Grid",
      icon: Clock,
      visible: hasAnyPermission("timesheet:read", "timesheet:create"),
    },
    {
      to: "/leaves",
      label: "Leave & Holidays",
      icon: CalendarDays,
      visible: hasAnyPermission("leave:read", "leave:create", "holidays:read"),
    },
    {
      to: "/approvals",
      label: "Approvals",
      icon: CheckSquare,
      visible: canSeeApprovals,
    },
    {
      to: "/admin",
      label: "Admin & Settings",
      icon: Settings,
      visible: canSeeAdmin,
    },
  ].filter((item) => item.visible);

  const currentTitle = BREADCRUMB_TITLES[location.pathname] ?? "Workspace";
  const initials = (user?.full_name ?? "U")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  async function handleLogout() {
    await logout();
    navigate("/login");
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-[#F4F6FA] px-4 py-6">
      <div>
        <div className="mb-8 flex items-center justify-between px-2">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-[12px] bg-[#1B3863] text-white shadow-[0_6px_14px_rgba(27,56,99,0.25)]">
              <span className="text-lg font-bold tracking-tight">M</span>
            </div>
            <div>
              <p className="text-base font-bold leading-tight text-[#0B132B]">Timemap</p>
              <p className="text-[11px] font-medium text-[#0B132B]/55">
                {setupStatus?.company_name ?? "Medhavat Technologies"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="neu-btn flex h-8 w-8 items-center justify-center lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex flex-col gap-2" aria-label="Main navigation">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `group flex items-center gap-3 px-3.5 py-2.5 text-sm font-semibold transition-all ${
                    isActive
                      ? "neu-pill-active"
                      : "rounded-[12px] text-[#0B132B]/75 hover:bg-white/70 hover:text-[#1B3863]"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <span
                      className={`h-2 w-2 rounded-full transition-colors ${
                        isActive ? "bg-[#00D2FF]" : "bg-transparent group-hover:bg-[#1B3863]/25"
                      }`}
                    />
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 border-t border-[#1B3863]/10 pt-4">
        {setupStatus?.license && (
          <div className="neu-inset rounded-[12px] p-3">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wide text-[#0B132B]/55">
                Subscription
              </span>
              <StatusBadge status={setupStatus.license.status} />
            </div>
            <p className="mt-1.5 text-xs font-medium text-[#0B132B]/75 tabular-nums-metric">
              Seats: {setupStatus.license.active_users} / {setupStatus.license.max_users}
            </p>
          </div>
        )}

        <button
          type="button"
          onClick={handleLogout}
          className="neu-btn flex w-full items-center justify-center gap-2 px-3 py-2 text-xs font-semibold text-[#1B3863]"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F4F6FA] text-[#0B132B]">
      {/* Desktop Fixed Left Sidebar (240px) */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[240px] border-r border-[#1B3863]/10 lg:block">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer Sidebar */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-[#0B132B]/35 backdrop-blur-[2px] lg:hidden"
          onClick={() => setMobileOpen(false)}
        >
          <aside
            className="h-full w-[260px] shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-h-screen flex-col lg:pl-[240px]">
        {/* Top Header Bar */}
        <header className="sticky top-0 z-20 flex items-center justify-between gap-4 border-b border-[#1B3863]/10 bg-[#F4F6FA]/95 px-4 py-3.5 backdrop-blur-sm lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="neu-btn flex h-9 w-9 items-center justify-center lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div>
              <p className="text-muted-label">
                Timemap <span className="mx-1 text-[#0B132B]/35">&gt;</span>{" "}
                <span className="font-semibold text-[#1B3863]">{currentTitle}</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="relative hidden md:block">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#0B132B]/45" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Quick search..."
                className="neu-inset w-56 py-1.5 pl-8 pr-3 text-xs text-[#0B132B] placeholder:text-[#0B132B]/40"
              />
            </div>

            <button
              type="button"
              onClick={() => navigate(canSeeApprovals ? "/approvals" : "/leaves")}
              className="neu-btn relative flex h-9 w-9 items-center justify-center text-[#1B3863]"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              <span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-[#00D2FF]" />
            </button>

            <div className="flex items-center gap-2.5 rounded-[12px] border border-[#1B3863]/10 bg-[#F4F6FA] px-2.5 py-1.5 shadow-[-3px_-3px_6px_#FFFFFF,3px_3px_8px_rgba(27,56,99,0.08)]">
              <div className="flex h-7 w-7 items-center justify-center rounded-full bg-[#1B3863] text-xs font-bold text-white">
                {initials}
              </div>
              <div className="hidden text-left sm:block">
                <p className="text-xs font-semibold leading-tight text-[#0B132B]">
                  {user?.full_name}
                </p>
                <p className="text-[11px] leading-tight text-[#4A3AFF] font-medium">
                  {user?.role_name}
                </p>
              </div>
            </div>
          </div>
        </header>

        {/* Subscription Renewal Banner if Expired/Over-Seat */}
        {(licenseRenewalRequired || setupStatus?.license?.status === "EXPIRED") && (
          <div className="mx-4 mt-4 flex items-center justify-between gap-3 rounded-[14px] border border-[#FCA5A5] bg-[#FEE2E2] px-4 py-3 text-[#991B1B] lg:mx-8">
            <div className="flex items-center gap-2.5">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <p className="text-xs font-semibold">
                Subscription Renewal Required — Contact Medhavat Technologies to renew your Timemap license key.
              </p>
            </div>
            {hasPermission("license:manage") && (
              <span className="text-xs font-bold underline">Admin Access Active</span>
            )}
          </div>
        )}

        <main className="flex-1 px-4 py-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
