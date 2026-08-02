import { useEffect, useState } from 'react';
import { useStore } from '../stores/useStore';
import AgentActivity from './AgentActivity';
import {
  FileText,
  Code2,
  BarChart3,
  Layers,
  MessageSquare,
  Cpu,
  Package,
  BookOpen,
  Sparkles,
  ArrowRight,
} from 'lucide-react';
import { useI18n } from '../i18n';

const API_BASE = 'http://127.0.0.1:8765';

interface SystemStatus {
  agents: number;
  skills: number;
  kbs: number;
  kb_chunks: number;
  learning_pending: number;
  memory_entries: number;
}

export default function Dashboard() {
  const { createTask, setPage, tasks } = useStore();
  const { t: tt, lang } = useI18n();
  const [status, setStatus] = useState<SystemStatus>({
    agents: 0, skills: 0, kbs: 0, kb_chunks: 0,
    learning_pending: 0, memory_entries: 0,
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [agentsRes, skillsRes, kbsRes, learningRes, memoryRes] = await Promise.allSettled([
          fetch(`${API_BASE}/api/agents`),
          fetch(`${API_BASE}/api/skills`),
          fetch(`${API_BASE}/api/rag/kbs`),
          fetch(`${API_BASE}/api/learning/pending`),
          fetch(`${API_BASE}/api/memory/stats`),
        ]);

        const agents = agentsRes.status === 'fulfilled' ? (await agentsRes.value.json()).agents?.length || 0 : 0;
        const skills = skillsRes.status === 'fulfilled' ? (await skillsRes.value.json()).skills?.length || 0 : 0;
        let kbs = 0, kb_chunks = 0;
        if (kbsRes.status === 'fulfilled') {
          const kbsData = await kbsRes.value.json();
          kbs = kbsData.kbs?.length || 0;
          kb_chunks = kbsData.kbs?.reduce((sum: number, kb: { chunk_count: number }) => sum + (kb.chunk_count || 0), 0) || 0;
        }
        const learning_pending = learningRes.status === 'fulfilled' ? (await learningRes.value.json()).pending?.length || 0 : 0;
        const memory_entries = memoryRes.status === 'fulfilled' ? (await memoryRes.value.json()).total || 0 : 0;

        setStatus({ agents, skills, kbs, kb_chunks, learning_pending, memory_entries });
      } catch (e) {
        console.error('Dashboard fetch error:', e);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
    const interval = setInterval(fetchData, 15000);
    return () => clearInterval(interval);
  }, []);

  // Quick scenarios — fills query and routes to chat
  const quickScenarios = [
    {
      category: '代码开发',
      icon: Code2,
      color: 'from-blue-500 to-indigo-600',
      prompts: [
        '写一个 Python 快速排序函数并附单元测试',
        '解释这段代码的复杂度：...',
        '帮我重构这个函数，提取公共逻辑',
      ],
    },
    {
      category: '日常办公',
      icon: FileText,
      color: 'from-emerald-500 to-teal-600',
      prompts: [
        '帮我起草一份项目周报',
        '总结这份会议记录的关键决策',
        '把这些数据整理成表格',
      ],
    },
    {
      category: '设计创意',
      icon: Sparkles,
      color: 'from-pink-500 to-rose-600',
      prompts: [
        '为新产品起 5 个名字',
        '写一段产品宣传文案',
        '帮我设计一个活动海报的文案',
      ],
    },
    {
      category: '数据分析',
      icon: BarChart3,
      color: 'from-amber-500 to-orange-600',
      prompts: [
        '分析这组销售数据的趋势',
        '基于历史数据预测下月销量',
        '找出异常值并解释原因',
      ],
    },
  ];

  const launchScenario = (prompt: string) => {
    createTask(prompt.slice(0, 30));
    setPage('chat');
  };

  return (
    <div className="flex-1 overflow-y-auto" style={{ background: "var(--bg-app)" }}>
      <div className="max-w-6xl mx-auto px-8 py-6">
        {/* Hero greeting */}
        <div className="mb-8">
          <h1 className="text-2xl font-bold mb-1" style={{ color: "var(--text-primary)" }}>
            hey! <span style={{ color: "var(--accent)" }}>我是拾遗，GleanChwah。</span>愿化作你拾起青花碎影的手，替你采撷流年遗落的吉光片羽.
          </h1>
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            {lang === 'en' ? 'Universal AI Agent framework · Data analysis + Multi-agent + Self-evolving' : '通用 AI Agent 框架 · 数据分析 + 多 Agent 协作 + 自进化学习'}
          </p>
        </div>

        {/* System stats — slim row */}
        <div className="grid grid-cols-6 gap-3 mb-8">
          <StatPill icon={<Cpu className="w-4 h-4" />} label="Agents" value={status.agents} />
          <StatPill icon={<Package className="w-4 h-4" />} label="技能" value={status.skills} />
          <StatPill icon={<BookOpen className="w-4 h-4" />} label="知识库" value={status.kbs} />
          <StatPill icon={<Layers className="w-4 h-4" />} label="知识块" value={status.kb_chunks} />
          <StatPill icon={<Sparkles className="w-4 h-4" />} label="待进化" value={status.learning_pending} />
          <StatPill icon={<span className="text-xs">⚡</span>} label="状态" value="运行中" />
        </div>

        {/* Quick scenarios — WorkBuddy style cards */}
        <div className="mb-8">
          <h2 className="text-base font-semibold mb-3 flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Sparkles className="w-4 h-4" style={{ color: "var(--accent)" }} />
            快捷场景
            <span className="text-xs font-normal ml-1" style={{ color: "var(--text-muted)" }}>点击卡片快速开始</span>
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {quickScenarios.map((sc) => {
              const Icon = sc.icon;
              return (
                <div
                  key={sc.category}
                  className="rounded-xl p-4 transition-all duration-200 magnetic"
                  style={{ background: "var(--bg-surface-strong)", border: "1px solid var(--border-subtle)" }}
                >
                  <div className={`w-10 h-10 rounded-lg bg-gradient-to-br ${sc.color} flex items-center justify-center mb-3`}>
                    <Icon className="w-5 h-5 text-white" />
                  </div>
                  <h3 className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>{sc.category}</h3>
                  <div className="space-y-1.5">
                    {sc.prompts.map((p, i) => (
                      <button
                        key={i}
                        onClick={() => launchScenario(p)}
                        className="w-full text-left text-xs px-2 py-1.5 rounded transition-colors flex items-center justify-between group"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        <span className="truncate">{p}</span>
                        <ArrowRight className="w-3 h-3 opacity-0 group-hover:opacity-100 shrink-0" />
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Recent tasks */}
        <div className="mb-8">
          <h2 className="text-base font-semibold mb-3 flex items-center justify-between" style={{ color: "var(--text-primary)" }}>
            <div className="flex items-center gap-2">
              <MessageSquare className="w-4 h-4" style={{ color: "var(--accent)" }} />
              最近任务
              <span className="text-xs font-normal ml-1" style={{ color: "var(--text-muted)" }}>{tasks.length} 条</span>
            </div>
            <button
              onClick={() => {
                createTask();
                setPage('chat');
              }}
              className="text-xs hover:underline"
              style={{ color: "var(--accent)" }}
            >
              + 新建对话
            </button>
          </h2>
          {tasks.length === 0 ? (
            <div className="rounded-xl p-8 text-center text-sm" style={{ background: "var(--bg-surface-strong)", border: "1px dashed var(--border-medium)", color: "var(--text-muted)" }}>
              暂无任务，点击上方快捷场景或新建对话开始
            </div>
          ) : (
            <div className="grid grid-cols-3 gap-3">
              {tasks.slice(0, 6).map((task) => (
                <div
                  key={task.id}
                  onClick={() => {
                    useStore.getState().setCurrentTask(task.id);
                    setPage('chat');
                  }}
                  className="rounded-xl p-4 cursor-pointer transition-all duration-200 magnetic"
                  style={{ background: "var(--bg-surface-strong)", border: "1px solid var(--border-subtle)" }}
                >
                  <div className="flex items-start justify-between mb-2">
                    <span className="text-xs px-2 py-0.5 rounded-full bg-[var(--accent-soft)] text-[var(--accent)]">
                      {task.mode === 'code' ? '代码' : task.mode === 'office' ? '办公' : '创意'}
                    </span>
                    <span className="text-[10px] text-[var(--text-muted)]">
                      {relativeTime(task.updatedAt)}
                    </span>
                  </div>
                  <div className="text-sm font-medium text-[var(--text-primary)] truncate mb-1" title={task.title}>
                    {task.title}
                  </div>
                  <div className="text-xs text-[var(--text-secondary)]">
                    {task.messages.length} 条消息 · 模型 {task.model}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent activity feed */}
        <div>
          <h2 className="text-base font-semibold mb-3 flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <span style={{ color: "var(--accent)" }}>📋</span>
            Agent 活动时间线
          </h2>
          <div className="rounded-xl p-4 max-h-[320px] overflow-auto" style={{ background: "var(--bg-surface-strong)", border: "1px solid var(--border-subtle)" }}>
            <AgentActivity />
          </div>
        </div>
      </div>
    </div>
  );
}

function StatPill({ icon, label, value }: { icon: React.ReactNode; label: string; value: number | string }) {
  return (
    <div className="rounded-lg px-3 py-2 flex items-center gap-2" style={{ background: "var(--bg-surface-strong)", border: "1px solid var(--border-subtle)" }}>
      <div style={{ color: "var(--accent)" }}>{icon}</div>
      <div className="flex-1 min-w-0">
        <div className="text-[10px] uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>{label}</div>
        <div className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>{value}</div>
      </div>
    </div>
  );
}

function relativeTime(iso: string): string {
  const t = new Date(iso).getTime();
  const diff = Date.now() - t;
  const min = Math.floor(diff / 60000);
  if (min < 1) return '刚刚';
  if (min < 60) return `${min} 分钟前`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr} 小时前`;
  const day = Math.floor(hr / 24);
  if (day < 7) return `${day} 天前`;
  const d = new Date(iso);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}