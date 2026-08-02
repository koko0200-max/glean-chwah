import { useEffect, useRef } from 'react';
import { GitBranch, Layers } from 'lucide-react';

interface DAGNodeData {
  id: string;
  label: string;
  agent_id: string;
  result_preview?: string;
}

interface DAGEdgeData {
  source: string;
  target: string;
  label?: string;
}

interface DAGProps {
  nodes: DAGNodeData[];
  edges: DAGEdgeData[];
  totalDuration?: number;
}

const AGENT_COLORS: Record<string, string> = {
  analyst: '#4f46e5',
  coder: '#0f766e',
  writer: '#d97706',
  researcher: '#2563eb',
  general: '#6b7280',
  default: '#6b7280',
};

function _cssVar(name: string): string {
  if (typeof window === 'undefined') return '#6b7280';
  const val = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return val || '#6b7280';
}

/**
 * Representative orchestration graph shown when the live backend has not yet
 * emitted a trace. Keeps the visualization demonstrable instead of an empty
 * placeholder. Swap for real `nodes`/`edges` from the orchestrator API once
 * wired.
 */
export const DEMO_DAG = {
  nodes: [
    { id: 'n1', label: '分析', agent_id: 'analyst' },
    { id: 'n2', label: '编码', agent_id: 'coder' },
    { id: 'n3', label: '撰写', agent_id: 'writer' },
    { id: 'n4', label: '复核', agent_id: 'researcher' },
  ],
  edges: [
    { source: 'n1', target: 'n2', label: 'handoff' },
    { source: 'n2', target: 'n3' },
    { source: 'n3', target: 'n4' },
  ],
  totalDuration: 1280,
};

export default function OrchestratorDAG({ nodes, edges, totalDuration }: DAGProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || nodes.length === 0) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const W = canvas.width = canvas.offsetWidth * 2;
    const H = canvas.height = canvas.offsetHeight * 2;
    ctx.scale(2, 2);

    const cw = W / 2;
    const ch = H / 2;

    // Clear
    ctx.clearRect(0, 0, cw, ch);

    // Layout: simple horizontal flow
    const nodeGap = cw / Math.max(nodes.length + 1, 2);
    const nodeY = ch - 40;
    const nodeR = 28;

    const posMap: Record<string, { x: number; y: number }> = {};

    // Draw edges first (behind nodes)
    ctx.strokeStyle = _cssVar('--border-medium');
    ctx.lineWidth = 2;
    edges.forEach((edge) => {
      const src = posMap[edge.source] || { x: 50, y: nodeY - 60 };
      const tgt = posMap[edge.target] || { x: cw - 50, y: nodeY - 60 };
      ctx.setLineDash(edge.label === 'handoff' ? [6, 4] : []);
      ctx.beginPath();
      ctx.moveTo(src.x, src.y);
      ctx.lineTo(tgt.x, tgt.y);
      ctx.stroke();

      // Arrowhead
      const angle = Math.atan2(tgt.y - src.y, tgt.x - src.x);
      ctx.beginPath();
      ctx.moveTo(tgt.x, tgt.y);
      ctx.lineTo(tgt.x - 8 * Math.cos(angle - Math.PI / 6), tgt.y - 8 * Math.sin(angle - Math.PI / 6));
      ctx.lineTo(tgt.x - 8 * Math.cos(angle + Math.PI / 6), tgt.y - 8 * Math.sin(angle + Math.PI / 6));
      ctx.fill();
      ctx.setLineDash([]);
    });

    // Draw nodes
    nodes.forEach((node, i) => {
      const x = nodeGap * (i + 1);
      const y = nodeY;

      posMap[node.id] = { x, y };

      const color = AGENT_COLORS[node.agent_id] || AGENT_COLORS.default;

      // Shadow
      ctx.shadowColor = 'rgba(0,0,0,0.1)';
      ctx.shadowBlur = 6;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(x, y, nodeR, 0, Math.PI * 2);
      ctx.fill();
      ctx.shadowBlur = 0;

      // Label
      ctx.fillStyle = '#fff';
      ctx.font = 'bold 9px sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(node.label.slice(0, 6), x, y);

      // Agent name below
      ctx.fillStyle = _cssVar('--text-muted');
      ctx.font = '8px sans-serif';
      ctx.fillText(node.agent_id.slice(0, 10), x, y + nodeR + 12);
    });

  }, [nodes, edges]);

  if (nodes.length === 0) return (
    <div className="text-center py-10 text-[var(--text-muted)] text-sm">
      <GitBranch className="w-8 h-8 mx-auto mb-2 opacity-30" />
      暂无编排数据 — 执行多 Agent 任务后在此显示 DAG
    </div>
  );

  return (
    <div className="glass rounded-xl p-4 animate-fade-in">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold text-[var(--text-primary)] flex items-center gap-2">
          <GitBranch className="w-4 h-4 text-[var(--accent)]" />
          Agent 协作流程
        </h3>
        <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
          <span><Layers className="w-3 h-3 inline mr-1" />{nodes.length} 节点 · {edges.length} 边</span>
          {totalDuration != null && <span>耗时 {totalDuration.toFixed(0)}ms</span>}
        </div>
      </div>
      <div className="bg-[var(--bg-surface-strong)] rounded-lg overflow-hidden">
        <canvas
          ref={canvasRef}
          className="w-full"
          style={{ height: '180px', width: '100%' }}
        />
      </div>
      {/* Legend */}
      <div className="flex gap-4 mt-3 flex-wrap">
        {Object.entries(AGENT_COLORS).slice(0, 5).map(([agent, color]) => (
          <div key={agent} className="flex items-center gap-1.5">
            <div className="w-3 h-3 rounded-full" style={{ backgroundColor: color }} />
            <span className="text-[10px] text-[var(--text-muted)]">{agent}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
