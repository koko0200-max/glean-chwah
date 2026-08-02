import { useEffect, useState } from 'react';
import { FixedSizeList } from 'react-window';
import { useStore } from '../stores/useStore';
import { Activity, Zap, Clock, CheckCircle, XCircle, Bot, RefreshCw } from 'lucide-react';
import { Button, EmptyState, Skeleton } from './ui/primitives';
import { useElementSize } from './ui/useElementSize';

interface ActivityItem {
  query: string;
  success: boolean;
  tokens: number;
  time: string;
  error?: string;
}

const ROW_H = 76;

export default function AgentActivity() {
  const { apiUrl } = useStore();
  const [activities, setActivities] = useState<ActivityItem[]>([]);
  const [agentCount, setAgentCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [listRef, listSize] = useElementSize<HTMLDivElement>();

  const fetchActivity = () => {
    fetch(`${apiUrl}/api/agents/activity`)
      .then(r => r.json())
      .then(d => {
        setActivities(d.activities || []);
        setAgentCount(d.agent_count || 0);
        setError('');
      })
      .catch(() => { setError('无法连接后端服务'); })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchActivity();
    const interval = setInterval(fetchActivity, 10000);
    return () => clearInterval(interval);
  }, [apiUrl]);

  const formatTime = (iso: string) => {
    try {
      const d = new Date(iso);
      const now = new Date();
      const diffMin = Math.floor((now.getTime() - d.getTime()) / 60000);
      if (diffMin < 1) return '刚刚';
      if (diffMin < 60) return `${diffMin} 分钟前`;
      const diffH = Math.floor(diffMin / 60);
      if (diffH < 24) return `${diffH} 小时前`;
      return d.toLocaleDateString('zh-CN');
    } catch {
      return iso;
    }
  };

  return (
    <div className="flex flex-col h-full animate-fade-in">
      <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border-subtle)]">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-[var(--accent)]" />
          <span className="text-sm font-medium text-[var(--text-primary)]">Agent 活动</span>
          {agentCount > 0 && <span className="text-xs text-[var(--text-muted)]">· {agentCount} 个 Agent</span>}
        </div>
        <Button variant="ghost" magnetic onClick={fetchActivity} aria-label="刷新">
          <RefreshCw className="w-3.5 h-3.5" />
        </Button>
      </div>

      <div ref={listRef} className="flex-1 min-h-0">
        {loading ? (
          <div className="p-3 space-y-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="flex items-start gap-2 p-2 rounded-lg">
                <Skeleton className="w-4 h-4 rounded-full mt-0.5" />
                <div className="flex-1 space-y-1.5">
                  <Skeleton className="h-3 w-2/3" />
                  <Skeleton className="h-2.5 w-20" />
                </div>
              </div>
            ))}
          </div>
        ) : error && activities.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-[var(--text-muted)]">
            <XCircle className="w-8 h-8 mb-2 opacity-50" />
            <p className="text-sm">{error}</p>
            <Button variant="soft" magnetic className="mt-3" onClick={fetchActivity}>重试</Button>
          </div>
        ) : activities.length === 0 ? (
          <EmptyState
            icon={<Clock className="w-10 h-10" />}
            title="暂无 Agent 活动记录"
            hint="发起对话后将在此显示"
          />
        ) : listSize.height > 0 ? (
          <FixedSizeList
            height={listSize.height}
            width={listSize.width}
            itemCount={activities.length}
            itemSize={ROW_H}
            itemData={{ activities, formatTime }}
          >
            {ActivityRow}
          </FixedSizeList>
        ) : null}
      </div>
    </div>
  );
}

function ActivityRow({ index, style, data }: any) {
  const { activities, formatTime } = data;
  const act = activities[index];
  return (
    <div style={style} className="px-1">
      <div className="flex items-start gap-2 p-2 rounded-lg hover:bg-[var(--bg-surface)] transition-colors border border-transparent hover:border-[var(--border-subtle)]">
        {act.success ? (
          <CheckCircle className="w-4 h-4 text-emerald-400 mt-0.5 shrink-0" />
        ) : (
          <XCircle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
        )}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-0.5">
            <span className="text-xs font-medium text-[var(--text-primary)] truncate">
              {act.query || '(空查询)'}
            </span>
            <span className="text-[10px] text-[var(--text-muted)] shrink-0">
              {formatTime(act.time)}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[10px] text-[var(--text-muted)] flex items-center gap-1">
              <Zap className="w-2.5 h-2.5" />
              {act.tokens} tokens
            </span>
          </div>
          {act.error && (
            <p className="text-[10px] text-red-400 mt-0.5 truncate">{act.error}</p>
          )}
        </div>
      </div>
    </div>
  );
}
