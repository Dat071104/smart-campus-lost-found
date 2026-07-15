import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../features/auth/auth-context";
import { IconAdmin, IconBell, IconChat, IconCreate, IconFeed, IconMyPosts, IconProfile } from "./nav-icons";

type NavItem = { to: string; labelKey: string; icon: ReactNode };

export function BottomNav() {
  const { t } = useTranslation();
  const { currentUser } = useAuth();
  const navItems: NavItem[] = [
    { to: "/feed", labelKey: "nav.feed", icon: <IconFeed /> },
    { to: "/create-post", labelKey: "nav.createPost", icon: <IconCreate /> },
    { to: "/my-posts", labelKey: "nav.myPosts", icon: <IconMyPosts /> },
    { to: "/chat", labelKey: "nav.chat", icon: <IconChat /> },
    { to: "/notifications", labelKey: "nav.notifications", icon: <IconBell /> },
    { to: "/profile", labelKey: "nav.profile", icon: <IconProfile /> },
    ...(currentUser?.role === "admin" ? [{ to: "/admin", labelKey: "nav.admin", icon: <IconAdmin /> }] : [])
  ];

  return (
    <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-panel/95 backdrop-blur-md" aria-label={t("nav.feed")}>
      <div className="mx-auto w-full max-w-shell px-1.5 py-1.5 md:max-w-desktop">
      <ul className={`grid gap-0.5 ${navItems.length === 7 ? "grid-cols-7" : navItems.length === 6 ? "grid-cols-6" : "grid-cols-5"}`}>
        {navItems.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              className={({ isActive }) =>
                [
                  "flex min-h-[3.25rem] flex-col items-center justify-center gap-0.5 rounded-2xl px-1 py-1.5 text-center transition",
                  isActive ? "bg-navy text-white shadow-sm" : "bg-transparent text-muted hover:bg-surface hover:text-ink"
                ].join(" ")
              }
            >
              <span className="flex h-5 w-5 items-center justify-center">{item.icon}</span>
              <span className="max-w-full truncate text-[10px] font-semibold leading-tight tracking-tight sm:text-[11px]">{t(item.labelKey)}</span>
            </NavLink>
          </li>
        ))}
      </ul>
      </div>
    </nav>
  );
}
