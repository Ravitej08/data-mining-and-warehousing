import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Compass,
  Database,
  LayoutDashboard,
  Library,
  Menu,
  MessageSquareText,
  Search,
  Sparkles,
  TrendingUp,
  UserRound,
  UsersRound,
  X,
  type LucideIcon,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Badge } from "./ui";

type NavigationItem = {
  label: string;
  path: string;
  icon: LucideIcon;
  end?: boolean;
};

const memberNavigation: NavigationItem[] = [
  { label: "Home", path: "/", icon: LayoutDashboard, end: true },
  { label: "Search", path: "/search", icon: Search },
  { label: "Community", path: "/community", icon: MessageSquareText },
  { label: "Library", path: "/library", icon: Library },
  { label: "People", path: "/people", icon: UsersRound },
  { label: "Recommendations", path: "/recommendations", icon: Sparkles },
  { label: "Trends", path: "/trends", icon: TrendingUp },
  { label: "Research Assistant", path: "/assistant", icon: Compass },
  { label: "Profile", path: "/profile", icon: UserRound },
];

const adminNavigation: NavigationItem[] = [
  { label: "Ingestion", path: "/admin/ingestion", icon: Database },
  { label: "Monitoring", path: "/admin/monitoring", icon: Activity },
  { label: "Analytics", path: "/admin/analytics", icon: BarChart3 },
];

function NavigationLinks({
  items,
  onNavigate,
}: {
  items: NavigationItem[];
  onNavigate: () => void;
}) {
  return (
    <ul className="navigation-list">
      {items.map(({ label, path, icon: Icon, end }) => (
        <li key={path}>
          <NavLink
            to={path}
            end={end}
            onClick={onNavigate}
            className={({ isActive }) => `navigation-link ${isActive ? "is-active" : ""}`}
          >
            <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        </li>
      ))}
    </ul>
  );
}

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [userRole, setUserRole] = useState<string | null>(null);
  const location = useLocation();

  useEffect(() => {
    let active = true;
    fetch("/api/me", { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { user?: { role?: string } } | null) => {
  if (active) setUserRole(data?.user?.role ?? null);
})
      .catch(() => {
        if (active) setUserRole(null);
      });
    return () => {
      active = false;
    };
  }, [location.pathname]);

  const allNavigation = userRole === "admin" ? [...memberNavigation, ...adminNavigation] : memberNavigation;
  const currentPage = allNavigation.find(
    (item) => location.pathname === item.path || (item.path !== "/" && location.pathname.startsWith(`${item.path}/`)),
  );

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      {mobileOpen && (
        <button
          className="sidebar-backdrop"
          type="button"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        />
      )}
      <aside className={`sidebar ${mobileOpen ? "sidebar--open" : ""}`} id="primary-navigation">
        <Link className="brand" to="/" aria-label="Chanakya Research Commons home" onClick={() => setMobileOpen(false)}>
          <span className="brand__mark"><BookOpen size={22} strokeWidth={1.8} aria-hidden="true" /></span>
          <span className="brand__name">
            <strong>Chanakya</strong>
            <span>Research Commons</span>
          </span>
        </Link>

        <div className="sidebar__scroll">
          <div className="navigation-group">
            <p className="navigation-label">Workspace</p>
            <nav aria-label="Member navigation">
              <NavigationLinks items={memberNavigation} onNavigate={() => setMobileOpen(false)} />
            </nav>
          </div>

          {userRole === "admin" && (
            <div className="navigation-group navigation-group--admin">
              <p className="navigation-label">Administration</p>
              <nav aria-label="Administration navigation">
                <NavigationLinks items={adminNavigation} onNavigate={() => setMobileOpen(false)} />
              </nav>
            </div>
          )}
        </div>

        <div className="sidebar__footer">
          <span className="sidebar__footer-mark" aria-hidden="true">C</span>
          <span>
            <strong>Research, together.</strong>
            <small>A university commons</small>
          </span>
        </div>
      </aside>

      <div className="shell-main">
        <header className="topbar">
          <button
            className="icon-button mobile-menu-button"
            type="button"
            aria-label={mobileOpen ? "Close navigation" : "Open navigation"}
            aria-controls="primary-navigation"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((open) => !open)}
          >
            {mobileOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
          <div className="topbar__context">
            <span className="topbar__workspace">RESEARCH COMMONS</span>
            <span className="topbar__separator">/</span>
            <span className="topbar__current">{currentPage?.label ?? "Page not found"}</span>
          </div>
          <div className="topbar__tools">
            <label className="sr-only" htmlFor="global-search-preview">Global search</label>
            <div className="topbar-search">
              <Search size={16} aria-hidden="true" />
              <input
                id="global-search-preview"
                type="search"
                placeholder="Search the commons"
                disabled
                aria-describedby="search-preview-note"
              />
              <span className="topbar-search__shortcut" aria-hidden="true">⌘ K</span>
            </div>
            <span className="sr-only" id="search-preview-note">
              Search will be enabled when search functionality is implemented.
            </span>
            <Badge tone="teal">University workspace</Badge>
            <Link className="topbar-profile" to="/profile" aria-label="Open profile page">
              <span className="topbar-profile__icon"><UserRound size={17} aria-hidden="true" /></span>
            </Link>
          </div>
        </header>

        <main className="main-content" id="main-content" tabIndex={-1}>
          <div className="content-container">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
