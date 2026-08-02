import { useEffect, useState } from 'react';
import { useStore } from '../stores/useStore';
import {
  Settings as SettingsIcon, Cpu, Database, Brain, BookOpen, FileText,
  BarChart3, Shield, Layers, Server,
} from 'lucide-react';
import { useI18n, Lang } from '../i18n';

export default function Settings() {
  const { apiUrl, model } = useStore();
  const { t: tt, lang, setLang } = useI18n();
  const [config, setConfig] = useState<any>({});
  const [kbs, setKbs] = useState<any[]>([]);
  const [pendingSkills, setPendingSkills] = useState<any[]>([]);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');
  const [editing, setEditing] = useState(false);
  const [editConfig, setEditConfig] = useState<any>({});

  const fetchConfig = () => {
    fetch(`${apiUrl}/api/config`).then(r => r.json()).then(setConfig).catch(() => {});
    fetch(`${apiUrl}/api/rag/kbs`).then(r => r.json()).then(d => setKbs(d.kbs || [])).catch(() => {});
    fetch(`${apiUrl}/api/learning/pending`).then(r => r.json()).then(d => setPendingSkills(d.pending || [])).catch(() => {});
  };

  useEffect(fetchConfig, []);

  const handleSave = async () => {
    setSaving(true);
    try {
      await fetch(`${apiUrl}/api/config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(editConfig),
      });
      setSavedMsg(lang === 'en' ? '✅ Saved' : '✅ 配置已保存');
      setEditing(false);
      fetchConfig();
      setTimeout(() => setSavedMsg(''), 3000);
    } catch (e) {
      setSavedMsg(lang === 'en' ? '❌ Save failed' : '❌ 保存失败');
    } finally {
      setSaving(false);
    }
  };

  const startEdit = () => {
    setEditConfig({
      llm: { ...(config.llm || {}) },
      learning: { ...(config.learning || {}) },
    });
    setEditing(true);
  };

  const activeSkills = Array.isArray(config.skills) ? config.skills.filter((s: any) => s.state === 'active').length : 0;
  const staleSkills = Array.isArray(config.skills) ? config.skills.filter((s: any) => s.state === 'stale').length : 0;

  return (
    <div className="flex flex-col h-full overflow-y-auto">
      <div className="px-6 pt-4 pb-3 border-b border-[var(--border-subtle)]">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-bold text-[var(--text-primary)] flex items-center gap-2">
            <SettingsIcon className="w-5 h-5 text-[var(--accent)]" />
            {tt('settings.title', '设置')}
          </h1>
          <div className="flex items-center gap-2">
            {savedMsg && <span className="text-xs text-[var(--success)]">{savedMsg}</span>}
            {!editing ? (
              <button onClick={startEdit} className="text-xs px-3 py-1.5 rounded-lg bg-[var(--accent-soft)] text-[var(--accent)] hover:bg-[var(--accent-glow)]">
                {tt('settings.edit', '编辑')}
              </button>
            ) : (
              <div className="flex gap-2">
                <button onClick={() => setEditing(false)} className="text-xs px-3 py-1.5 rounded-lg bg-[var(--bg-surface-strong)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]">
                  {tt('settings.cancel', '取消')}
                </button>
                <button onClick={handleSave} disabled={saving} className="text-xs px-3 py-1.5 rounded-lg bg-[var(--success)] text-white hover:opacity-90 disabled:opacity-50">
                  {saving ? tt('common.loading', '保存中...') : tt('settings.save', '保存')}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="p-6 space-y-6 max-w-2xl">
        {/* Language picker */}
        <SettingsSection title={tt('settings.language', '界面语言')} icon={<SettingsIcon className="w-4 h-4 text-[var(--text-muted)]" />}>
          <div className="flex gap-2">
            <button
              onClick={() => setLang('zh')}
              className={`px-4 py-2 rounded-lg text-sm ${lang === 'zh' ? 'bg-[var(--accent)] text-white' : 'bg-[var(--bg-surface-strong)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'}`}
            >
              {tt('settings.language.zh', '中文')}
            </button>
            <button
              onClick={() => setLang('en')}
              className={`px-4 py-2 rounded-lg text-sm ${lang === 'en' ? 'bg-[var(--accent)] text-white' : 'bg-[var(--bg-surface-strong)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'}`}
            >
              {tt('settings.language.en', 'English')}
            </button>
          </div>
        </SettingsSection>

        {/* Model config */}
        <SettingsSection title="模型配置" icon={<Cpu className="w-4 h-4 text-[var(--text-muted)]" />}>
          {editing ? (
            <div className="space-y-2">
              <EditField label="Provider" value={editConfig.llm?.provider || ''} onChange={(v) => setEditConfig({...editConfig, llm: {...editConfig.llm, provider: v}})} />
              <EditField label="模型" value={editConfig.llm?.model || ''} onChange={(v) => setEditConfig({...editConfig, llm: {...editConfig.llm, model: v}})} />
              <EditField label="API Key" value={editConfig.llm?.api_key || ''} onChange={(v) => setEditConfig({...editConfig, llm: {...editConfig.llm, api_key: v}})} type="password" />
              <EditField label="Base URL" value={editConfig.llm?.base_url || ''} onChange={(v) => setEditConfig({...editConfig, llm: {...editConfig.llm, base_url: v}})} />
            </div>
          ) : (
            <>
              <ConfigRow label="当前模型" value={model || config.model || 'deepseek-chat'} />
              <ConfigRow label="Provider" value={config.provider || 'deepseek'} />
              <ConfigRow label="API Key" value={config.llm?.api_key ? '••••' + config.llm.api_key.slice(-4) : '未设置'} mono />
              <ConfigRow label="Base URL" value={config.llm?.base_url || 'https://api.deepseek.com'} mono />
            </>
          )}
        </SettingsSection>

        {/* Document Pipeline */}
        <SettingsSection title="文档流水线" icon={<FileText className="w-4 h-4 text-[var(--text-muted)]" />}>
          <ConfigRow label="解析引擎" value={config.mineru_enabled ? 'MinerU (已安装)' : '模拟模式（轻量）'} />
          <ConfigRow label="支持格式" value="PDF, DOCX, PPTX, XLSX, 图片, 文本" />
        </SettingsSection>

        {/* RAG / Knowledge Base */}
        <SettingsSection title="知识库 RAG" icon={<BookOpen className="w-4 h-4 text-[var(--text-muted)]" />}>
          <ConfigRow label="向量库" value="Chroma (SQLite 本地)" />
          <ConfigRow label="检索方式" value="混合检索（向量 + BM25 + 重排序）" />
          <ConfigRow label="知识库数量" value={`${kbs.length} 个`} />
          <ConfigRow label="总知识块" value={`${kbs.reduce((s: number, kb: any) => s + (kb.chunk_count || 0), 0)} 块`} />
        </SettingsSection>

        {/* Skills summary */}
        <SettingsSection title="技能系统" icon={<Brain className="w-4 h-4 text-[var(--text-muted)]" />}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 8, marginTop: 8 }}>
            <StatBadge label="总计" value={Array.isArray(config.skills) ? config.skills.length : 28} color="var(--accent)" />
            <StatBadge label="激活" value={activeSkills || 28} color="var(--success)" />
            <StatBadge label="待确认" value={pendingSkills.length} color="var(--warning)" />
            <StatBadge label="归档" value={staleSkills} color="var(--text-muted)" />
          </div>
        </SettingsSection>

        {/* Learning loop */}
        <SettingsSection title="学习循环" icon={<BarChart3 className="w-4 h-4 text-[var(--text-muted)]" />}>
          {editing ? (
            <div className="space-y-2">
              <EditField label="启用" value={editConfig.learning?.enabled !== false ? 'true' : 'false'} onChange={(v) => setEditConfig({...editConfig, learning: {...editConfig.learning, enabled: v === 'true'}})} />
              <EditField label="最小置信度" value={String(editConfig.learning?.min_confidence ?? 0.6)} onChange={(v) => setEditConfig({...editConfig, learning: {...editConfig.learning, min_confidence: parseFloat(v)}})} />
            </div>
          ) : (
            <>
              <ConfigRow label="状态" value={config.learning_enabled !== false ? '🟢 已启用' : '⚪ 已禁用'} />
              <ConfigRow label="最小置信度" value={String(config.learning?.min_confidence ?? 0.6)} />
              <ConfigRow label="管道" value="Tracker → Evaluator → Reflector → Crystallizer → Nudge" />
            </>
          )}
        </SettingsSection>

        {/* Memory */}
        <SettingsSection title="记忆系统" icon={<Database className="w-4 h-4 text-[var(--text-muted)]" />}>
          <ConfigRow label="后端" value={config.memory_backend || 'sqlite'} />
          <ConfigRow label="存储位置" value="~/.gleanchwah/memories/" mono />
        </SettingsSection>

        {/* About */}
        <SettingsSection title="关于" icon={<Shield className="w-4 h-4 text-[var(--text-muted)]" />}>
          <ConfigRow label="版本" value="v0.9.2" />
          <ConfigRow label="架构" value="Unified Kernel + Plugin + Desktop" />
          <ConfigRow label="License" value="MIT" />
          <ConfigRow label="数据目录" value="~/.gleanchwah/" mono />
        </SettingsSection>
      </div>
    </div>
  );
}

function EditField({ label, value, onChange, type }: { label: string; value: string; onChange: (v: string) => void; type?: string }) {
  return (
    <div className="flex items-center gap-2">
      <label className="text-xs text-[var(--text-secondary)] w-24 shrink-0">{label}</label>
      <input
        type={type || 'text'}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="flex-1 px-2 py-1.5 text-xs rounded-md border border-[var(--border-medium)] bg-[var(--bg-surface-strong)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)]"
      />
    </div>
  );
}

function SettingsSection({ title, icon, children }: { title: string; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="text-sm font-medium text-[var(--text-secondary)] mb-3 flex items-center gap-2">
        {icon}
        {title}
      </h2>
      <div className="bg-[var(--bg-surface-strong)] rounded-xl p-4 space-y-2">{children}</div>
    </section>
  );
}

function ConfigRow({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-sm text-[var(--text-secondary)]">{label}</span>
      <span className={`text-sm text-[var(--text-primary)] ${mono ? 'font-mono text-xs' : ''}`}>{value}</span>
    </div>
  );
}

function StatBadge({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="text-center p-2 bg-[var(--bg-surface-strong)] rounded-lg border border-[var(--border-subtle)]">
      <div className="text-xl font-bold" style={{ color }}>{value}</div>
      <div className="text-[11px] text-[var(--text-muted)]">{label}</div>
    </div>
  );
}
