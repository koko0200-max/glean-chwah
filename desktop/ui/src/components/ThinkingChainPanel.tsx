// ThinkingChainPanel.tsx — Agent 思考链可视化面板（UPGRADE_PLAN 方案三 Phase 3）
// 实时展示 FSM 状态转换、步骤进度、中间思考

import React, { useState, useEffect, useRef } from 'react';

type ThinkingEventType =
  | 'task_received' | 'task_decomposed' | 'step_started' | 'step_completed'
  | 'step_failed' | 'state_changed' | 'thinking' | 'progress' | 'task_completed' | 'task_failed';

interface ThinkingEvent {
  event_type: ThinkingEventType;
  timestamp: number;
  task_id: string;
  step_id?: number;
  title: string;
  detail: string;
  status: 'info' | 'success' | 'warning' | 'error';
  duration_ms: number;
  progress: [number, number];
  metadata?: Record<string, unknown>;
}

interface StepNode {
  id: number;
  title: string;
  status: 'pending' | 'running' | 'done' | 'failed';
  duration_ms: number;
  result: string;
  error: string;
}

export default function ThinkingChainPanel() {
  const [events, setEvents] = useState<ThinkingEvent[]>([]);
  const [steps, setSteps] = useState<StepNode[]>([]);
  const [currentState, setCurrentState] = useState<string>('IDLE');
  const [progress, setProgress] = useState<[number, number]>([0, 0]);
  const [thinking, setThinking] = useState<string>('');
  const [taskId, setTaskId] = useState<string>('');
  const [isActive, setIsActive] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const eventSourceRef = useRef<EventSource | null>(null);

  // ── SSE 连接 ─────────────────────────────────────────────────────────
  useEffect(() => {
    const es = new EventSource('/api/chat/stream');
    es.addEventListener('thinking_chain', (e: MessageEvent) => {
      const event: ThinkingEvent = JSON.parse(e.data);
      setEvents(prev => [...prev, event]);
      handleEvent(event);
    });
    es.onerror = () => {
      // SSE 断开时标记为非活跃，不影响 Agent 执行
      setIsActive(false);
    };
    es.onopen = () => setIsActive(true);
    eventSourceRef.current = es;
    return () => { es.close(); };
  }, []);

  // ── 事件处理 ─────────────────────────────────────────────────────────
  const handleEvent = (event: ThinkingEvent) => {
    switch (event.event_type) {
      case 'task_received':
        setTaskId(event.task_id);
        setSteps([]);
        setCurrentState('PARSING');
        setProgress([0, 0]);
        setThinking('');
        break;

      case 'task_decomposed':
        const newSteps = event.detail.split('\n')
          .filter(s => s.trim())
          .map((s, i) => ({
            id: i + 1,
            title: s.replace(/^\s*\d+\.\s*/, ''),
            status: 'pending' as const,
            duration_ms: 0,
            result: '',
            error: '',
          }));
        setSteps(newSteps);
        setProgress([0, newSteps.length]);
        break;

      case 'step_started':
        if (event.step_id) {
          setSteps(prev => prev.map(s =>
            s.id === event.step_id ? { ...s, status: 'running' } : s
          ));
        }
        break;

      case 'step_completed':
        if (event.step_id) {
          setSteps(prev => prev.map(s =>
            s.id === event.step_id
              ? { ...s, status: 'done', duration_ms: event.duration_ms, result: event.detail }
              : s
          ));
        }
        break;

      case 'step_failed':
        if (event.step_id) {
          setSteps(prev => prev.map(s =>
            s.id === event.step_id
              ? { ...s, status: 'failed', error: event.detail }
              : s
          ));
        }
        break;

      case 'state_changed':
        const [, to] = event.title.split(' → ');
        if (to) setCurrentState(to.trim());
        break;

      case 'thinking':
        setThinking(event.detail);
        setTimeout(() => {
          setThinking(prev => prev === event.detail ? '' : prev);
        }, 5000);
        break;

      case 'progress':
        setProgress(event.progress);
        break;

      case 'task_completed':
        setCurrentState('COMPLETED');
        setIsActive(false);
        break;

      case 'task_failed':
        setCurrentState('FAILED');
        setIsActive(false);
        break;
    }
  };

  // ── 渲染 ─────────────────────────────────────────────────────────────
  const completedCount = steps.filter(s => s.status === 'done').length;
  const pct = progress[1] > 0 ? Math.round((completedCount / progress[1]) * 100) : 0;

  if (collapsed) {
    return (
      <div className="fixed bottom-4 right-4 z-50">
        <button
          onClick={() => setCollapsed(false)}
          className="px-3 py-1.5 rounded-full bg-[var(--accent)] text-white text-sm shadow-lg hover:opacity-90"
        >
          🧠 {isActive ? `${pct}%` : '完成'}
        </button>
      </div>
    );
  }

  return (
    <div className="w-80 border-l border-[var(--border-subtle)] bg-[var(--bg-surface-strong)] h-full overflow-y-auto shadow-sm">
      {/* Header */}
      <div className="sticky top-0 bg-[var(--bg-surface-strong)] border-b border-[var(--border-subtle)] px-3 py-2 flex justify-between items-center">
        <h3 className="font-semibold text-sm text-[var(--text-primary)]">
          🧠 思考链 {isActive && <span className="text-[var(--accent)] animate-pulse">●</span>}
        </h3>
        <button onClick={() => setCollapsed(true)} className="text-[var(--text-muted)] hover:text-[var(--text-secondary)]">
          ✕
        </button>
      </div>

      {/* State */}
      <div className="px-3 py-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="flex items-center gap-2 text-xs">
          <span className="text-[var(--text-muted)]">状态</span>
          <span className={`px-2 py-0.5 rounded-full font-medium ${
            currentState === 'COMPLETED' ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' :
            currentState === 'FAILED' ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400' :
            'bg-[var(--accent-soft)] text-[var(--accent)]'
          }`}>
            {currentState}
          </span>
          {taskId && <span className="text-[var(--text-muted)] ml-auto">#{taskId}</span>}
        </div>

        {/* Progress Bar */}
        {progress[1] > 0 && (
          <div className="mt-1.5">
            <div className="flex justify-between text-xs text-[var(--text-muted)] mb-0.5">
              <span>{completedCount}/{progress[1]} 步骤</span>
              <span>{pct}%</span>
            </div>
            <div className="w-full bg-[var(--border-medium)] rounded-full h-1.5">
              <div
                className="bg-[var(--accent)] h-1.5 rounded-full transition-all duration-300"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        )}
      </div>

      {/* Steps Tree */}
      <div className="px-3 py-2">
        {steps.length === 0 && !isActive && (
          <p className="text-xs text-[var(--text-muted)] py-4 text-center">等待任务开始...</p>
        )}
        {steps.map((step, idx) => (
          <div key={step.id} className="relative pl-5 pb-3 last:pb-0">
            {/* Tree line */}
            {idx < steps.length - 1 && (
              <div className="absolute left-[7px] top-4 bottom-0 w-px bg-[var(--border-subtle)]" />
            )}
            {/* Status indicator */}
            <div className={`absolute left-0 top-1 w-3.5 h-3.5 rounded-full border-2 ${
              step.status === 'done' ? 'bg-green-500 border-green-500' :
              step.status === 'running' ? 'bg-[var(--accent)] border-[var(--accent)] animate-pulse' :
              step.status === 'failed' ? 'bg-red-500 border-red-500' :
              'bg-[var(--bg-surface-strong)] border-[var(--border-medium)]'
            }`} />

            <div className="text-xs">
              <span className={`font-medium ${
                step.status === 'done' ? 'text-green-700 dark:text-green-400' :
                step.status === 'running' ? 'text-[var(--accent)]' :
                step.status === 'failed' ? 'text-red-700 dark:text-red-400' :
                'text-[var(--text-muted)]'
              }`}>
                {step.title}
              </span>
              {step.duration_ms > 0 && (
                <span className="text-[var(--text-muted)] ml-1">({(step.duration_ms / 1000).toFixed(1)}s)</span>
              )}
              {step.result && step.status === 'done' && (
                <p className="text-[var(--text-secondary)] mt-0.5">{step.result.slice(0, 60)}</p>
              )}
              {step.error && step.status === 'failed' && (
                <p className="text-red-500 mt-0.5">{step.error.slice(0, 60)}</p>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Thinking Bubble */}
      {thinking && (
        <div className="px-3 py-2 border-t border-[var(--border-subtle)] bg-[var(--accent-soft)]">
          <p className="text-xs text-[var(--accent)] italic">💭 {thinking.slice(0, 100)}</p>
        </div>
      )}

      {/* Latest Events */}
      {events.length > 0 && (
        <div className="px-3 py-2 border-t">
          <details className="text-xs">
            <summary className="text-[var(--text-muted)] cursor-pointer hover:text-[var(--text-secondary)]">
              事件日志 ({events.length})
            </summary>
            <div className="mt-1 space-y-0.5 max-h-40 overflow-y-auto">
              {events.slice(-20).reverse().map((e, i) => (
                <div key={i} className={`text-[var(--text-secondary)] ${
                  e.status === 'error' ? 'text-red-500' :
                  e.status === 'success' ? 'text-green-600' : ''
                }`}>
                  <span className="text-[var(--text-muted)]">
                    {new Date(e.timestamp * 1000).toLocaleTimeString()}
                  </span>
                  {' '}{e.title}
                </div>
              ))}
            </div>
          </details>
        </div>
      )}
    </div>
  );
}