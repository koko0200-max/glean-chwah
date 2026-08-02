import { useEffect, useState } from "react";
import { FixedSizeList } from "react-window";
import { useStore } from "../stores/useStore";
import {
  Search, Package, Check, Loader2, Star, Plug, Zap, Trash2, Download, ExternalLink,
} from "lucide-react";
import {
  Button, Input, Badge, EmptyState, Skeleton, Spinner,
} from "./ui/primitives";
import { useElementSize } from "./ui/useElementSize";

const CATEGORIES = [
  { id: "", label: "全部" },
  { id: "dev", label: "开发" },
  { id: "data", label: "数据" },
  { id: "doc", label: "文档" },
  { id: "system", label: "系统" },
  { id: "security", label: "安全" },
  { id: "productivity", label: "效率" },
  { id: "general", label: "通用" },
];

const SKILL_ROW_H = 96;
const SKILL_COLS = 2;

export default function SkillsStore() {
  const { apiUrl, skills, setSkills } = useStore();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [loading, setLoading] = useState(true);
  const [kits, setKits] = useState<any[]>([]);
  const [plugins, setPlugins] = useState<any[]>([]);
  const [tab, setTab] = useState<"skills" | "plugins">("skills");
  const [pluginTab, setPluginTab] = useState<"installed" | "market">("installed");
  const [availablePlugins, setAvailablePlugins] = useState<any[]>([]);
  const [installQuery, setInstallQuery] = useState("");
  const [installing, setInstalling] = useState(false);

  const [gridRef, gridSize] = useElementSize<HTMLDivElement>();

  useEffect(() => {
    fetch(`${apiUrl}/api/skills`)
      .then((r) => r.json())
      .then((d) => setSkills(d.skills || []))
      .catch(() => {})
      .finally(() => setLoading(false));

    fetch(`${apiUrl}/api/kits`)
      .then((r) => r.json())
      .then((d) => setKits(d.kits || []))
      .catch(() => {});

    fetch(`${apiUrl}/api/plugins`)
      .then((r) => r.json())
      .then((d) => setPlugins(d.plugins || []))
      .catch(() => {});
  }, []);

  const handleLoadPlugin = async (name: string) => {
    await fetch(`${apiUrl}/api/plugins/${name}/load`, { method: "POST" });
    const r = await fetch(`${apiUrl}/api/plugins`);
    const d = await r.json();
    setPlugins(d.plugins || []);
  };

  const handleActivatePlugin = async (name: string) => {
    await fetch(`${apiUrl}/api/plugins/${name}/activate`, { method: "POST" });
    const r = await fetch(`${apiUrl}/api/plugins`);
    const d = await r.json();
    setPlugins(d.plugins || []);
  };

  const handleDeactivatePlugin = async (name: string) => {
    await fetch(`${apiUrl}/api/plugins/${name}/deactivate`, { method: "POST" });
    const r = await fetch(`${apiUrl}/api/plugins`);
    const d = await r.json();
    setPlugins(d.plugins || []);
  };

  const handleUninstallPlugin = async (name: string) => {
    if (!confirm(`确定卸载插件 ${name}？`)) return;
    await fetch(`${apiUrl}/api/plugins/${name}`, { method: "DELETE" });
    const r = await fetch(`${apiUrl}/api/plugins`);
    const d = await r.json();
    setPlugins(d.plugins || []);
  };

  const fetchMarket = async (q = installQuery) => {
    const r = await fetch(`${apiUrl}/api/plugins/available?query=${encodeURIComponent(q)}`);
    const d = await r.json();
    setAvailablePlugins(d.plugins || []);
  };

  const installPip = async (source: string) => {
    setInstalling(true);
    try {
      await fetch(`${apiUrl}/api/plugins/install`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source }),
      });
      const r = await fetch(`${apiUrl}/api/plugins`);
      const d = await r.json();
      setPlugins(d.plugins || []);
    } finally {
      setInstalling(false);
    }
  };

  const filtered = skills.filter((s) => {
    if (category && s.category !== category) return false;
    if (search && !s.name.toLowerCase().includes(search.toLowerCase()) && !s.description.toLowerCase().includes(search.toLowerCase())) return false;
    return true;
  });

  const categoryCount = (cat: string) => skills.filter((s) => !cat || s.category === cat).length;
  const rows = Math.ceil(filtered.length / SKILL_COLS);

  return (
    <div className="flex flex-col h-full animate-fade-in">
      <div className="px-6 pt-4 pb-3 border-b border-[var(--border-subtle)]">
        <h1 className="text-xl font-bold text-[var(--text-primary)] flex items-center gap-2">
          <Package className="w-5 h-5 text-[var(--accent)]" />
          技能商店
        </h1>
        <p className="text-sm text-[var(--text-muted)] mt-1">
          {skills.length} 内置技能 · {kits.length} 专家套件 · {plugins.length} 插件
        </p>

        <div className="flex gap-2 mt-3">
          <Button
            variant={tab === "skills" ? "soft" : "ghost"}
            onClick={() => setTab("skills")}
          >
            <Package className="w-3.5 h-3.5" />
            技能 &amp; 套件
          </Button>
          <Button
            variant={tab === "plugins" ? "soft" : "ghost"}
            onClick={() => setTab("plugins")}
          >
            <Plug className="w-3.5 h-3.5" />
            插件管理
          </Button>
        </div>
      </div>

      {tab === "skills" ? (
        <>
          <div className="px-6 py-3 border-b border-[var(--border-subtle)]">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--text-muted)]" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="搜索技能..."
                className="pl-9"
                aria-label="搜索技能"
              />
            </div>
          </div>

          <div className="flex gap-1 px-6 py-2 overflow-x-auto border-b border-[var(--border-subtle)]">
            {CATEGORIES.map((cat) => (
              <button
                key={cat.id}
                onClick={() => setCategory(cat.id)}
                className={`shrink-0 px-3 py-1.5 rounded-full text-xs font-medium transition-colors ${
                  category === cat.id
                    ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "text-[var(--text-muted)] hover:bg-[var(--bg-surface)]"
                }`}
              >
                {cat.label} ({categoryCount(cat.id)})
              </button>
            ))}
          </div>

          {/* Expert Kits strip (bounded) */}
          {kits.length > 0 && (
            <div className="border-b border-[var(--border-subtle)] px-6 py-3">
              <h3 className="text-xs font-medium text-[var(--text-secondary)] mb-2 flex items-center gap-2">
                <Star className="w-3.5 h-3.5 text-amber-400" />
                专家套件
              </h3>
              <div className="flex gap-2 overflow-x-auto">
                {kits.map((kit) => (
                  <div
                    key={kit.name}
                    className="shrink-0 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-lg px-3 py-2 hover:border-[var(--accent)] cursor-pointer transition-colors"
                  >
                    <div className="text-xs font-medium text-[var(--text-primary)]">{kit.name}</div>
                    <div className="text-xs text-[var(--text-muted)] mt-0.5">{kit.skills.length} 技能</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div ref={gridRef} className="flex-1 min-h-0">
            {loading ? (
              <div className="grid grid-cols-2 gap-3 p-6">
                {Array.from({ length: 6 }).map((_, i) => (
                  <div key={i} className="border border-[var(--border-subtle)] rounded-xl p-4">
                    <div className="flex items-start justify-between mb-2">
                      <Skeleton className="h-3.5 w-24" />
                      <Skeleton className="h-4 w-12 rounded-full" />
                    </div>
                    <Skeleton className="h-2.5 w-full mb-2" />
                    <Skeleton className="h-2.5 w-16" />
                  </div>
                ))}
              </div>
            ) : filtered.length === 0 ? (
              <EmptyState
                icon={<Package className="w-12 h-12" />}
                title="未找到技能"
                hint="试试调整搜索关键词或分类筛选"
              />
            ) : gridSize.width > 0 ? (
              <FixedSizeList
                height={gridSize.height}
                width={gridSize.width}
                itemCount={rows}
                itemSize={SKILL_ROW_H}
                itemData={{ items: filtered, cols: SKILL_COLS }}
              >
                {SkillRow}
              </FixedSizeList>
            ) : null}
          </div>
        </>
      ) : (
        /* Plugin Manager */
        <PluginManager
          plugins={plugins}
          pluginTab={pluginTab}
          setPluginTab={setPluginTab}
          availablePlugins={availablePlugins}
          installQuery={installQuery}
          setInstallQuery={setInstallQuery}
          installing={installing}
          onTabMarket={() => { setPluginTab("market"); fetchMarket(); }}
          onFetchMarket={fetchMarket}
          onLoad={handleLoadPlugin}
          onActivate={handleActivatePlugin}
          onDeactivate={handleDeactivatePlugin}
          onUninstall={handleUninstallPlugin}
          onInstallPip={installPip}
        />
      )}
    </div>
  );
}

function SkillRow({ index, style, data }: any) {
  const { items, cols } = data;
  const start = index * cols;
  const rowItems = items.slice(start, start + cols);
  return (
    <div style={style} className="flex gap-3 px-6">
      {rowItems.map((skill: any) => (
        <div
          key={skill.name}
          className="flex-1 border border-[var(--border-subtle)] rounded-xl p-4 bg-[var(--bg-surface)] hover:border-[var(--accent)] hover:shadow-glass transition-all"
        >
          <div className="flex items-start justify-between mb-2">
            <h3 className="font-medium text-sm text-[var(--text-primary)] truncate">{skill.name}</h3>
            <Badge tone={skill.state === "active" ? "green" : "gray"}>
              {skill.state}
            </Badge>
          </div>
          <p className="text-xs text-[var(--text-muted)] line-clamp-2 mb-2">{skill.description}</p>
          <span className="text-xs text-[var(--text-muted)]">{skill.category}</span>
        </div>
      ))}
      {rowItems.length < cols && <div className="flex-1" />}
    </div>
  );
}

function PluginManager({
  plugins, pluginTab, setPluginTab, availablePlugins, installQuery, setInstallQuery,
  installing, onTabMarket, onFetchMarket, onLoad, onActivate, onDeactivate, onUninstall, onInstallPip,
}: any) {
  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      <div className="flex gap-2 px-6 pt-3 pb-2 border-b border-[var(--border-subtle)]">
        <Button variant={pluginTab === "installed" ? "soft" : "ghost"} onClick={() => setPluginTab("installed")}>
          <Plug className="w-3.5 h-3.5" />
          已安装 ({plugins.length})
        </Button>
        <Button variant={pluginTab === "market" ? "soft" : "ghost"} onClick={onTabMarket}>
          <Download className="w-3.5 h-3.5" />
          安装新插件
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        {pluginTab === "installed" ? (
          plugins.length === 0 ? (
            <EmptyState
              icon={<Plug className="w-12 h-12" />}
              title="暂无插件"
              hint="在「安装新插件」标签页搜索并安装，或手动放到 ~/.gleanchwah/plugins/"
            />
          ) : (
            <div className="space-y-3">
              {plugins.map((p: any) => (
                <div key={p.name} className="border border-[var(--border-subtle)] rounded-xl p-4 bg-[var(--bg-surface)]">
                  <div className="flex items-start justify-between">
                    <div>
                      <h4 className="font-medium text-sm text-[var(--text-primary)]">
                        {p.name}
                        <span className="ml-2 text-xs text-[var(--text-muted)]">v{p.version}</span>
                      </h4>
                      <p className="text-xs text-[var(--text-muted)] mt-1">{p.description}</p>
                      {p.skills && p.skills.length > 0 && (
                        <div className="flex flex-wrap gap-2 mt-2">
                          {p.skills.map((s: string) => (
                            <Badge key={s} tone="brand">{s}</Badge>
                          ))}
                        </div>
                      )}
                    </div>
                    <PluginStateBadge state={p.state} />
                  </div>
                  <div className="flex flex-wrap gap-2 mt-3 border-t border-[var(--border-subtle)] pt-3">
                    {p.state === "discovered" && (
                      <Button variant="soft" magnetic onClick={() => onLoad(p.name)}>
                        <Zap className="w-3 h-3" />加载
                      </Button>
                    )}
                    {p.state === "loaded" && (
                      <Button variant="soft" magnetic onClick={() => onActivate(p.name)}>
                        <Check className="w-3 h-3" />激活
                      </Button>
                    )}
                    {p.state === "activated" && (
                      <Button variant="soft" magnetic onClick={() => onDeactivate(p.name)}>停用</Button>
                    )}
                    <Button variant="danger" onClick={() => onUninstall(p.name)}>
                      <Trash2 className="w-3 h-3" />卸载
                    </Button>
                  </div>
                  {p.error && (
                    <div role="alert" className="mt-2 text-xs text-red-400 bg-red-500/10 rounded-md p-2">
                      ⚠️ {p.error}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )
        ) : (
          <div>
            <div className="flex gap-2 mb-4">
              <Input
                value={installQuery}
                onChange={(e) => setInstallQuery(e.target.value)}
                placeholder="搜索插件..."
                className="flex-1"
                onKeyDown={async (e) => { if (e.key === "Enter") onFetchMarket(); }}
                aria-label="搜索插件"
              />
              <Button variant="primary" magnetic onClick={() => onFetchMarket()} disabled={installing}>
                <Search className="w-3.5 h-3.5" />搜索
              </Button>
            </div>

            {availablePlugins.length === 0 ? (
              <EmptyState
                icon={<Download className="w-12 h-12" />}
                title="搜索可用的 GleanChwah 插件"
                hint='支持关键词搜索，例如 "web"、"search"'
              />
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {availablePlugins.map((pkg: any) => (
                  <div key={pkg.name} className="border border-[var(--border-subtle)] rounded-xl p-4 bg-[var(--bg-surface)] hover:border-[var(--accent)] transition-all">
                    <div className="flex items-start justify-between mb-2">
                      <h3 className="font-medium text-sm text-[var(--text-primary)]">{pkg.name}</h3>
                      <span className="text-xs text-[var(--text-muted)]">{pkg.version}</span>
                    </div>
                    {pkg.summary && (
                      <p className="text-xs text-[var(--text-muted)] line-clamp-2 mb-3">{pkg.summary}</p>
                    )}
                    <Button
                      variant="soft"
                      magnetic
                      disabled={installing}
                      className="w-full"
                      onClick={() => onInstallPip(`pip:${pkg.name}`)}
                    >
                      {installing ? <Spinner className="w-3 h-3" /> : <Download className="w-3 h-3" />}
                      {installing ? "安装中..." : "安装"}
                    </Button>
                  </div>
                ))}
              </div>
            )}

            <div className="mt-6 border-t border-[var(--border-subtle)] pt-4">
              <p className="text-xs text-[var(--text-muted)] mb-2">或通过 PyPI 包名安装:</p>
              <div className="flex gap-2">
                <Input
                  placeholder="gleanchwah-plugin-xxx"
                  className="flex-1 font-mono text-xs"
                  id="custom-pip-input"
                  aria-label="PyPI 包名"
                />
                <Button
                  variant="primary"
                  magnetic
                  disabled={installing}
                  onClick={() => {
                    const input = document.getElementById("custom-pip-input") as HTMLInputElement;
                    if (input?.value) onInstallPip(`pip:${input.value}`);
                  }}
                >
                  {installing ? <Spinner className="w-3 h-3" /> : null}
                  {installing ? "安装中..." : "安装"}
                </Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function PluginStateBadge({ state }: { state: string }) {
  const tone =
    state === "activated" ? "green" :
    state === "loaded" ? "blue" :
    state === "error" ? "red" : "gray";
  return <Badge tone={tone}>{state}</Badge>;
}
