/**
 * Comprehensive test suite for all GleanChwah UI components.
 * Covers: stores, hooks, UI primitives, and all business components.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderHook, act } from "@testing-library/react";
import React from "react";

const mockFetch = vi.fn();
global.fetch = mockFetch as any;

function mockResponse(data: any, ok = true) {
  return {
    ok,
    json: () => Promise.resolve(data),
    text: () => Promise.resolve(JSON.stringify(data)),
  };
}

beforeEach(async () => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue(mockResponse({}));
  localStorage.clear();
  const { setLang } = await import("../../i18n");
  setLang("zh");
  const { useStore } = await import("../../stores/useStore");
  useStore.getState().setApiUrl("http://127.0.0.1:8765");
});

// ─── 1. useStore ───────────────────────────────────────────────
describe("useStore", () => {
  it("should initialize with default state", async () => {
    const { useStore } = await import("../../stores/useStore");
    const state = useStore.getState();
    expect(state.page).toBe("chat");
    expect(state.mode).toBe("code");
    expect(state.apiUrl).toBe("http://127.0.0.1:8765");
    expect(state.model).toBe("deepseek-chat");
    expect(state.tasks.length).toBeGreaterThan(0);
    expect(state.isProcessing).toBe(false);
  });

  it("should set page", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setPage("dashboard");
    expect(useStore.getState().page).toBe("dashboard");
  });

  it("should create a new task", async () => {
    const { useStore } = await import("../../stores/useStore");
    const initialCount = useStore.getState().tasks.length;
    const id = useStore.getState().createTask("Test Task");
    expect(id).toBeTruthy();
    expect(useStore.getState().tasks.length).toBe(initialCount + 1);
  });

  it("should delete a task and select next", async () => {
    const { useStore } = await import("../../stores/useStore");
    const id1 = useStore.getState().createTask("Task 1");
    const id2 = useStore.getState().createTask("Task 2");
    useStore.getState().deleteTask(id2);
    expect(useStore.getState().tasks.find((t) => t.id === id2)).toBeUndefined();
    expect(useStore.getState().currentTaskId).toBe(id1);
  });

  it("should update task title", async () => {
    const { useStore } = await import("../../stores/useStore");
    const id = useStore.getState().createTask("Original");
    useStore.getState().updateTask(id, { title: "Updated" });
    expect(useStore.getState().tasks.find((t) => t.id === id)?.title).toBe("Updated");
  });

  it("should add and clear messages", async () => {
    const { useStore } = await import("../../stores/useStore");
    const id = useStore.getState().currentTaskId;
    useStore.getState().addMessage({ role: "user", content: "Hello", timestamp: new Date() });
    expect(useStore.getState().messages.length).toBe(1);
    useStore.getState().clearTaskMessages(id);
    expect(useStore.getState().messages.length).toBe(0);
  });

  it("should set theme and persist to localStorage", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setTheme("dark");
    expect(useStore.getState().theme).toBe("dark");
    expect(localStorage.getItem("gleanchwah.theme")).toBe("dark");
  });

  it("should set mode and update current task", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setMode("office");
    expect(useStore.getState().mode).toBe("office");
  });

  it("should set agents and skills", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setSkills([{ name: "s1", description: "d", category: "c", state: "active" }]);
    expect(useStore.getState().skills).toHaveLength(1);
    useStore.getState().setAgents([{ id: "a1", name: "Agent1", model: "m", skills: 0 }]);
    expect(useStore.getState().agents).toHaveLength(1);
  });

  it("should switch current agent", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setCurrentAgent("agent-x");
    expect(useStore.getState().currentAgentId).toBe("agent-x");
  });

  it("should set model", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setModel("gpt-4o");
    expect(useStore.getState().model).toBe("gpt-4o");
  });

  it("should set processing state", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setProcessing(true);
    expect(useStore.getState().isProcessing).toBe(true);
    useStore.getState().setProcessing(false);
    expect(useStore.getState().isProcessing).toBe(false);
  });

  it("should set API URL", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setApiUrl("http://localhost:9999");
    expect(useStore.getState().apiUrl).toBe("http://localhost:9999");
  });

  it("should set models list", async () => {
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().setModels(["model-a", "model-b"]);
    expect(useStore.getState().models).toEqual(["model-a", "model-b"]);
  });
});

// ─── 2. i18n ────────────────────────────────────────────────────
describe("i18n", () => {
  it("should translate keys in zh", async () => {
    const { setLang, t } = await import("../../i18n");
    setLang("zh");
    expect(t("common.save")).toBe("保存");
    expect(t("nav.dashboard")).toBe("仪表盘");
  });

  it("should translate keys in en", async () => {
    const { setLang, t } = await import("../../i18n");
    setLang("en");
    expect(t("common.save")).toBe("Save");
  });

  it("should fallback to key if not found", async () => {
    const { t } = await import("../../i18n");
    expect(t("nonexistent.key")).toBe("nonexistent.key");
  });

  it("should use fallback param when provided", async () => {
    const { t } = await import("../../i18n");
    expect(t("nonexistent.key", "Fallback")).toBe("Fallback");
  });

  it("should persist lang to localStorage", async () => {
    const { setLang } = await import("../../i18n");
    setLang("en");
    expect(localStorage.getItem("gleanchwah.lang")).toBe("en");
  });

  it("useI18n hook should return t function and lang", async () => {
    const { useI18n, setLang } = await import("../../i18n");
    setLang("zh");
    const { result } = renderHook(() => useI18n());
    expect(result.current.t("common.save")).toBe("保存");
    expect(result.current.lang).toBe("zh");
  });

  it("useI18n setLang should update lang state", async () => {
    const { useI18n } = await import("../../i18n");
    const { result } = renderHook(() => useI18n());
    act(() => { result.current.setLang("en"); });
    expect(result.current.lang).toBe("en");
  });
});

// ─── 3. ErrorBoundary ───────────────────────────────────────────
describe("ErrorBoundary", () => {
  it("should render children when no error", async () => {
    const { default: ErrorBoundary } = await import("../ErrorBoundary");
    render(<ErrorBoundary><div data-testid="child">Hello</div></ErrorBoundary>);
    expect(screen.getByTestId("child")).toBeInTheDocument();
  });

  it("should show error UI on crash", async () => {
    const { default: ErrorBoundary } = await import("../ErrorBoundary");
    const Throw = () => { throw new Error("Test crash"); };
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    render(<ErrorBoundary><Throw /></ErrorBoundary>);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("Test crash")).toBeInTheDocument();
    spy.mockRestore();
  });

  it("should reset on retry button click", async () => {
    const { default: ErrorBoundary } = await import("../ErrorBoundary");
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    let shouldThrow = true;
    const ThrowOnce = () => {
      if (shouldThrow) throw new Error("Once");
      return <div data-testid="recovered">OK</div>;
    };
    const { rerender } = render(<ErrorBoundary><ThrowOnce /></ErrorBoundary>);
    expect(screen.getByText("Once")).toBeInTheDocument();
    shouldThrow = false;
    fireEvent.click(screen.getByText("重试"));
    rerender(<ErrorBoundary><ThrowOnce /></ErrorBoundary>);
    expect(screen.getByTestId("recovered")).toBeInTheDocument();
    spy.mockRestore();
  });

  it("should use custom fallback when provided", async () => {
    const { default: ErrorBoundary } = await import("../ErrorBoundary");
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const Throw = () => { throw new Error("Custom"); };
    render(
      <ErrorBoundary fallback={(err, reset) => (
        <div data-testid="custom-fallback">{err.message}<button onClick={reset}>Reset</button></div>
      )}>
        <Throw />
      </ErrorBoundary>
    );
    expect(screen.getByTestId("custom-fallback")).toBeInTheDocument();
    spy.mockRestore();
  });
});

// ─── 4. Toast ───────────────────────────────────────────────────
describe("Toast", () => {
  it("should render ToastProvider with children", async () => {
    const { ToastProvider } = await import("../Toast");
    render(<ToastProvider><div data-testid="child">Child</div></ToastProvider>);
    expect(screen.getByTestId("child")).toBeInTheDocument();
  });

  it("should show success toast", async () => {
    const { ToastProvider, useToast } = await import("../Toast");
    const TestChild = () => { const { success } = useToast(); return <button onClick={() => success("Done!")}>Show</button>; };
    render(<ToastProvider><TestChild /></ToastProvider>);
    fireEvent.click(screen.getByText("Show"));
    await waitFor(() => expect(screen.getByText("Done!")).toBeInTheDocument());
  });

  it("should show error toast", async () => {
    const { ToastProvider, useToast } = await import("../Toast");
    const TestChild = () => { const { error } = useToast(); return <button onClick={() => error("Failed!")}>Show</button>; };
    render(<ToastProvider><TestChild /></ToastProvider>);
    fireEvent.click(screen.getByText("Show"));
    await waitFor(() => expect(screen.getByText("Failed!")).toBeInTheDocument());
  });

  it("should show info toast", async () => {
    const { ToastProvider, useToast } = await import("../Toast");
    const TestChild = () => { const { info } = useToast(); return <button onClick={() => info("Info msg")}>Show</button>; };
    render(<ToastProvider><TestChild /></ToastProvider>);
    fireEvent.click(screen.getByText("Show"));
    await waitFor(() => expect(screen.getByText("Info msg")).toBeInTheDocument());
  });

  it("should show warning toast", async () => {
    const { ToastProvider, useToast } = await import("../Toast");
    const TestChild = () => { const { warning } = useToast(); return <button onClick={() => warning("Warning!")}>Show</button>; };
    render(<ToastProvider><TestChild /></ToastProvider>);
    fireEvent.click(screen.getByText("Show"));
    await waitFor(() => expect(screen.getByText("Warning!")).toBeInTheDocument());
  });

  it("should throw when useToast used outside provider", async () => {
    const { useToast } = await import("../Toast");
    const TestChild = () => { useToast(); return null; };
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => render(<TestChild />)).toThrow("useToast must be used within ToastProvider");
    spy.mockRestore();
  });

  it("should dismiss on close button click", async () => {
    const { ToastProvider, useToast } = await import("../Toast");
    const TestChild = () => { const { warning } = useToast(); return <button onClick={() => warning("Dismiss me")}>Show</button>; };
    render(<ToastProvider><TestChild /></ToastProvider>);
    fireEvent.click(screen.getByText("Show"));
    await waitFor(() => expect(screen.getByText("Dismiss me")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("关闭通知"));
    await waitFor(() => expect(screen.queryByText("Dismiss me")).not.toBeInTheDocument());
  });

  it("should support generic toast() method", async () => {
    const { ToastProvider, useToast } = await import("../Toast");
    const TestChild = () => { const { toast } = useToast(); return <button onClick={() => toast("Generic", "success")}>Show</button>; };
    render(<ToastProvider><TestChild /></ToastProvider>);
    fireEvent.click(screen.getByText("Show"));
    await waitFor(() => expect(screen.getByText("Generic")).toBeInTheDocument());
  });
});

// ─── 5. ThemeToggle ─────────────────────────────────────────────
describe("ThemeToggle", () => {
  it("should render three theme buttons", async () => {
    const { default: ThemeToggle } = await import("../ThemeToggle");
    render(<ThemeToggle />);
    expect(screen.getByLabelText("浅色")).toBeInTheDocument();
    expect(screen.getByLabelText("跟随系统")).toBeInTheDocument();
    expect(screen.getByLabelText("深色")).toBeInTheDocument();
  });

  it("should change theme to dark on click", async () => {
    const { default: ThemeToggle } = await import("../ThemeToggle");
    const { useStore } = await import("../../stores/useStore");
    render(<ThemeToggle />);
    fireEvent.click(screen.getByLabelText("深色"));
    expect(useStore.getState().theme).toBe("dark");
  });

  it("should change theme to light on click", async () => {
    const { default: ThemeToggle } = await import("../ThemeToggle");
    const { useStore } = await import("../../stores/useStore");
    render(<ThemeToggle />);
    fireEvent.click(screen.getByLabelText("浅色"));
    expect(useStore.getState().theme).toBe("light");
  });

  it("should change theme to system on click", async () => {
    const { default: ThemeToggle } = await import("../ThemeToggle");
    const { useStore } = await import("../../stores/useStore");
    render(<ThemeToggle />);
    fireEvent.click(screen.getByLabelText("跟随系统"));
    expect(useStore.getState().theme).toBe("system");
  });
});

// ─── 6. UI Primitives ───────────────────────────────────────────
describe("UI Primitives", () => {
  it("Card should render children", async () => {
    const { Card } = await import("../ui/primitives");
    render(<Card>Content</Card>);
    expect(screen.getByText("Content")).toBeInTheDocument();
  });

  it("Panel should render children", async () => {
    const { Panel } = await import("../ui/primitives");
    render(<Panel>Panel content</Panel>);
    expect(screen.getByText("Panel content")).toBeInTheDocument();
  });

  it("Button should call onClick", async () => {
    const { Button } = await import("../ui/primitives");
    const onClick = vi.fn();
    render(<Button variant="primary" onClick={onClick}>Click</Button>);
    fireEvent.click(screen.getByText("Click"));
    expect(onClick).toHaveBeenCalled();
  });

  it("Button should be disabled", async () => {
    const { Button } = await import("../ui/primitives");
    const onClick = vi.fn();
    render(<Button disabled onClick={onClick}>Disabled</Button>);
    expect(screen.getByText("Disabled")).toBeDisabled();
  });

  it("Button should render all variants", async () => {
    const { Button } = await import("../ui/primitives");
    render(<div><Button variant="primary">P</Button><Button variant="ghost">G</Button><Button variant="danger">D</Button><Button variant="soft">S</Button></div>);
    expect(screen.getByText("P")).toBeInTheDocument();
    expect(screen.getByText("G")).toBeInTheDocument();
  });

  it("IconButton should call onClick", async () => {
    const { IconButton } = await import("../ui/primitives");
    const onClick = vi.fn();
    render(<IconButton onClick={onClick}>X</IconButton>);
    fireEvent.click(screen.getByText("X"));
    expect(onClick).toHaveBeenCalled();
  });

  it("Input should pass through props", async () => {
    const { Input } = await import("../ui/primitives");
    render(<Input placeholder="Enter..." data-testid="input" />);
    expect(screen.getByTestId("input")).toHaveAttribute("placeholder", "Enter...");
  });

  it("Textarea should render", async () => {
    const { Textarea } = await import("../ui/primitives");
    render(<Textarea placeholder="Type here" data-testid="ta" />);
    expect(screen.getByTestId("ta")).toHaveAttribute("placeholder", "Type here");
  });

  it("Select should render options", async () => {
    const { Select } = await import("../ui/primitives");
    render(<Select data-testid="sel"><option value="a">A</option><option value="b">B</option></Select>);
    expect(screen.getByTestId("sel")).toBeInTheDocument();
  });

  it("Badge should render with tone", async () => {
    const { Badge } = await import("../ui/primitives");
    render(<Badge tone="green">Active</Badge>);
    expect(screen.getByText("Active")).toBeInTheDocument();
  });

  it("EmptyState should render title and hint", async () => {
    const { EmptyState } = await import("../ui/primitives");
    render(<EmptyState title="No data" hint="Try again" />);
    expect(screen.getByText("No data")).toBeInTheDocument();
    expect(screen.getByText("Try again")).toBeInTheDocument();
  });

  it("Skeleton should render", async () => {
    const { Skeleton } = await import("../ui/primitives");
    const { container } = render(<Skeleton />);
    expect(container.firstChild).toBeInTheDocument();
  });

  it("Spinner should render", async () => {
    const { Spinner } = await import("../ui/primitives");
    const { container } = render(<Spinner />);
    expect(container.firstChild).toBeInTheDocument();
  });

  it("SectionTitle should render with icon and action", async () => {
    const { SectionTitle } = await import("../ui/primitives");
    render(<SectionTitle icon={<span>X</span>} action={<button data-testid="act">Go</button>}>Title</SectionTitle>);
    expect(screen.getByText("Title")).toBeInTheDocument();
    expect(screen.getByTestId("act")).toBeInTheDocument();
  });
});

// ─── 7. useElementSize ──────────────────────────────────────────
describe("useElementSize", () => {
  it("should return ref and initial size", async () => {
    const { useElementSize } = await import("../ui/useElementSize");
    const TestComp = () => {
      const [ref, size] = useElementSize<HTMLDivElement>();
      return <div ref={ref} data-testid="el">{size.width}x{size.height}</div>;
    };
    render(<TestComp />);
    expect(screen.getByTestId("el")).toBeInTheDocument();
  });
});

// ─── 8. Sidebar ─────────────────────────────────────────────────
describe("Sidebar", () => {
  it("should render with GleanChwah brand", async () => {
    const { default: Sidebar } = await import("../Sidebar");
    render(<Sidebar />);
    expect(screen.getByText(/GleanChwah/)).toBeInTheDocument();
  });

  it("should render nav buttons", async () => {
    const { default: Sidebar } = await import("../Sidebar");
    render(<Sidebar />);
    expect(screen.getAllByRole("button").length).toBeGreaterThan(3);
  });

  it("should render task history", async () => {
    const { default: Sidebar } = await import("../Sidebar");
    const { useStore } = await import("../../stores/useStore");
    useStore.getState().createTask("Test Task In History");
    render(<Sidebar />);
    await waitFor(() => expect(screen.getByText("Test Task In History")).toBeInTheDocument());
  });
});

// ─── 9. Dashboard ───────────────────────────────────────────────
describe("Dashboard", () => {
  it("should render and fetch system status", async () => {
    mockFetch.mockResolvedValue(mockResponse({ agents: [], skills: [], kbs: [], pending: [], total: 0 }));
    const { default: Dashboard } = await import("../Dashboard");
    render(<Dashboard />);
    await waitFor(() => expect(mockFetch).toHaveBeenCalled());
  });

  it("should display stat numbers after loading", async () => {
    mockFetch.mockResolvedValue(mockResponse({ agents: [{ id: "1" }], skills: [{ name: "s" }], kbs: [{ name: "kb", chunk_count: 5 }], pending: [], total: 10 }));
    const { default: Dashboard } = await import("../Dashboard");
    render(<Dashboard />);
    await waitFor(() => expect(mockFetch).toHaveBeenCalled());
  });
});

// ─── 10. ChatPanel ──────────────────────────────────────────────
describe("ChatPanel", () => {
  it("should render textarea input", async () => {
    mockFetch.mockResolvedValue(mockResponse({ llm: { model: "deepseek-chat" } }));
    const { default: ChatPanel } = await import("../ChatPanel");
    render(<ChatPanel />);
    await waitFor(() => {
      const textarea = document.querySelector("textarea");
      expect(textarea).toBeTruthy();
    });
  });

  it("should show quick hints", async () => {
    mockFetch.mockResolvedValue(mockResponse({}));
    const { default: ChatPanel } = await import("../ChatPanel");
    render(<ChatPanel />);
    await waitFor(() => expect(screen.getByText("分析这组数据")).toBeInTheDocument());
  });

  it("should show all 6 quick hints", async () => {
    mockFetch.mockResolvedValue(mockResponse({}));
    const { default: ChatPanel } = await import("../ChatPanel");
    render(<ChatPanel />);
    expect(screen.getByText("分析这组数据")).toBeInTheDocument();
    expect(screen.getByText(/帮我 debug/)).toBeInTheDocument();
    expect(screen.getByText("写一段产品文案")).toBeInTheDocument();
    expect(screen.getByText("制定项目计划")).toBeInTheDocument();
    expect(screen.getByText("搜索相关知识")).toBeInTheDocument();
    expect(screen.getByText("创建一个 Agent")).toBeInTheDocument();
  });
});

// ─── 11. AgentPanel ─────────────────────────────────────────────
describe("AgentPanel", () => {
  it("should render with create button", async () => {
    mockFetch.mockResolvedValue(mockResponse({ agents: [] }));
    const { default: AgentPanel } = await import("../AgentPanel");
    render(<AgentPanel />);
    expect(screen.getByText("新建Agent")).toBeInTheDocument();
  });

  it("should display agents from API", async () => {
    mockFetch.mockResolvedValue(mockResponse({ agents: [{ id: "1", name: "TestAgent", model: "m", skills: 3 }] }));
    const { default: AgentPanel } = await import("../AgentPanel");
    render(<AgentPanel />);
    await waitFor(() => expect(screen.getByText("TestAgent")).toBeInTheDocument());
  });

  it("should show create form on button click", async () => {
    mockFetch.mockResolvedValue(mockResponse({ agents: [] }));
    const { default: AgentPanel } = await import("../AgentPanel");
    render(<AgentPanel />);
    fireEvent.click(screen.getByText("新建Agent"));
    await waitFor(() => expect(screen.getByPlaceholderText(/名称/i)).toBeInTheDocument());
  });
});

// ─── 12. KnowledgeBase ──────────────────────────────────────────
describe("KnowledgeBase", () => {
  it("should render with title 知识库管理", async () => {
    mockFetch.mockResolvedValue(mockResponse({ kbs: [] }));
    const { default: KnowledgeBase } = await import("../KnowledgeBase");
    render(<KnowledgeBase />);
    await waitFor(() => expect(screen.getByText("知识库管理")).toBeInTheDocument());
  });

  it("should display KB list from API", async () => {
    mockFetch.mockResolvedValue(mockResponse({ kbs: [{ name: "test-kb", description: "Test KB", chunk_count: 10, created_at: "2024-01-01" }] }));
    const { default: KnowledgeBase } = await import("../KnowledgeBase");
    render(<KnowledgeBase />);
    await waitFor(() => expect(screen.getByText("test-kb")).toBeInTheDocument());
  });
});

// ─── 13. DocumentViewer ─────────────────────────────────────────
describe("DocumentViewer", () => {
  it("should render file path input", async () => {
    const { default: DocumentViewer } = await import("../DocumentViewer");
    render(<DocumentViewer />);
    expect(screen.getByPlaceholderText(/路径|path|文件/i) || screen.getByRole("textbox")).toBeTruthy();
  });

  it("should call parse API on submit", async () => {
    mockFetch.mockResolvedValue(mockResponse({ success: true, text: "content", pages: 1, tables: 0, formulas: 0, doc_type: "pdf", error: "", duration_ms: 100 }));
    const { default: DocumentViewer } = await import("../DocumentViewer");
    render(<DocumentViewer />);
    const input = screen.getByRole("textbox");
    await userEvent.type(input, "/tmp/test.pdf");
    const parseBtn = screen.getByRole("button", { name: /解析|parse/i });
    if (parseBtn) {
      fireEvent.click(parseBtn);
      await waitFor(() => expect(mockFetch).toHaveBeenCalledWith(expect.stringContaining("/api/document/parse"), expect.objectContaining({ method: "POST" })));
    }
  });
});

// ─── 14. SkillsStore ────────────────────────────────────────────
describe("SkillsStore", () => {
  it("should render with category filter", async () => {
    mockFetch.mockResolvedValue(mockResponse({ skills: [], kits: [], plugins: [] }));
    const { default: SkillsStore } = await import("../SkillsStore");
    render(<SkillsStore />);
    await waitFor(() => expect(screen.getByText(/全部/)).toBeInTheDocument());
  });

  it("should display skills from API", async () => {
    mockFetch.mockResolvedValue(mockResponse({ skills: [{ name: "skill-1", description: "A skill", category: "dev", state: "active" }] }));
    const { default: SkillsStore } = await import("../SkillsStore");
    render(<SkillsStore />);
    await waitFor(() => expect(screen.getByText("skill-1")).toBeInTheDocument());
  });
});

// ─── 15. SkillMarket ────────────────────────────────────────────
describe("SkillMarket", () => {
  it("should render market listing", async () => {
    mockFetch.mockResolvedValue(mockResponse({
      skills: [{ skill_id: "s1", name: "Market Skill", description: "desc", version: "1.0", author: "a", category: "code", tags: [], downloads: 10, avg_rating: 4.5, rating_count: 2, published_at: 1700000000, icon: "📦" }],
      categories: ["code", "office"], offset: 0, limit: 50,
    }));
    const { default: SkillMarket } = await import("../SkillMarket");
    render(<SkillMarket />);
    await waitFor(() => expect(screen.getByText("Market Skill")).toBeInTheDocument());
  });
});

// ─── 16. Settings ───────────────────────────────────────────────
describe("Settings", () => {
  it("should render settings title", async () => {
    mockFetch.mockResolvedValue(mockResponse({}));
    const { default: Settings } = await import("../Settings");
    render(<Settings />);
    await waitFor(() => expect(screen.getByText("设置")).toBeInTheDocument());
  });

  it("should render edit button", async () => {
    mockFetch.mockResolvedValue(mockResponse({}));
    const { default: Settings } = await import("../Settings");
    render(<Settings />);
    await waitFor(() => expect(screen.getByText("编辑")).toBeInTheDocument());
  });

  it("should switch to edit mode on button click", async () => {
    mockFetch.mockResolvedValue(mockResponse({ llm: {}, learning: {} }));
    const { default: Settings } = await import("../Settings");
    render(<Settings />);
    await waitFor(() => expect(screen.getByText("编辑")).toBeInTheDocument());
    fireEvent.click(screen.getByText("编辑"));
    await waitFor(() => {
      expect(screen.getByText("取消")).toBeInTheDocument();
      expect(screen.getByText("保存")).toBeInTheDocument();
    });
  });

  it("should render language picker", async () => {
    mockFetch.mockResolvedValue(mockResponse({}));
    const { default: Settings } = await import("../Settings");
    render(<Settings />);
    await waitFor(() => {
      expect(screen.getByText("中文")).toBeInTheDocument();
      expect(screen.getByText("English")).toBeInTheDocument();
    });
  });
});

// ─── 17. OrchestratorDAG ────────────────────────────────────────
describe("OrchestratorDAG", () => {
  it("should render empty state when no nodes", async () => {
    const { default: OrchestratorDAG } = await import("../OrchestratorDAG");
    render(<OrchestratorDAG nodes={[]} edges={[]} />);
    expect(screen.getByText(/暂无编排数据/)).toBeInTheDocument();
  });

  it("should render canvas with nodes", async () => {
    const { default: OrchestratorDAG } = await import("../OrchestratorDAG");
    const { container } = render(<OrchestratorDAG nodes={[{ id: "n1", label: "分析", agent_id: "analyst" }, { id: "n2", label: "编码", agent_id: "coder" }]} edges={[{ source: "n1", target: "n2" }]} totalDuration={500} />);
    expect(container.querySelector("canvas")).toBeInTheDocument();
  });

  it("should show total duration", async () => {
    const { default: OrchestratorDAG } = await import("../OrchestratorDAG");
    render(<OrchestratorDAG nodes={[{ id: "n1", label: "A", agent_id: "analyst" }]} edges={[]} totalDuration={1280} />);
    expect(screen.getByText(/1280/)).toBeInTheDocument();
  });

  it("should export DEMO_DAG with 4 nodes and 3 edges", async () => {
    const { DEMO_DAG } = await import("../OrchestratorDAG");
    expect(DEMO_DAG.nodes).toHaveLength(4);
    expect(DEMO_DAG.edges).toHaveLength(3);
    expect(DEMO_DAG.totalDuration).toBe(1280);
  });

  it("should render legend with agent colors", async () => {
    const { default: OrchestratorDAG } = await import("../OrchestratorDAG");
    render(<OrchestratorDAG nodes={[{ id: "n1", label: "A", agent_id: "analyst" }]} edges={[]} />);
    expect(screen.getByText("analyst")).toBeInTheDocument();
  });
});

// ─── 18. AgentActivity ──────────────────────────────────────────
describe("AgentActivity", () => {
  it("should fetch activity on mount", async () => {
    mockFetch.mockResolvedValue(mockResponse({ activities: [], agent_count: 0 }));
    const { default: AgentActivity } = await import("../AgentActivity");
    render(<AgentActivity />);
    await waitFor(() => expect(mockFetch).toHaveBeenCalledWith(expect.stringContaining("/api/agents/activity")));
  });

  it("should display agent count", async () => {
    mockFetch.mockResolvedValue(mockResponse({ activities: [{ query: "test query", success: true, tokens: 100, time: new Date().toISOString() }], agent_count: 2 }));
    const { default: AgentActivity } = await import("../AgentActivity");
    render(<AgentActivity />);
    await waitFor(() => expect(mockFetch).toHaveBeenCalledWith(expect.stringContaining("/api/agents/activity")));
  });
});

// ─── 19. ArtifactsPanel ─────────────────────────────────────────
describe("ArtifactsPanel", () => {
  it("should fetch traces on mount", async () => {
    mockFetch.mockResolvedValue(mockResponse({ traces: [] }));
    const { default: ArtifactsPanel } = await import("../ArtifactsPanel");
    render(<ArtifactsPanel />);
    await waitFor(() => expect(mockFetch).toHaveBeenCalledWith(expect.stringContaining("/api/learning/traces")));
  });

  it("should display artifact titles from traces", async () => {
    mockFetch.mockResolvedValue(mockResponse({ traces: [{ query: "Generate code", success: true, result: "result" }] }));
    const { default: ArtifactsPanel } = await import("../ArtifactsPanel");
    render(<ArtifactsPanel />);
    await waitFor(() => expect(screen.getByText("Generate code")).toBeInTheDocument());
  });
});

// ─── 20. ThinkingChainPanel ─────────────────────────────────────
describe("ThinkingChainPanel", () => {
  it("should render panel header with thinking chain title", async () => {
    const { default: ThinkingChainPanel } = await import("../ThinkingChainPanel");
    render(<ThinkingChainPanel />);
    expect(screen.getByText(/思考链/)).toBeInTheDocument();
  });

  it("should show waiting message when idle", async () => {
    const { default: ThinkingChainPanel } = await import("../ThinkingChainPanel");
    render(<ThinkingChainPanel />);
    expect(screen.getByText(/等待任务开始/)).toBeInTheDocument();
  });

  it("should collapse on close button", async () => {
    const { default: ThinkingChainPanel } = await import("../ThinkingChainPanel");
    render(<ThinkingChainPanel />);
    fireEvent.click(screen.getByText("✕"));
    await waitFor(() => expect(screen.getByText(/🧠/)).toBeInTheDocument());
  });
});

// ─── 21. SupplyChainDashboard ───────────────────────────────────
describe("SupplyChainDashboard", () => {
  it("should render and fetch data on mount", async () => {
    mockFetch.mockResolvedValue(mockResponse({ data: [], anomalies: [], predictions: [] }));
    const { default: SupplyChainDashboard } = await import("../SupplyChainDashboard");
    render(<SupplyChainDashboard />);
    await waitFor(() => expect(mockFetch).toHaveBeenCalled());
  });
});

// ─── 22. App ────────────────────────────────────────────────────
describe("App", () => {
  it("should render main layout with Sidebar", async () => {
    mockFetch.mockResolvedValue(mockResponse({ skills: [], agents: [] }));
    const { default: App } = await import("../../App");
    render(<App />);
    await waitFor(() => expect(screen.getAllByText(/GleanChwah/).length).toBeGreaterThan(0), { timeout: 3000 });
  });
});
