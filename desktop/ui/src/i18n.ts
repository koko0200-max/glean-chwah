/**
 * Lightweight i18n hook for the desktop UI.
 * No external dependency, just two flat dictionaries.
 *
 * Usage:
 *   import { useI18n, t, setLang } from '../i18n';
 *   const { t: tt } = useI18n();
 *   <button>{tt('common.save')}</button>
 */

import { useEffect, useState, useCallback } from 'react';

export type Lang = 'zh' | 'en';

const STORAGE_KEY = 'gleanchwah.lang';

const ZH: Record<string, string> = {
  'common.loading': '加载中...',
  'common.save': '保存',
  'common.cancel': '取消',
  'common.confirm': '确认',
  'common.close': '关闭',
  'common.search': '搜索',
  'common.filter': '筛选',
  'common.refresh': '刷新',
  'common.retry': '重试',
  'common.delete': '删除',
  'common.edit': '编辑',
  'common.create': '新建',
  'common.success': '成功',
  'common.failed': '失败',
  'common.unknown': '未知',

  'nav.dashboard': '仪表盘',
  'nav.chat': '对话',
  'nav.agents': 'Agent',
  'nav.skills': '技能',
  'nav.knowledge': '知识库',
  'nav.documents': '文档',
  'nav.settings': '设置',
  'nav.activity': '活动',

  'settings.title': '设置',
  'settings.language': '界面语言',
  'settings.language.zh': '中文',
  'settings.language.en': 'English',
  'settings.api_url': 'API 地址',
  'settings.save': '保存',
  'settings.cancel': '取消',
  'settings.edit': '编辑',
  'settings.saved': '✓ 配置已保存',
  'settings.save_failed': '✗ 保存失败',

  'stat.agents': 'Agent',
  'stat.skills': '技能',
  'stat.kbs': '知识库',
  'stat.learning': '学习中',
  'stat.memory': '记忆条目',
  'stat.kb_chunks': '知识片段',

  'scenario.code': '代码开发',
  'scenario.office': '日常办公',
  'scenario.design': '设计创意',
  'scenario.data': '数据分析',
  'scenario.try': '试试这些场景 →',

  'error.network': '网络错误',
  'error.save_failed': '保存失败',
  'error.load_failed': '加载失败',
  'error.retry': '重试',

  'empty.skills': '暂无技能',
  'empty.agents': '暂无 Agent',
  'empty.documents': '暂无文档',
  'empty.knowledge': '暂无知识库',

  'task.title': '任务历史',
  'task.empty': '暂无任务',
  'task.clear': '清空',
};

const EN: Record<string, string> = {
  'common.loading': 'Loading...',
  'common.save': 'Save',
  'common.cancel': 'Cancel',
  'common.confirm': 'Confirm',
  'common.close': 'Close',
  'common.search': 'Search',
  'common.filter': 'Filter',
  'common.refresh': 'Refresh',
  'common.retry': 'Retry',
  'common.delete': 'Delete',
  'common.edit': 'Edit',
  'common.create': 'Create',
  'common.success': 'Success',
  'common.failed': 'Failed',
  'common.unknown': 'Unknown',

  'nav.dashboard': 'Dashboard',
  'nav.chat': 'Chat',
  'nav.agents': 'Agents',
  'nav.skills': 'Skills',
  'nav.knowledge': 'Knowledge',
  'nav.documents': 'Documents',
  'nav.settings': 'Settings',
  'nav.activity': 'Activity',

  'settings.title': 'Settings',
  'settings.language': 'Language',
  'settings.language.zh': 'Chinese',
  'settings.language.en': 'English',
  'settings.api_url': 'API URL',
  'settings.save': 'Save',
  'settings.cancel': 'Cancel',
  'settings.edit': 'Edit',
  'settings.saved': '✓ Saved',
  'settings.save_failed': '✗ Save failed',

  'stat.agents': 'Agents',
  'stat.skills': 'Skills',
  'stat.kbs': 'Knowledge Bases',
  'stat.learning': 'Learning',
  'stat.memory': 'Memory Entries',
  'stat.kb_chunks': 'KB Chunks',

  'scenario.code': 'Code Development',
  'scenario.office': 'Office Tasks',
  'scenario.design': 'Design & Creative',
  'scenario.data': 'Data Analysis',
  'scenario.try': 'Try these scenarios →',

  'error.network': 'Network error',
  'error.save_failed': 'Save failed',
  'error.load_failed': 'Load failed',
  'error.retry': 'Retry',

  'empty.skills': 'No skills yet',
  'empty.agents': 'No agents yet',
  'empty.documents': 'No documents yet',
  'empty.knowledge': 'No knowledge base yet',

  'task.title': 'Task History',
  'task.empty': 'No tasks yet',
  'task.clear': 'Clear',
};

const CATALOGS: Record<Lang, Record<string, string>> = { zh: ZH, en: EN };

let currentLang: Lang = (typeof localStorage !== 'undefined' && (localStorage.getItem(STORAGE_KEY) as Lang)) || 'zh';

if (typeof document !== 'undefined') {
  const dom = document.documentElement;
  dom.lang = currentLang;
}

export function getLang(): Lang {
  return currentLang;
}

export function setLang(lang: Lang): void {
  currentLang = lang;
  if (typeof localStorage !== 'undefined') {
    localStorage.setItem(STORAGE_KEY, lang);
  }
  if (typeof document !== 'undefined') {
    document.documentElement.lang = lang;
  }
  // Trigger a custom event so any component can re-render
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('i18n:change', { detail: { lang } }));
  }
}

/** Translate a key. Returns the key itself if missing (for debugging). */
export function t(key: string, fallback?: string): string {
  const cat = CATALOGS[currentLang] || CATALOGS.zh;
  const val = cat[key];
  if (val !== undefined) return val;
  const en = CATALOGS.en[key];
  if (en !== undefined) return en;
  return fallback !== undefined ? fallback : key;
}

/** React hook that re-renders when lang changes. */
export function useI18n(): { t: (key: string, fallback?: string) => string; lang: Lang; setLang: (l: Lang) => void } {
  const [lang, setLangState] = useState<Lang>(currentLang);
  const update = useCallback((l: Lang) => {
    setLang(l);
    setLangState(l);
  }, []);
  useEffect(() => {
    const handler = (e: Event) => {
      setLangState((e as CustomEvent).detail.lang as Lang);
    };
    window.addEventListener('i18n:change', handler);
    return () => window.removeEventListener('i18n:change', handler);
  }, []);
  return { t, lang, setLang: update };
}

export const CATALOG_KEYS = Object.keys(ZH);