import { useStore } from "../stores/useStore";
import ThemeToggle from "./ThemeToggle";
import {
  MessageSquare,
  Code2,
  FileText,
  Palette,
  Plus,
  Settings as SettingsIcon,
  Cpu,
  Package,
  Home,
  BookOpen,
  FileSearch,
  Trash2,
  Edit3,
  Check,
  X,
  BarChart3,
  GitBranch,
} from "lucide-react";
import { useState } from "react";
import { useI18n } from "../i18n";

const NAV_ITEMS = [
  { id: "dashboard" as const, labelKey: "nav.dashboard", icon: Home },
  { id: "chat" as const, labelKey: "nav.chat", icon: MessageSquare },
  { id: "knowledge" as const, labelKey: "nav.knowledge", icon: BookOpen },
  { id: "documents" as const, labelKey: "nav.documents", icon: FileSearch },
  { id: "skills" as const, labelKey: "nav.skills", icon: Package },
  { id: "agents" as const, labelKey: "nav.agents", icon: Cpu },
  { id: "supply_chain" as const, labelKey: "nav.activity", icon: BarChart3 },
  { id: "orchestrator" as const, labelKey: "nav.activity", icon: GitBranch },
];

const MODES = [
  { id: "office" as const, labelKey: "scenario.office", icon: FileText },
  { id: "code" as const, labelKey: "scenario.code", icon: Code2 },
  { id: "creative" as const, labelKey: "scenario.design", icon: Palette },
];

