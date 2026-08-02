import React, { createContext, useContext, useState, useCallback, ReactNode } from 'react';
import { CheckCircle2, XCircle, Info, AlertTriangle, X } from 'lucide-react';

type ToastType = 'success' | 'error' | 'info' | 'warning';

interface Toast {
  id: number;
  type: ToastType;
  message: string;
  duration: number;
}

interface ToastContextType {
  toast: (message: string, type?: ToastType, duration?: number) => void;
  success: (message: string) => void;
  error: (message: string) => void;
  info: (message: string) => void;
  warning: (message: string) => void;
}

const ToastContext = createContext<ToastContextType | null>(null);

let nextId = 0;

const TYPE_META: Record<ToastType, { icon: ReactNode; color: string; bar: string }> = {
  success: { icon: <CheckCircle2 className="w-4 h-4" />, color: "text-emerald-400", bar: "var(--success)" },
  error: { icon: <XCircle className="w-4 h-4" />, color: "text-red-400", bar: "var(--danger)" },
  info: { icon: <Info className="w-4 h-4" />, color: "text-sky-400", bar: "var(--accent)" },
  warning: { icon: <AlertTriangle className="w-4 h-4" />, color: "text-amber-400", bar: "var(--warning)" },
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const removeToast = useCallback((id: number) => {
    setToasts(prev => prev.filter(t => t.id !== id));
  }, []);

  const addToast = useCallback((message: string, type: ToastType = 'info', duration: number = 3000) => {
    const id = ++nextId;
    setToasts(prev => [...prev, { id, type, message, duration }]);
    setTimeout(() => removeToast(id), duration);
  }, [removeToast]);

  const toast = useCallback((message: string, type?: ToastType, duration?: number) => {
    addToast(message, type, duration);
  }, [addToast]);

  const success = useCallback((message: string) => addToast(message, 'success'), [addToast]);
  const error = useCallback((message: string) => addToast(message, 'error', 5000), [addToast]);
  const info = useCallback((message: string) => addToast(message, 'info'), [addToast]);
  const warning = useCallback((message: string) => addToast(message, 'warning', 4000), [addToast]);

  return (
    <ToastContext.Provider value={{ toast, success, error, info, warning }}>
      {children}
      <div
        style={{
          position: 'fixed',
          top: 16,
          right: 16,
          zIndex: 9999,
          display: 'flex',
          flexDirection: 'column',
          gap: 8,
          pointerEvents: 'none',
        }}
        aria-live="polite"
        role="status"
      >
        {toasts.map(t => {
          const meta = TYPE_META[t.type];
          return (
            <div
              key={t.id}
              className="glass-strong rounded-xl px-4 py-2.5 flex items-center gap-2.5 shadow-glass"
              style={{
                pointerEvents: 'auto',
                maxWidth: 400,
                animation: 'slideIn 0.2s ease',
                borderLeft: `3px solid ${meta.bar}`,
              }}
            >
              <span className={meta.color}>{meta.icon}</span>
              <span className="text-sm text-[var(--text-primary)]">{t.message}</span>
              <button
                onClick={() => removeToast(t.id)}
                aria-label="关闭通知"
                className="ml-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors bg-none border-none cursor-pointer p-0.5"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          );
        })}
      </div>
      <style>{`
        @keyframes slideIn {
          from { transform: translateX(110%); opacity: 0; }
          to { transform: translateX(0); opacity: 1; }
        }
      `}</style>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextType {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used within ToastProvider');
  return ctx;
}

export default ToastProvider;
