import { create } from "zustand";

interface Skill {
  name: string;
  description: string;
  category: string;
  state: string;
}

interface Agent {
  id: string;
  name: string;
  model: string;
  skills: number;
}

interface ChatMessage {
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: Date | string;
}

export interface Task {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  mode: "office" | "code" | "creative";
  subMode: string;
  agentId: string;
  model: string;
  messages: ChatMessage[];
}

interface PendingSkill {
  name: string;
  description: string;
  confidence?: number;
}

interface AppState {
  // Current page
  page: "dashboard" | "chat" | "knowledge" | "documents" | "skills" | "agents" | "settings" | "supply_chain" | "orchestrator";
  setPage: (page: AppState["page"]) => void;

  // Tasks (multi-session)
  tasks: Task[];
  currentTaskId: string;
  setCurrentTask: (id: string) => void;
  createTask: (title?: string, mode?: Task["mode"]) => string;
  updateTask: (id: string, patch: Partial<Task>) => void;
  deleteTask: (id: string) => void;
  addTaskMessage: (taskId: string, msg: ChatMessage) => void;
  clearTaskMessages: (taskId: string) => void;

  // Backward-compat (current task messages mirror)
  messages: ChatMessage[];
  addMessage: (msg: ChatMessage) => void;
  setMessages: (msgs: ChatMessage[]) => void;

  isProcessing: boolean;
  setProcessing: (v: boolean) => void;

  // Active mode
  mode: "code" | "office" | "creative";
  setMode: (mode: AppState["mode"]) => void;

  // Sub-mode
  subMode: string;
  setSubMode: (sm: string) => void;

  // Skills
  skills: Skill[];
  setSkills: (skills: Skill[]) => void;

  // Agents
  agents: Agent[];
  currentAgentId: string;
  setAgents: (agents: Agent[]) => void;
  setCurrentAgent: (id: string) => void;

  // Learning
  pendingSkills: PendingSkill[];
  setPendingSkills: (skills: PendingSkill[]) => void;

  // Model (dynamic list)
  models: string[];
  model: string;
  setModel: (m: string) => void;
  setModels: (m: string[]) => void;

  // API
  apiUrl: string;
  setApiUrl: (url: string) => void;

  // Theme (light / dark / system)
  theme: "light" | "dark" | "system";
  setTheme: (theme: AppState["theme"]) => void;

  // Persistence
  hydrate: () => void;
}

const STORAGE_KEY = "gleanchwah.tasks.v1";
const THEME_KEY = "gleanchwah.theme";

function loadTheme(): "light" | "dark" | "system" {
  if (typeof localStorage === "undefined") return "system";
  try {
    const t = localStorage.getItem(THEME_KEY);
    if (t === "light" || t === "dark" || t === "system") return t;
  } catch {
    /* ignore */
  }
  return "system";
}

export function applyTheme(theme: string): void {
  if (typeof document === "undefined") return;
  const mql = window.matchMedia("(prefers-color-scheme: dark)");
  const dark = theme === "dark" || (theme === "system" && mql.matches);
  document.documentElement.classList.toggle("dark", dark);
}

function makeId(): string {
  return "t_" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
}

function nowIso(): string {
  return new Date().toISOString();
}