function relativeTime(iso: string, lang: 'zh' | 'en'): string {
  const t = new Date(iso).getTime();
  const diff = Date.now() - t;
  const min = Math.floor(diff / 60000);
  if (min < 1) return lang === 'en' ? 'just now' : '刚刚';
  if (min < 60) return lang === 'en' ? `${min}m` : `${min}分钟`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return lang === 'en' ? `${hr}h` : `${hr}小时`;
  const day = Math.floor(hr / 24);
  if (day < 7) return lang === 'en' ? `${day}d` : `${day}天`;
  const d = new Date(iso);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

interface SidebarProps {
  onPageChange?: () => void;
}

export default function Sidebar({ onPageChange }: SidebarProps) {
  const {
    page,
    setPage,
    mode,
    setMode,
    tasks,
    currentTaskId,
    setCurrentTask,
    createTask,
    deleteTask,
    updateTask,
  } = useStore();

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const { t: tt, lang } = useI18n();

  const startEdit = (id: string, currentTitle: string) => {
    setEditingId(id);
    setEditTitle(currentTitle);
  };

  const commitEdit = () => {
    if (editingId && editTitle.trim()) {
      updateTask(editingId, { title: editTitle.trim() });
    }
    setEditingId(null);
    setEditTitle("");
  };

  const handleNav = (id: string) => {
    setPage(id as any);
    onPageChange?.();
  };

  const handleNewTask = () => {
    createTask();
    setPage("chat");
    onPageChange?.();
  };

  return (
    <aside
      className="w-[260px] flex flex-col shrink-0 glass"
      style={{ background: "var(--bg-sidebar)", borderRight: "1px solid var(--border-subtle)" }}
    >
      {/* Logo area */}
      <div className="drag-region h-11 flex items-center px-4" style={{ borderBottom: "1px solid var(--border-subtle)" }}>
        <div className="flex items-center gap-2 no-drag">
          <div className="w-6 h-6 rounded-md flex items-center justify-center" style={{ background: "var(--accent)", boxShadow: "0 0 12px var(--accent-glow)" }}>
            <Cpu className="w-3.5 h-3.5 text-white" />
          </div>
          <span className="font-semibold text-sm" style={{ color: "var(--text-primary)" }}>GleanChwah</span>
          <span className="text-[10px] font-mono" style={{ color: "var(--text-muted)" }}>v0.9.2</span>
        </div>
      </div>

      {/* Workspace mode switcher */}
      <div className="px-3 pt-3 pb-2 no-drag">
        <div className="grid grid-cols-3 gap-0.5 rounded-lg p-0.5" style={{ background: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
          {MODES.map((m) => {
            const Icon = m.icon;
            const active = mode === m.id;
            return (
              <button
                key={m.id}
                onClick={() => setMode(m.id)}
                title={tt(m.labelKey, m.labelKey)}
                className="flex items-center justify-center py-1.5 rounded-md text-xs transition-all duration-200"
                style={{
                  background: active ? "var(--bg-surface-strong)" : "transparent",
                  color: active ? "var(--accent)" : "var(--text-muted)",
                  fontWeight: active ? 600 : 400,
                  boxShadow: active ? "0 1px 3px var(--accent-glow)" : "none",
                }}
              >
                <Icon className="w-3.5 h-3.5 mr-1" />
                <span>{tt(m.labelKey, m.labelKey).slice(0, 2)}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Navigation — Linear Aesthetic with active line */}
      <nav className="px-3 pb-2 space-y-0.5 no-drag">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = page === item.id;
          return (
            <button
              key={item.id}
              onClick={() => handleNav(item.id)}
              className={`w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-all duration-200 ${
                active ? "nav-active-line" : ""
              }`}
              style={{
                background: active ? "var(--accent-soft)" : "transparent",
                color: active ? "var(--accent)" : "var(--text-secondary)",
                fontWeight: active ? 500 : 400,
              }}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{tt(item.labelKey, item.labelKey)}</span>
            </button>
          );
        })}
      </nav>

      {/* Divider */}
      <div className="mx-3 my-1" style={{ borderTop: "1px solid var(--border-subtle)" }} />

      {/* Tasks header + new button */}
      <div className="px-3 pt-2 pb-1 flex items-center justify-between no-drag">
        <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
          {tt('task.title', '任务')} <span style={{ color: "var(--text-muted)", opacity: 0.6 }}>· {tasks.length}</span>
        </span>
        <button
          onClick={handleNewTask}
          title={lang === 'en' ? 'New task' : '新建任务'}
          className="p-1 rounded-md transition-colors"
          style={{ color: "var(--text-muted)" }}
          onMouseEnter={(e) => { e.currentTarget.style.color = "var(--accent)"; e.currentTarget.style.background = "var(--accent-soft)"; }}
          onMouseLeave={(e) => { e.currentTarget.style.color = "var(--text-muted)"; e.currentTarget.style.background = "transparent"; }}
        >
          <Plus className="w-4 h-4" />
        </button>
      </div>

      {/* Task list */}
      <div className="flex-1 overflow-y-auto px-2 pb-2 no-drag">
        {tasks.length === 0 ? (
          <div className="text-center text-xs py-6" style={{ color: "var(--text-muted)" }}>
            {tt('task.empty', '暂无任务')}
            <br />
            <button
              onClick={handleNewTask}
              className="mt-2 hover:underline"
              style={{ color: "var(--accent)" }}
            >
              {lang === 'en' ? 'Create one' : '新建一个'}
            </button>
          </div>
        ) : (
          <div className="space-y-0.5">
            {tasks.map((task) => {
              const active = task.id === currentTaskId;
              const isEditing = editingId === task.id;
              return (
                <div
                  key={task.id}
                  onClick={() => {
                    if (!isEditing) {
                      setCurrentTask(task.id);
                      setPage("chat");
                      onPageChange?.();
                    }
                  }}
                  className="group flex items-start gap-2 px-2 py-2 rounded-md cursor-pointer transition-all duration-200"
                  style={{
                    background: active ? "var(--accent-soft)" : "transparent",
                    border: active ? "1px solid var(--border-subtle)" : "1px solid transparent",
                  }}
                >
                  <div className="flex-1 min-w-0">
                    {isEditing ? (
                      <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                        <input
                          autoFocus
                          value={editTitle}
                          onChange={(e) => setEditTitle(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") commitEdit();
                            if (e.key === "Escape") { setEditingId(null); setEditTitle(""); }
                          }}
                          className="flex-1 min-w-0 px-1 py-0.5 text-xs rounded outline-none"
                          style={{ border: "1px solid var(--accent)", background: "var(--bg-surface-strong)", color: "var(--text-primary)" }}
                        />
                        <button onClick={commitEdit} className="p-0.5 rounded" style={{ color: "var(--success)" }}>
                          <Check className="w-3 h-3" />
                        </button>
                        <button onClick={() => { setEditingId(null); setEditTitle(""); }} className="p-0.5 rounded" style={{ color: "var(--text-muted)" }}>
                          <X className="w-3 h-3" />
                        </button>
                      </div>
                    ) : (
                      <div
                        className="text-xs truncate"
                        style={{ color: active ? "var(--accent)" : "var(--text-secondary)", fontWeight: active ? 500 : 400 }}
                        title={task.title}
                      >
                        {task.title}
                      </div>
                    )}
                    <div className="text-[10px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                      {relativeTime(task.updatedAt, lang)} · {task.messages.length}{lang === 'en' ? ' msgs' : ' 条'}
                    </div>
                  </div>
                  {!isEditing && (
                    <div className="opacity-0 group-hover:opacity-100 flex items-center gap-0.5 shrink-0 transition-opacity">
                      <button
                        onClick={(e) => { e.stopPropagation(); startEdit(task.id, task.title); }}
                        className="p-0.5 rounded"
                        style={{ color: "var(--text-muted)" }}
                        title={lang === 'en' ? 'Rename' : '重命名'}
                      >
                        <Edit3 className="w-3 h-3" />
                      </button>
                      {tasks.length > 1 && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            if (confirm(lang === 'en' ? `Delete task "${task.title}"?` : `删除任务「${task.title}」？`)) {
                              deleteTask(task.id);
                            }
                          }}
                          className="p-0.5 rounded"
                          style={{ color: "var(--text-muted)" }}
                          title={lang === 'en' ? 'Delete' : '删除'}
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Footer — ThemeToggle + Settings */}
      <div className="p-3 no-drag flex items-center gap-2" style={{ borderTop: "1px solid var(--border-subtle)" }}>
        <ThemeToggle />
        <div className="flex-1" />
        <button
          onClick={() => handleNav("settings")}
          className="flex items-center gap-2 px-2 py-1.5 rounded-md text-xs transition-all duration-200"
          style={{
            color: page === "settings" ? "var(--accent)" : "var(--text-muted)",
            background: page === "settings" ? "var(--accent-soft)" : "transparent",
          }}
        >
          <SettingsIcon className="w-4 h-4" />
          <span>{tt('nav.settings', '设置')}</span>
        </button>
      </div>
    </aside>
  );
}
