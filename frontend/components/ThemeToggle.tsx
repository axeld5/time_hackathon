"use client";

import { useSyncExternalStore, type MouseEvent } from "react";

const STORAGE_KEY = "biscuitpilot-theme";
let preference: "light" | "dark" | undefined;

function isDark() {
  return document.documentElement.dataset.theme === "dark";
}

function subscribe(onChange: () => void) {
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)");
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "light" || stored === "dark") preference = stored;
  } catch {
    // Storage can be blocked; the choice still works for this page.
  }
  const syncSystem = () => {
    if (!preference) root.dataset.theme = system.matches ? "dark" : "light";
  };
  const observer = new MutationObserver(onChange);
  observer.observe(root, { attributeFilter: ["data-theme"] });
  system.addEventListener("change", syncSystem);
  return () => {
    observer.disconnect();
    system.removeEventListener("change", syncSystem);
  };
}

function toggleTheme(event: MouseEvent<HTMLButtonElement>) {
  const root = document.documentElement;
  const next = isDark() ? "light" : "dark";
  const apply = () => {
    preference = next;
    root.dataset.theme = next;
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Keep the in-page choice if it cannot be saved.
    }
  };

  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) {
    apply();
    return;
  }

  const button = event.currentTarget.getBoundingClientRect();
  const x = button.left + button.width / 2;
  const y = button.top + button.height / 2;
  const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  const transition = document.startViewTransition(apply);
  void transition.ready.then(() => {
    root.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
      { duration: 450, easing: "cubic-bezier(.2,.7,.25,1)", pseudoElement: "::view-transition-new(root)" },
    );
  }, () => {
    // The browser may skip the animation; it still applies the theme.
  });
}

export function ThemeToggle() {
  const dark = useSyncExternalStore(subscribe, isDark, () => false);
  return (
    <button
      type="button"
      aria-label="Dark theme"
      aria-pressed={dark}
      onClick={toggleTheme}
      className="grid size-8 shrink-0 place-items-center border border-line text-ink hover:border-ink hover:bg-paper-2 aria-pressed:bg-paper-2"
    >
      <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.25">
        <path d="M13.5 10A6 6 0 0 1 6 2.5a6 6 0 1 0 7.5 7.5Z" />
      </svg>
    </button>
  );
}
