/**
 * useStore smoke tests — the store is the single source of truth for the
 * desktop UI (tasks, messages, skills, theme).  These tests pin down the
 * core state transitions so future refactors can't silently break them.
 */
import { beforeEach, describe, expect, it } from "vitest";
import { useStore } from "./useStore";

const initial = useStore.getState();

describe("useStore", () => {
  beforeEach(() => {
    useStore.setState(initial, true);
  });

  it("starts on the chat page with at least one task", () => {
    const s = useStore.getState();
    expect(s.page).toBe("chat");
    expect(s.tasks.length).toBeGreaterThanOrEqual(1);
    expect(s.currentTaskId).toBe(s.tasks[0]?.id);
  });

  it("createTask prepends a new task and makes it current", () => {
    const before = useStore.getState().tasks.length;
    const id = useStore.getState().createTask("测试任务", "office");
    const s = useStore.getState();
    expect(s.tasks.length).toBe(before + 1);
    expect(s.tasks[0].id).toBe(id);
    expect(s.tasks[0].title).toBe("测试任务");
    expect(s.tasks[0].mode).toBe("office");
    expect(s.currentTaskId).toBe(id);
    expect(s.messages).toEqual([]);
  });

  it("addTaskMessage appends to the task and mirrors messages", () => {
    const id = useStore.getState().createTask("msg-task");
    useStore.getState().addTaskMessage(id, {
      role: "user",
      content: "hello",
      timestamp: new Date(0),
    });
    const s = useStore.getState();
    const task = s.tasks.find((t) => t.id === id);
    expect(task?.messages.length).toBe(1);
    expect(task?.messages[0].content).toBe("hello");
    expect(s.messages.length).toBe(1);
  });

  it("clearTaskMessages empties only the target task", () => {
    const id = useStore.getState().createTask("clear-task");
    useStore.getState().addTaskMessage(id, {
      role: "user",
      content: "x",
      timestamp: new Date(0),
    });
    useStore.getState().clearTaskMessages(id);
    const task = useStore.getState().tasks.find((t) => t.id === id);
    expect(task?.messages).toEqual([]);
  });

  it("deleteTask removes the task and falls back to a valid current id", () => {
    const id = useStore.getState().createTask("del-task");
    useStore.getState().deleteTask(id);
    const s = useStore.getState();
    expect(s.tasks.find((t) => t.id === id)).toBeUndefined();
    if (s.tasks.length > 0) {
      expect(s.tasks.some((t) => t.id === s.currentTaskId)).toBe(true);
    }
  });

  it("setPage / setMode / setTheme update their slices", () => {
    useStore.getState().setPage("skills");
    useStore.getState().setMode("creative");
    useStore.getState().setTheme("dark");
    const s = useStore.getState();
    expect(s.page).toBe("skills");
    expect(s.mode).toBe("creative");
    expect(s.theme).toBe("dark");
  });

  it("setCurrentTask restores the task's messages and mode", () => {
    const s0 = useStore.getState();
    const a = s0.createTask("A", "code");
    useStore.getState().addTaskMessage(a, {
      role: "user",
      content: "from A",
      timestamp: new Date(0),
    });
    const b = useStore.getState().createTask("B", "creative");
    // switch back to A
    useStore.getState().setCurrentTask(a);
    const s = useStore.getState();
    expect(s.currentTaskId).toBe(a);
    expect(s.mode).toBe("code");
    expect(s.messages.length).toBe(1);
    expect(s.messages[0].content).toBe("from A");
    // B remains intact
    expect(s.tasks.find((t) => t.id === b)?.mode).toBe("creative");
  });
});
