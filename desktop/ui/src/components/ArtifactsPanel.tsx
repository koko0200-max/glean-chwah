import { useEffect, useState } from 'react';
import { useStore } from '../stores/useStore';
import { FileText, Code, Sparkles, Loader2, Bot, Database, BarChart3, FileSearch, X } from 'lucide-react';
import { Badge, Button, EmptyState, Skeleton, Spinner } from './ui/primitives';

type ArtifactType = 'code' | 'doc' | 'image' | 'table' | 'analysis';
interface Artifact {
  id: string;
  type: ArtifactType;
  title: string;
  summary: string;
  content?: string;
  html?: string;
  time: string;
}

const TYPE_META: Record<ArtifactType, { tone: "brand" | "blue" | "green" | "amber"; iconColor: string }> = {
  code: { tone: "blue", iconColor: "text-sky-400" },
  doc: { tone: "brand", iconColor: "text-[var(--accent)]" },
  image: { tone: "brand", iconColor: "text-[var(--accent)]" },
  table: { tone: "green", iconColor: "text-emerald-400" },
  analysis: { tone: "amber", iconColor: "text-amber-400" },
};

export default function ArtifactsPanel({ onClose }: { onClose?: () => void }) {
  const { apiUrl } = useStore();
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedArtifact, setSelectedArtifact] = useState<Artifact | null>(null);
  const [pendingSkills, setPendingSkills] = useState<any[]>([]);

  useEffect(() => { loadData(); }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const tracesRes = await fetch(`${apiUrl}/api/learning/traces?limit=10`);
      const tracesData = await tracesRes.json();
      const arts: Artifact[] = (tracesData.traces || []).map((t: any, i: number) => {
        let type: ArtifactType = 'code';
        const q = (t.query || '').toLowerCase();
        if (q.includes('图表') || q.includes('chart') || q.includes('图')) type = 'analysis';
        else if (q.includes('sql') || q.includes('代码') || q.includes('code')) type = 'code';
        else if (q.includes('文档') || q.includes('doc') || q.includes('报告')) type = 'doc';
        else if (q.includes('表') || q.includes('table') || q.includes('数据')) type = 'table';
        return {
          id: `trace-${i}`,
          type,
          title: (t.query || '').slice(0, 50),
          summary: t.success ? '✅ 执行成功' : '❌ 执行失败',
          content: t.result || t.error || '',
          time: t.time || '刚刚',
        };
      });
      setArtifacts(arts);
    } catch { setArtifacts([]); }

    try {
      const res = await fetch(`${apiUrl}/api/learning/pending`);
      const d = await res.json();
      setPendingSkills(d.pending || []);
    } catch { /* noop */ }

    setLoading(false);
  };

  const getIcon = (type: string) => {
    switch (type) {
      case 'code': return <Code className="w-4 h-4" />;
      case 'doc': return <FileText className="w-4 h-4" />;
      case 'image': return <FileSearch className="w-4 h-4" />;
      case 'table': return <Database className="w-4 h-4" />;
      case 'analysis': return <BarChart3 className="w-4 h-4" />;
      default: return <FileText className="w-4 h-4" />;
    }
  };

  return (
    <div className="flex flex-col h-full animate-fade-in">
      <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border-subtle)]">
        <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-[var(--accent)]" />
          产物面板
        </h3>
        {onClose && (
          <Button variant="ghost" onClick={onClose} aria-label="关闭面板">
            <X className="w-4 h-4" />
          </Button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2" aria-live="polite">
        {pendingSkills.length > 0 && (
          <div className="mb-3">
            <h4 className="text-xs font-medium text-amber-400 mb-2 flex items-center gap-1">
              <Bot className="w-3 h-3" />
              待确认技能 ({pendingSkills.length})
            </h4>
            {pendingSkills.map((ps, i) => (
              <div key={i} className="bg-amber-500/10 border border-amber-500/20 rounded-lg p-2 mb-1.5">
                <div className="text-xs font-medium text-amber-300">{ps.name}</div>
                <div className="text-xs text-amber-400/80 truncate">{ps.description}</div>
              </div>
            ))}
          </div>
        )}

        {loading ? (
          <div className="space-y-2 py-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="flex items-start gap-3 p-2.5 rounded-lg">
                <Skeleton className="w-4 h-4 rounded" />
                <div className="flex-1 space-y-1.5">
                  <Skeleton className="h-3 w-3/4" />
                  <Skeleton className="h-2.5 w-1/2" />
                </div>
              </div>
            ))}
          </div>
        ) : artifacts.length === 0 ? (
          <EmptyState title="暂无产物记录" hint="发起对话后将在此显示执行记录" />
        ) : (
          <>
            <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2 uppercase tracking-wider">
              执行记录
            </h4>
            {artifacts.map(a => {
              const meta = TYPE_META[a.type] || TYPE_META.code;
              const selected = selectedArtifact?.id === a.id;
              return (
                <div
                  key={a.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => setSelectedArtifact(selected ? null : a)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      setSelectedArtifact(selected ? null : a);
                    }
                  }}
                  className={`flex items-start gap-3 p-2.5 rounded-lg cursor-pointer transition-colors border ${
                    selected
                      ? "border-[var(--accent)] bg-[var(--bg-surface)]"
                      : "border-transparent hover:bg-[var(--bg-surface)] hover:border-[var(--border-subtle)]"
                  }`}
                >
                  <div className={`mt-0.5 ${meta.iconColor}`}>{getIcon(a.type)}</div>
                  <div className="flex-1 min-w-0">
                    <div className="text-sm text-[var(--text-primary)] truncate">{a.title}</div>
                    <div className="text-xs text-[var(--text-muted)] mt-0.5">{a.summary}</div>
                    <div className="text-xs text-[var(--text-muted)] mt-0.5 opacity-70">{a.time}</div>
                  </div>
                  <Badge tone={meta.tone}>{a.type}</Badge>
                </div>
              );
            })}
          </>
        )}
      </div>

      {selectedArtifact && (
        <div className="border-t border-[var(--border-subtle)] max-h-[300px] overflow-auto p-3 bg-[var(--bg-surface-strong)]">
          <div className="flex justify-between items-center mb-2">
            <span className="text-[13px] font-semibold text-[var(--text-primary)] truncate">{selectedArtifact.title}</span>
            <Button variant="ghost" onClick={() => setSelectedArtifact(null)} aria-label="关闭预览">
              <X className="w-3 h-3" />
            </Button>
          </div>
          {selectedArtifact.html ? (
            <iframe
              srcDoc={selectedArtifact.html}
              className="w-full h-[200px] border border-[var(--border-subtle)] rounded"
              title="artifact-preview"
            />
          ) : selectedArtifact.content ? (
            <pre className="whitespace-pre-wrap text-[11px] leading-relaxed max-h-[200px] overflow-auto text-[var(--text-secondary)]">
              {selectedArtifact.content.slice(0, 2000)}
            </pre>
          ) : (
            <div className="text-xs text-[var(--text-muted)]">无详细内容</div>
          )}
        </div>
      )}

      <div className="px-4 py-3 border-t border-[var(--border-subtle)]">
        <div className="flex gap-2">
          <Button variant="ghost" className="flex-1" magnetic onClick={loadData}>
            <Loader2 className="w-3 h-3" /> 刷新
          </Button>
          <Button variant="ghost" className="flex-1" magnetic onClick={() => setSelectedArtifact(null)}>
            <X className="w-3 h-3" /> 关闭
          </Button>
        </div>
      </div>
    </div>
  );
}
