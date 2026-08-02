/**
 * Design-system primitives — the single source of truth for surface, color,
 * typography and interaction tokens across the desktop app.
 *
 * Every component consumes the CSS custom properties defined in
 * `styles/globals.css` (:root + .dark), so they adapt to light/dark/system
 * automatically. This is what keeps the whole UI consistent and top-tier —
 * business components should compose these instead of raw Tailwind greys.
 */
import {
  type ReactNode,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type TextareaHTMLAttributes,
  type SelectHTMLAttributes,
  type HTMLAttributes,
} from "react";
import { Loader2 } from "lucide-react";

type DivProps = HTMLAttributes<HTMLDivElement>;

/* ── Card / Panel ─────────────────────────────────────────────── */
export function Card({
  children,
  className = "",
  hover = false,
  magnetic = false,
  ...rest
}: { children: ReactNode; className?: string; hover?: boolean; magnetic?: boolean } & DivProps) {
  return (
    <div
      className={`glass rounded-2xl p-4 ${
        hover ? "hover:shadow-glass transition-all duration-300" : ""
      } ${magnetic ? "magnetic" : ""} ${className}`}
      {...rest}
    >
      {children}
    </div>
  );
}

export function Panel({
  children,
  className = "",
  ...rest
}: { children: ReactNode; className?: string } & DivProps) {
  return (
    <div className={`glass-strong rounded-2xl p-5 ${className}`} {...rest}>
      {children}
    </div>
  );
}

/* ── SectionTitle ─────────────────────────────────────────────── */
export function SectionTitle({
  icon,
  children,
  action,
  className = "",
}: {
  icon?: ReactNode;
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <h2
      className={`text-base font-semibold text-[var(--text-primary)] mb-3 flex items-center gap-2 ${className}`}
    >
      {icon}
      <span>{children}</span>
      {action && <span className="ml-auto">{action}</span>}
    </h2>
  );
}

/* ── Button / IconButton ──────────────────────────────────────── */
type Variant = "primary" | "ghost" | "danger" | "soft";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-[var(--accent)] text-white hover:opacity-90 shadow-glow",
  ghost: "text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--accent-soft)]",
  danger: "text-red-400 hover:bg-red-500/10",
  soft: "bg-[var(--accent-soft)] text-[var(--accent)] hover:bg-[var(--accent-soft)]/70",
};

export function Button({
  variant = "primary",
  magnetic = false,
  className = "",
  children,
  ...rest
}: { variant?: Variant; magnetic?: boolean; children: ReactNode } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={`inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-200 ${
        VARIANTS[variant]
      } ${magnetic ? "magnetic" : ""} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

export function IconButton({
  variant = "ghost",
  className = "",
  children,
  ...rest
}: { variant?: Variant; children: ReactNode } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={`inline-flex items-center justify-center p-2 rounded-lg transition-colors ${
        VARIANTS[variant]
      } ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

/* ── Input / Textarea / Select ────────────────────────────────── */
export function Input({
  className = "",
  ...rest
}: { className?: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={`w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface-strong)] px-4 py-2.5 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)] focus:border-transparent transition-all ${className}`}
      {...rest}
    />
  );
}

export function Textarea({
  className = "",
  ...rest
}: { className?: string } & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={`w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface-strong)] px-4 py-3 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)] focus:border-transparent resize-none transition-all ${className}`}
      {...rest}
    />
  );
}

export function Select({
  className = "",
  children,
  ...rest
}: { className?: string; children: ReactNode } & SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={`rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface-strong)] px-3 py-2 text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)] transition-all ${className}`}
      {...rest}
    >
      {children}
    </select>
  );
}

/* ── Badge ────────────────────────────────────────────────────── */
type Tone = "brand" | "green" | "blue" | "amber" | "red" | "gray";
const TONES: Record<Tone, string> = {
  brand: "bg-[var(--accent-soft)] text-[var(--accent)]",
  green: "bg-emerald-500/15 text-emerald-400",
  blue: "bg-sky-500/15 text-sky-400",
  amber: "bg-amber-500/15 text-amber-400",
  red: "bg-red-500/15 text-red-400",
  gray: "bg-[var(--bg-surface-strong)] text-[var(--text-muted)]",
};
export function Badge({
  tone = "brand",
  className = "",
  children,
}: {
  tone?: Tone;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium ${
        TONES[tone]
      } ${className}`}
    >
      {children}
    </span>
  );
}

/* ── EmptyState / Skeleton / Spinner ─────────────────────────── */
export function EmptyState({
  icon,
  title,
  hint,
  className = "",
}: {
  icon?: ReactNode;
  title?: string;
  hint?: string;
  className?: string;
}) {
  return (
    <div
      className={`flex flex-col items-center justify-center text-center text-[var(--text-muted)] py-10 ${className}`}
    >
      {icon && <div className="mb-3 opacity-40">{icon}</div>}
      {title && <p className="text-sm font-medium text-[var(--text-secondary)]">{title}</p>}
      {hint && <p className="text-xs mt-1">{hint}</p>}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} />;
}

export function Spinner({ className = "" }: { className?: string }) {
  return (
    <Loader2 className={`w-4 h-4 animate-spin text-[var(--accent)] ${className}`} />
  );
}
