import { useState, useEffect, useCallback } from "react";
import { Database, Plus, Search, Trash2, FileText, AlertCircle, X } from "lucide-react";
import { Card, SectionTitle, Input, Textarea, Button, Select, Badge, EmptyState } from "./ui/primitives";

interface KnowledgeBase {
  name: string;
  description: string;
  chunk_count: number;
  created_at: string;
}

interface SearchResult {
  text: string;
  score: number;
  metadata: Record<string, unknown>;
}

interface SearchResponse {
  query: string;
  results: SearchResult[];
  total_time_ms: number;
  method: string;
}

const API_BASE = "http://127.0.0.1:8765";

export default function KnowledgeBaseManager() {
  const [kbs, setKbs] = useState<KnowledgeBase[]>([]);
  const [activeKb, setActiveKb] = useState<string>("default");
  const [newKbName, setNewKbName] = useState("");
  const [newKbDesc, setNewKbDesc] = useState("");
  const [addText, setAddText] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [searchMs, setSearchMs] = useState(0);
  const [searchMethod, setSearchMethod] = useState("");
  const [error, setError] = useState("");

  const loadKbs = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/rag/kbs`);
      const data = await res.json();
      setKbs(data.kbs || []);
      if (data.kbs?.length > 0 && !data.kbs.find((k: KnowledgeBase) => k.name === activeKb)) {
        setActiveKb(data.kbs[0].name);
      }
    } catch (e: unknown) {
      setError(`加载知识库失败: ${e instanceof Error ? e.message : String(e)}`);
    }
  }, [activeKb]);

  useEffect(() => {
    loadKbs();
  }, [loadKbs]);

  const createKb = async () => {
    if (!newKbName.trim()) return;
    try {
      await fetch(`${API_BASE}/api/rag/kbs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: newKbName, description: newKbDesc }),
      });
      setNewKbName("");
      setNewKbDesc("");
      await loadKbs();
    } catch (e: unknown) {
      setError(`创建失败: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const deleteKb = async (name: string) => {
    try {
      await fetch(`${API_BASE}/api/rag/kbs/${encodeURIComponent(name)}`, { method: "DELETE" });
      if (activeKb === name) setActiveKb("");
      await loadKbs();
    } catch (e: unknown) {
      setError(`删除失败: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const addDocument = async () => {
    if (!addText.trim()) return;
    try {
      await fetch(`${API_BASE}/api/rag/add`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: addText, kb_name: activeKb }),
      });
      setAddText("");
      await loadKbs();
    } catch (e: unknown) {
      setError(`添加失败: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const search = async () => {
    if (!searchQuery.trim()) return;
    try {
      const res = await fetch(`${API_BASE}/api/rag/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: searchQuery, kb_name: activeKb, top_k: 5 }),
      });
      const data: SearchResponse = await res.json();
      setResults(data.results || []);
      setSearchMs(data.total_time_ms);
      setSearchMethod(data.method);
    } catch (e: unknown) {
      setError(`检索失败: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="max-w-5xl mx-auto px-8 py-6 animate-fade-in">
        <SectionTitle icon={<Database className="w-4 h-4 text-[var(--accent)]" />}>
          知识库管理
          {kbs.length > 0 && <Badge tone="gray">{kbs.length} 个</Badge>}
        </SectionTitle>

        {error && (
          <div
            role="alert"
            className="glass-strong rounded-xl p-3 mb-4 flex items-center gap-2 text-red-400 text-sm border border-red-500/20"
          >
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span className="flex-1">{error}</span>
            <button onClick={() => setError("")} className="p-1 rounded hover:bg-[var(--accent-soft)]" aria-label="关闭">
              <X className="w-3 h-3" />
            </button>
          </div>
        )}

        {/* Create KB */}
        <Card className="mb-6">
          <SectionTitle>新建知识库</SectionTitle>
          <div className="flex flex-wrap items-center gap-2">
            <Input
              value={newKbName}
              onChange={(e) => setNewKbName(e.target.value)}
              placeholder="知识库名称"
              className="max-w-xs"
            />
            <Input
              value={newKbDesc}
              onChange={(e) => setNewKbDesc(e.target.value)}
              placeholder="描述（可选）"
              className="max-w-sm"
            />
            <Button onClick={createKb} magnetic>
              <Plus className="w-4 h-4" />
              创建
            </Button>
          </div>
        </Card>

        {/* Selector */}
        <div className="flex items-center gap-2 mb-6 flex-wrap">
          <span className="text-sm text-[var(--text-secondary)]">当前知识库</span>
          <Select value={activeKb} onChange={(e) => { setActiveKb(e.target.value); setResults([]); }}>
            {kbs.map((kb) => (
              <option key={kb.name} value={kb.name}>
                {kb.name} ({kb.chunk_count} chunks)
              </option>
            ))}
          </Select>
          {activeKb && (
            <Button variant="danger" onClick={() => deleteKb(activeKb)}>
              <Trash2 className="w-4 h-4" />
              删除
            </Button>
          )}
        </div>

        {/* Add text */}
        {activeKb && (
          <Card className="mb-6">
            <SectionTitle>添加文本</SectionTitle>
            <div className="flex items-end gap-2">
              <Textarea
                value={addText}
                onChange={(e) => setAddText(e.target.value)}
                placeholder="输入文档内容..."
                className="flex-1"
              />
              <Button onClick={addDocument} magnetic>
                <Plus className="w-4 h-4" />
                添加
              </Button>
            </div>
          </Card>
        )}

        {/* Search */}
        {activeKb && (
          <Card className="mb-6">
            <SectionTitle icon={<Search className="w-4 h-4 text-[var(--accent)]" />}>检索</SectionTitle>
            <div className="flex gap-2">
              <Input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && search()}
                placeholder="输入查询..."
                className="flex-1"
              />
              <Button onClick={search} magnetic>
                <Search className="w-4 h-4" />
                搜索
              </Button>
            </div>
            {results.length > 0 && (
              <div className="mt-3 text-xs text-[var(--text-muted)]">
                {searchMethod} 搜索 · {searchMs.toFixed(0)}ms · {results.length} 条结果
              </div>
            )}
            <div className="space-y-2 mt-2">
              {results.map((r, i) => (
                <div
                  key={i}
                  className="rounded-xl p-3 bg-[var(--bg-surface-strong)] border border-[var(--border-subtle)]"
                >
                  <div className="text-xs font-semibold text-[var(--accent)]">[{i + 1}] 相关度: {r.score.toFixed(2)}</div>
                  <div className="mt-1 text-sm text-[var(--text-primary)] leading-relaxed">{String(r.text)}</div>
                  {Boolean(r.metadata?.file_name) && (
                    <div className="text-[11px] text-[var(--text-muted)] mt-1">
                      <FileText className="w-3 h-3 inline mr-1" />
                      {String(r.metadata.file_name ?? "")}
                      {r.metadata.doc_type ? ` · ${String(r.metadata.doc_type)}` : ""}
                      {r.metadata.pages ? ` · ${String(r.metadata.pages)}页` : ""}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </Card>
        )}

        {/* List */}
        <SectionTitle>所有知识库</SectionTitle>
        {kbs.length === 0 ? (
          <EmptyState icon={<Database className="w-8 h-8" />} title="暂无知识库" hint="在上方新建一个开始" />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {kbs.map((kb) => (
              <button
                key={kb.name}
                onClick={() => { setActiveKb(kb.name); setResults([]); }}
                className={`text-left rounded-2xl p-4 transition-all duration-200 border ${
                  activeKb === kb.name
                    ? "glass-strong border-[var(--accent)] shadow-glow"
                    : "glass border-[var(--border-subtle)] hover:border-[var(--accent)]/50"
                }`}
              >
                <div className="font-semibold text-[var(--text-primary)]">{kb.name}</div>
                <div className="text-xs text-[var(--text-muted)] mt-1">
                  {kb.chunk_count} 块 · {kb.description}
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
