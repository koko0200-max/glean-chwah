import { useState, useEffect } from "react";
import { useStore } from "../stores/useStore";
import { Plus, Trash2, Cpu, SwitchCamera } from "lucide-react";
import { Button, Input, Select, Card, Badge, EmptyState, Skeleton } from "./ui/primitives";

export default function AgentPanel() {
  const { apiUrl, agents, setAgents, currentAgentId, setCurrentAgent } = useStore();
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newModel, setNewModel] = useState("deepseek-v4-flash");

  const refresh = () => {
    fetch(`${apiUrl}/api/agents`)
      .then((r) => r.json())
      .then((d) => setAgents(d.agents || []))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { refresh(); }, []);

  const createAgent = async () => {
    if (!newName.trim()) return;
    await fetch(`${apiUrl}/api/agents`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: newName.trim(), name: newName.trim(), model: newModel }),
    });
    setNewName("");
    setShowCreate(false);
    refresh();
  };

  const deleteAgent = async (id: string) => {
    await fetch(`${apiUrl}/api/agents/${id}`, { method: "DELETE" });
    refresh();
  };

  const switchAgent = async (id: string) => {
    await fetch(`${apiUrl}/api/agents/${id}/switch`, { method: "POST" });
    setCurrentAgent(id);
  };

  return (
    <div className="flex flex-col h-full animate-fade-in">
      <div className="px-6 pt-4 pb-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
        <h1 className="text-xl font-bold text-[var(--text-primary)] flex items-center gap-2">
          <Cpu className="w-5 h-5 text-[var(--accent)]" />
          多Agent管理
        </h1>
        <Button variant="primary" magnetic onClick={() => setShowCreate(true)}>
          <Plus className="w-4 h-4" />
          新建Agent
        </Button>
      </div>

      {showCreate && (
        <div className="px-6 py-4 bg-[var(--accent-soft)] border-b border-[var(--border-subtle)]">
          <div className="flex flex-wrap gap-3">
            <Input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Agent 名称"
              className="flex-1 min-w-[160px]"
              aria-label="Agent 名称"
            />
            <Select value={newModel} onChange={(e) => setNewModel(e.target.value)} aria-label="模型">
              <option value="deepseek-v4-flash">DeepSeek Flash</option>
              <option value="deepseek-v4-pro">DeepSeek Pro</option>
              <option value="gpt-4o-mini">GPT-4o Mini</option>
            </Select>
            <Button variant="primary" onClick={createAgent}>创建</Button>
            <Button variant="ghost" onClick={() => setShowCreate(false)}>取消</Button>
          </div>
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-6">
        {loading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Card key={i} className="p-5">
                <div className="flex items-center gap-3 mb-3">
                  <Skeleton className="w-10 h-10 rounded-full" />
                  <div className="flex-1 space-y-2">
                    <Skeleton className="h-3.5 w-24" />
                    <Skeleton className="h-2.5 w-16" />
                  </div>
                </div>
                <Skeleton className="h-3 w-20" />
              </Card>
            ))}
          </div>
        ) : agents.length === 0 ? (
          <EmptyState
            icon={<Cpu className="w-12 h-12" />}
            title="暂无 Agent"
            hint="点击右上角创建第一个 Agent"
          />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {agents.map((agent, i) => {
              const active = agent.id === currentAgentId;
              return (
                <Card
                  key={agent.id}
                  hover
                  magnetic
                  className={`p-5 animate-fade-up transition-all ${
                    active ? "ring-1 ring-[var(--accent)]" : ""
                  }`}
                  style={{ animationDelay: `${i * 45}ms` }}
                >
                  <div className="flex items-start justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <div
                        className={`w-10 h-10 rounded-full flex items-center justify-center transition-colors ${
                          active ? "bg-[var(--accent-soft)]" : "bg-[var(--bg-surface)]"
                        }`}
                      >
                        <Cpu
                          className={`w-5 h-5 ${active ? "text-[var(--accent)]" : "text-[var(--text-muted)]"}`}
                        />
                      </div>
                      <div>
                        <h3 className="font-medium text-[var(--text-primary)]">{agent.name}</h3>
                        <p className="text-xs text-[var(--text-muted)]">{agent.model}</p>
                      </div>
                    </div>
                    {active && <Badge tone="brand">当前</Badge>}
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-[var(--text-muted)]">{agent.skills} 技能</span>
                    <div className="flex gap-2">
                      {!active && (
                        <Button variant="ghost" magnetic onClick={() => switchAgent(agent.id)}>
                          <SwitchCamera className="w-3 h-3" />
                          切换
                        </Button>
                      )}
                      {agent.id !== "default" && (
                        <Button variant="danger" onClick={() => deleteAgent(agent.id)}>
                          <Trash2 className="w-3 h-3" />
                          删除
                        </Button>
                      )}
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
