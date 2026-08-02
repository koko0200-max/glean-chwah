import React, { useState, useEffect, useCallback } from 'react';

// ── Types ───────────────────────────────────────────────────────────────────

interface SkillEntry {
  skill_id: string;
  name: string;
  description: string;
  version: string;
  author: string;
  category: string;
  tags: string[];
  downloads: number;
  avg_rating: number;
  rating_count: number;
  published_at: number;
  icon: string;
}

interface MarketResponse {
  skills: SkillEntry[];
  categories: string[];
  offset: number;
  limit: number;
}

// ── API Hooks ───────────────────────────────────────────────────────────────

const API_BASE = '/api/skills/market';

async function fetchSkills(
  category: string,
  q: string,
  sort: string,
): Promise<MarketResponse> {
  const params = new URLSearchParams();
  if (category) params.set('category', category);
  if (q) params.set('q', q);
  params.set('sort', sort);
  params.set('limit', '50');
  const resp = await fetch(`${API_BASE}/list?${params}`);
  return resp.json();
}

async function fetchPopular(): Promise<SkillEntry[]> {
  const resp = await fetch(`${API_BASE}/popular?limit=10`);
  const data = await resp.json();
  return data.skills;
}

async function rateSkill(skillId: string, rating: number): Promise<void> {
  await fetch(`${API_BASE}/${skillId}/rate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rating, user_id: 'local-user' }),
  });
}

async function installSkill(skillId: string): Promise<void> {
  await fetch(`${API_BASE}/${skillId}/download`, { method: 'GET' });
}

// ── Components ──────────────────────────────────────────────────────────────

const StarRating: React.FC<{
  rating: number;
  interactive?: boolean;
  onChange?: (r: number) => void;
}> = ({ rating, interactive, onChange }) => {
  const [hover, setHover] = useState(0);
  const display = hover || rating;

  return (
    <span style={{ cursor: interactive ? 'pointer' : 'default' }}>
      {[1, 2, 3, 4, 5].map((star) => (
        <span
          key={star}
          className={star <= display ? 'text-amber-400' : 'text-[var(--border-medium)]'}
          style={{ fontSize: '16px' }}
          onMouseEnter={() => interactive && setHover(star)}
          onMouseLeave={() => interactive && setHover(0)}
          onClick={() => interactive && onChange?.(star)}
        >
          ★
        </span>
      ))}
    </span>
  );
};

const SkillCard: React.FC<{ skill: SkillEntry }> = ({ skill }) => {
  const [installing, setInstalling] = useState(false);

  const handleInstall = async () => {
    setInstalling(true);
    try {
      await installSkill(skill.skill_id);
    } finally {
      setInstalling(false);
    }
  };

  return (
    <div className="border border-[var(--border-subtle)] rounded-lg p-4 mb-3 bg-[var(--bg-surface-strong)] flex flex-col gap-2">
      <div className="flex justify-between items-center">
        <h3 className="m-0 text-base font-semibold text-[var(--text-primary)]">
          {skill.icon && <span className="mr-1.5">{skill.icon}</span>}
          {skill.name}
        </h3>
        <span className="text-[11px] px-2 py-0.5 rounded bg-green-50 text-green-800 dark:bg-green-900/30 dark:text-green-400">
          v{skill.version}
        </span>
      </div>

      <p className="m-0 text-[13px] text-[var(--text-secondary)] leading-snug">
        {skill.description}
      </p>

      <div className="flex gap-1 flex-wrap">
        {skill.tags.map((tag) => (
          <span key={tag} className="text-[11px] px-1.5 py-px rounded-sm bg-[var(--bg-surface)] text-[var(--text-secondary)]">
            {tag}
          </span>
        ))}
      </div>

      <div className="flex justify-between items-center">
        <div className="flex gap-3 items-center">
          <span className="text-xs text-[var(--text-muted)]">
            <StarRating rating={skill.avg_rating} />
            <span className="ml-1">
              {skill.avg_rating.toFixed(1)} ({skill.rating_count})
            </span>
          </span>
          <span className="text-xs text-[var(--text-muted)]">
            ⬇ {skill.downloads.toLocaleString()}
          </span>
          <span className="text-xs text-[var(--text-muted)]">
            by {skill.author}
          </span>
        </div>
        <button
          onClick={handleInstall}
          disabled={installing}
          className={`px-3 py-1 rounded text-xs text-white ${installing ? 'bg-[var(--text-muted)] cursor-not-allowed' : 'bg-[var(--accent)] cursor-pointer hover:opacity-90'}`}
        >
          {installing ? '安装中...' : '安装'}
        </button>
      </div>
    </div>
  );
};

// ── Main Panel ──────────────────────────────────────────────────────────────

export const SkillMarket: React.FC = () => {
  const [skills, setSkills] = useState<SkillEntry[]>([]);
  const [popular, setPopular] = useState<SkillEntry[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [category, setCategory] = useState('');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('downloads');
  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState<'market' | 'popular'>('market');

  const loadSkills = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchSkills(category, query, sort);
      setSkills(data.skills);
      setCategories(data.categories || []);
    } finally {
      setLoading(false);
    }
  }, [category, query, sort]);

  const loadPopular = useCallback(async () => {
    const data = await fetchPopular();
    setPopular(data);
  }, []);

  useEffect(() => {
    loadSkills();
  }, [loadSkills]);

  useEffect(() => {
    if (tab === 'popular') loadPopular();
  }, [tab, loadPopular]);

  return (
    <div className="p-4 max-w-[800px] mx-auto">
      <h2 className="text-xl font-bold mb-4 text-[var(--text-primary)]">
        技能市场
      </h2>

      {/* Tabs */}
      <div className="flex gap-2 mb-4">
        {(['market', 'popular'] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-1.5 rounded text-[13px] ${tab === t ? 'bg-[var(--accent)] text-white' : 'bg-[var(--bg-surface-strong)] text-[var(--text-secondary)] border border-[var(--border-subtle)] hover:bg-[var(--bg-hover)]'}`}
          >
            {t === 'market' ? '全部技能' : '热门排行'}
          </button>
        ))}
      </div>

      {tab === 'market' && (
        <>
          {/* Filters */}
          <div className="flex gap-2 mb-4 flex-wrap">
            <input
              type="text"
              placeholder="搜索技能..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="flex-1 min-w-[200px] px-2.5 py-1.5 rounded text-[13px] border border-[var(--border-subtle)] bg-[var(--bg-surface-strong)] text-[var(--text-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--accent)]"
            />
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="px-2.5 py-1.5 rounded text-[13px] border border-[var(--border-subtle)] bg-[var(--bg-surface-strong)] text-[var(--text-primary)]"
            >
              <option value="">全部分类</option>
              {categories.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="px-2.5 py-1.5 rounded text-[13px] border border-[var(--border-subtle)] bg-[var(--bg-surface-strong)] text-[var(--text-primary)]"
            >
              <option value="downloads">按下载量</option>
              <option value="rating">按评分</option>
            </select>
          </div>

          {/* Skill list */}
          {loading ? (
            <div className="text-center p-8 text-[var(--text-muted)]">
              加载中...
            </div>
          ) : skills.length === 0 ? (
            <div className="text-center p-8 text-[var(--text-muted)]">
              {query ? '未找到匹配的技能' : '暂无技能'}
            </div>
          ) : (
            <div>
              {skills.map((skill) => (
                <SkillCard key={skill.skill_id} skill={skill} />
              ))}
            </div>
          )}
        </>
      )}

      {tab === 'popular' && (
        <div>
          {popular.length === 0 ? (
            <div className="text-center p-8 text-[var(--text-muted)]">
              暂无数据
            </div>
          ) : (
            popular.map((skill, idx) => (
              <div key={skill.skill_id} className="flex items-center gap-3 py-2.5 px-3 border-b border-[var(--border-subtle)]">
                <span className={`text-base font-bold min-w-[28px] ${idx < 3 ? 'text-amber-500' : 'text-[var(--text-muted)]'}`}>
                  #{idx + 1}
                </span>
                <div className="flex-1">
                  <div className="font-semibold text-sm text-[var(--text-primary)]">{skill.name}</div>
                  <div className="text-xs text-[var(--text-secondary)]">
                    <StarRating rating={skill.avg_rating} /> {skill.downloads.toLocaleString()} 次下载
                  </div>
                </div>
                <span className="text-xs text-[var(--text-muted)]">{skill.category}</span>
              </div>
            ))
          )}
        </div>
      )}

      {/* Publish CTA */}
      <div className="mt-6 p-4 bg-[var(--bg-surface)] rounded-lg text-center">
        <p className="m-0 mb-2 text-[13px] text-[var(--text-secondary)]">
          有好的技能想分享？
        </p>
        <button className="px-5 py-1.5 rounded text-[13px] text-white bg-[var(--success)] hover:opacity-90 cursor-pointer">
          发布技能
        </button>
      </div>
    </div>
  );
};

export default SkillMarket;
