import { useStore } from "../stores/useStore";
import { Sun, Moon, Monitor } from "lucide-react";

const OPTIONS = [
  { id: "light" as const, icon: Sun, label: "浅色" },
  { id: "system" as const, icon: Monitor, label: "跟随系统" },
  { id: "dark" as const, icon: Moon, label: "深色" },
];

export default function ThemeToggle() {
  const { theme, setTheme } = useStore();
  return (
    <div className="magnetic no-drag flex items-center gap-0.5 rounded-full glass p-0.5 shadow-sm">
      {OPTIONS.map((o) => {
        const Icon = o.icon;
        const active = theme === o.id;
        return (
          <button
            key={o.id}
            title={o.label}
            aria-label={o.label}
            onClick={() => setTheme(o.id)}
            className={`flex items-center justify-center w-7 h-7 rounded-full transition-all duration-300 ${
              active
                ? "bg-gradient-to-br from-brand-500 to-violet-500 text-white shadow-glow"
                : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
          </button>
        );
      })}
    </div>
  );
}