function defaultTitle(): string {
  const d = new Date();
  return `新对话 · ${d.getMonth() + 1}/${d.getDate()} ${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function loadTasks(): Task[] {
  if (typeof localStorage === "undefined") return [];
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed as Task[];
  } catch {
    return [];
  }
}

function saveTasks(tasks: Task[]): void {
  if (typeof localStorage === "undefined") return;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(tasks));
  } catch {
    /* ignore quota errors */
  }
}

const initialTasks: Task[] = (() => {
  const stored = loadTasks();
  if (stored.length > 0) return stored;
  // Create a default first task
  const t: Task = {
    id: makeId(),
    title: defaultTitle(),
    createdAt: nowIso(),
    updatedAt: nowIso(),
    mode: "code",
    subMode: "",
    agentId: "default",
    model: "deepseek-chat",
    messages: [],
  };
  saveTasks([t]);
  return [t];
})();

export const useStore = create<AppState>((set, get) => ({
  page: "chat",
  setPage: (page) => set({ page }),

  tasks: initialTasks,
  currentTaskId: initialTasks[0]?.id ?? "",
  setCurrentTask: (id) => {
    const task = get().tasks.find((t) => t.id === id);
    set({
      currentTaskId: id,
      messages: task?.messages ?? [],
      mode: task?.mode ?? get().mode,
      subMode: task?.subMode ?? get().subMode,
      currentAgentId: task?.agentId ?? get().currentAgentId,
      model: task?.model ?? get().model,
    });
  },

  createTask: (title, mode) => {
    const t: Task = {
      id: makeId(),
      title: title || defaultTitle(),
      createdAt: nowIso(),
      updatedAt: nowIso(),
      mode: mode || get().mode,
      subMode: get().subMode,
      agentId: get().currentAgentId,
      model: get().model,
      messages: [],
    };
    const tasks = [t, ...get().tasks];
    saveTasks(tasks);
    set({
      tasks,
      currentTaskId: t.id,
      messages: [],
      mode: t.mode,
      subMode: t.subMode,
      currentAgentId: t.agentId,
      model: t.model,
    });
    return t.id;
  },

  updateTask: (id, patch) => {
    const tasks = get().tasks.map((t) =>
      t.id === id ? { ...t, ...patch, updatedAt: nowIso() } : t
    );
    saveTasks(tasks);
    set({ tasks });
  },

  deleteTask: (id) => {
    const remaining = get().tasks.filter((t) => t.id !== id);
    let nextId = get().currentTaskId;
    if (id === nextId) {
      if (remaining.length === 0) {
        // Re-create default
        const t: Task = {
          id: makeId(),
          title: defaultTitle(),
          createdAt: nowIso(),
          updatedAt: nowIso(),
          mode: "code",
          subMode: "",
          agentId: "default",
          model: "deepseek-chat",
          messages: [],
        };
        remaining.push(t);
        nextId = t.id;
      } else {
        nextId = remaining[0].id;
      }
    }
    saveTasks(remaining);
    const task = remaining.find((t) => t.id === nextId);
    set({
      tasks: remaining,
      currentTaskId: nextId,
      messages: task?.messages ?? [],
      mode: task?.mode ?? "code",
      subMode: task?.subMode ?? "",
      currentAgentId: task?.agentId ?? "default",
      model: task?.model ?? "deepseek-chat",
    });
  },

  addTaskMessage: (taskId, msg) => {
    const tasks = get().tasks.map((t) =>
      t.id === taskId
        ? {
            ...t,
            messages: [...t.messages, { ...msg, timestamp: msg.timestamp || nowIso() }],
            updatedAt: nowIso(),
            // Auto-title from first user message
            title:
              t.messages.length === 0 && msg.role === "user"
                ? msg.content.slice(0, 30) || defaultTitle()
                : t.title,
          }
        : t
    );
    saveTasks(tasks);
    if (taskId === get().currentTaskId) {
      set({ tasks, messages: tasks.find((t) => t.id === taskId)?.messages ?? [] });
    } else {
      set({ tasks });
    }
  },

  clearTaskMessages: (taskId) => {
    const tasks = get().tasks.map((t) =>
      t.id === taskId ? { ...t, messages: [], updatedAt: nowIso() } : t
    );
    saveTasks(tasks);
    if (taskId === get().currentTaskId) {
      set({ tasks, messages: [] });
    } else {
      set({ tasks });
    }
  },

  // Backward-compat helpers (operate on current task)
  messages: initialTasks[0]?.messages ?? [],
  addMessage: (msg) => {
    const tid = get().currentTaskId;
    if (tid) get().addTaskMessage(tid, msg);
  },
  setMessages: (msgs) => {
    const tid = get().currentTaskId;
    if (tid) {
      const tasks = get().tasks.map((t) =>
        t.id === tid ? { ...t, messages: msgs, updatedAt: nowIso() } : t
      );
      saveTasks(tasks);
      set({ tasks, messages: msgs });
    } else {
      set({ messages: msgs });
    }
  },

  isProcessing: false,
  setProcessing: (v) => set({ isProcessing: v }),

  mode: "code",
  setMode: (mode) => {
    set({ mode });
    const tid = get().currentTaskId;
    if (tid) get().updateTask(tid, { mode });
  },

  subMode: "",
  setSubMode: (sm) => {
    set({ subMode: sm });
    const tid = get().currentTaskId;
    if (tid) get().updateTask(tid, { subMode: sm });
  },

  skills: [],
  setSkills: (skills) => set({ skills }),

  agents: [],
  currentAgentId: "default",
  setAgents: (agents) => set({ agents }),
  setCurrentAgent: (id) => {
    set({ currentAgentId: id });
    const tid = get().currentTaskId;
    if (tid) get().updateTask(tid, { agentId: id });
  },

  pendingSkills: [],
  setPendingSkills: (skills) => set({ pendingSkills: skills }),

  models: ["deepseek-chat", "deepseek-v4-pro", "gpt-4o-mini", "gpt-4o"],
  model: initialTasks[0]?.model ?? "deepseek-chat",
  setModel: (m) => {
    set({ model: m });
    const tid = get().currentTaskId;
    if (tid) get().updateTask(tid, { model: m });
  },
  setModels: (m) => set({ models: m }),

  apiUrl: "http://127.0.0.1:8765",
  setApiUrl: (url) => set({ apiUrl: url }),

  theme: loadTheme(),
  setTheme: (theme) => {
    set({ theme });
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      /* ignore */
    }
    applyTheme(theme);
  },

  hydrate: () => {
    const stored = loadTasks();
    if (stored.length > 0) {
      set({ tasks: stored });
    }
  },
}));