import { NavLink } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../features/auth/auth-context";

export function BottomNav() {
  const { t } = useTranslation();
  const { currentUser } = useAuth();
  const navItems = [
    { to: "/feed", labelKey: "nav.feed" },
    { to: "/create-post", labelKey: "nav.createPost" },
    { to: "/my-posts", labelKey: "nav.myPosts" },
    { to: "/chat", labelKey: "nav.chat" },
    { to: "/notifications", labelKey: "nav.notifications" },
    { to: "/profile", labelKey: "nav.profile" },
    ...(currentUser?.role === "admin" ? [{ to: "/admin", labelKey: "nav.admin" }] : [])
  ];

  return (
    <nav className="fixed inset-x-0 bottom-0 mx-auto w-full max-w-md border-t border-line bg-panel/95 px-2 py-2 backdrop-blur">
      <ul className={`grid gap-1 ${navItems.length === 7 ? "grid-cols-7" : navItems.length === 6 ? "grid-cols-6" : "grid-cols-5"}`}>
        {navItems.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              className={({ isActive }) =>
                [
                  "flex min-h-14 items-center justify-center rounded-2xl px-2 text-center text-xs font-medium transition",
                  isActive ? "bg-accent text-white" : "bg-transparent text-slate-600"
                ].join(" ")
              }
            >
              {t(item.labelKey)}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
