import { useEffect, useState } from 'react';
import { useStore } from '../stores/useStore';
import {
  TrendingUp, Truck, AlertTriangle, BarChart3, Package, RefreshCw,
} from 'lucide-react';
import { Button, Card, Skeleton, Spinner } from './ui/primitives';

const API = 'http://127.0.0.1:8765';

interface ShortageItem { base: string; shortage_rate: number; rank: number; }
interface FreightItem { base: string; freight_cost: number; cost_per_unit: number; }
interface DashboardData {
  shortages: ShortageItem[];
  freight: FreightItem[];
  anomalies: number;
  forecast_label: string;
}

export default function SupplyChainDashboard() {
  const { apiUrl } = useStore();
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchData = async () => {
    setLoading(true);
    setError('');
    try {
      const [olapRes, anomalyRes, forecastRes] = await Promise.allSettled([
        fetch(`${apiUrl || API}/api/engine/olap`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            measure: 'shortage_rate', rows: ['base'],
            data: [['广东', 12.5], ['福建', 18.3], ['浙江', 9.7], ['江苏', 15.2], ['山东', 22.1]],
            data_columns: ['base', 'shortage_rate'],
          }),
        }),
        fetch(`${apiUrl || API}/api/engine/anomaly`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ methods: ['zscore'] }),
        }),
        fetch(`${apiUrl || API}/api/engine/forecast`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ periods: 3 }),
        }),
      ]);

      const olapData = olapRes.status === 'fulfilled' ? await olapRes.value.json() : { data: [] };
      const anomalyData = anomalyRes.status === 'fulfilled' ? await anomalyRes.value.json() : { anomalies: [] };
      const forecastData = forecastRes.status === 'fulfilled' ? await forecastRes.value.json() : { predictions: [] };

      const shorts: ShortageItem[] = (olapData.data || []).map((r: any, i: number) => ({
        base: r.base || r['base'] || '',
        shortage_rate: Number(r.shortage_rate || r['shortage_rate'] || r['avg(shortage_rate)'] || 0),
        rank: i + 1,
      })).sort((a: ShortageItem, b: ShortageItem) => b.shortage_rate - a.shortage_rate);

      const freights: FreightItem[] = (olapData.data || []).map((r: any) => ({
        base: r.base || r['base'] || '',
        freight_cost: Number(r.freight_cost || 0),
        cost_per_unit: Number(r.cost_per_unit || 0),
      }));

      const anoms = (anomalyData.anomalies || []).length;
      const preds = (forecastData.predictions || []).map((p: any) => `ŷ=${p}`).join(', ');

      setData({ shortages: shorts, freight: freights, anomalies: anoms, forecast_label: preds });
    } catch (e) {
      setError('数据加载失败 — API 服务未启动');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchData(); }, []);

  if (loading) return <SupplyChainSkeleton />;

  if (error) return (
    <div className="flex-1 flex items-center justify-center animate-fade-in">
      <div className="text-center text-[var(--text-muted)]">
        <AlertTriangle className="w-10 h-10 mx-auto mb-3 opacity-40" />
        <p className="text-sm">{error}</p>
        <Button variant="soft" magnetic className="mt-3" onClick={fetchData}>重试</Button>
      </div>
    </div>
  );

  const topShortage = data?.shortages[0];
  const criticalBases = data?.shortages.filter(s => s.shortage_rate > 15).length || 0;

  return (
    <div className="flex-1 overflow-y-auto animate-fade-in">
      <div className="max-w-6xl mx-auto p-6 space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-[var(--text-primary)] flex items-center gap-2">
              <BarChart3 className="w-5 h-5 text-[var(--accent)]" />
              供应链仪表板
            </h1>
            <p className="text-sm text-[var(--text-muted)] mt-1">缺货 · 运费 · 异常 — 实时数据</p>
          </div>
          <Button variant="ghost" magnetic onClick={fetchData}>
            <RefreshCw className="w-3.5 h-3.5" />
            刷新
          </Button>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <KpiCard icon={<AlertTriangle className="w-5 h-5" />} label="异常数量" value={data?.anomalies || 0}
            color="text-red-400" bg="bg-red-500/10" subtitle="z-score 检测" />
          <KpiCard icon={<TrendingUp className="w-5 h-5" />} label="最高缺货率"
            value={`${topShortage?.shortage_rate?.toFixed(1) || '—'}%`} color="text-amber-400" bg="bg-amber-500/10"
            subtitle={topShortage?.base || '—'} />
          <KpiCard icon={<Package className="w-5 h-5" />} label="预警基地" value={criticalBases}
            color="text-orange-400" bg="bg-orange-500/10" subtitle="缺货率 > 15%" />
          <KpiCard icon={<Truck className="w-5 h-5" />} label="预测趋势" value={data?.forecast_label ? '—' : '—'}
            color="text-sky-400" bg="bg-sky-500/10" subtitle={data?.forecast_label || '—'} />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card className="p-5">
            <h3 className="text-sm font-semibold text-[var(--text-primary)] mb-4 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-red-400" />
              缺货率排名
            </h3>
            <div className="space-y-2">
              {(data?.shortages || []).map((item, i) => {
                const barWidth = Math.min(item.shortage_rate * 3, 100);
                const barColor = item.shortage_rate > 20 ? 'bg-red-500' : item.shortage_rate > 15 ? 'bg-amber-500' : 'bg-sky-500';
                return (
                  <div key={item.base} className="flex items-center gap-3">
                    <span className="text-xs font-mono text-[var(--text-muted)] w-5">{i + 1}</span>
                    <span className="text-xs text-[var(--text-secondary)] w-12">{item.base}</span>
                    <div className="flex-1 h-5 bg-[var(--bg-surface)] rounded-full overflow-hidden">
                      <div className={`h-full ${barColor} rounded-full transition-all`} style={{ width: `${barWidth}%` }} />
                    </div>
                    <span className="text-xs font-medium text-[var(--text-primary)] w-14 text-right">{item.shortage_rate.toFixed(1)}%</span>
                  </div>
                );
              })}
              {(!data?.shortages?.length) && (
                <p className="text-xs text-[var(--text-muted)] py-4 text-center">暂无数据 — 通过 API 上传数据后显示</p>
              )}
            </div>
          </Card>

          <Card className="p-5">
            <h3 className="text-sm font-semibold text-[var(--text-primary)] mb-4 flex items-center gap-2">
              <Truck className="w-4 h-4 text-sky-400" />
              运费概览
            </h3>
            <div className="space-y-3">
              {(data?.freight || []).map((item) => {
                const cost = item.freight_cost > 40000 ? 'text-red-400' : 'text-[var(--text-primary)]';
                return (
                  <div key={item.base} className="flex items-center justify-between py-2 border-b border-[var(--border-subtle)] last:border-0">
                    <span className="text-sm text-[var(--text-secondary)]">{item.base}</span>
                    <span className={`text-sm font-medium ${cost}`}>
                      ¥{item.freight_cost.toLocaleString('zh-CN')}
                    </span>
                  </div>
                );
              })}
              {(!data?.freight?.length) && (
                <p className="text-xs text-[var(--text-muted)] py-4 text-center">暂无运费数据</p>
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

function KpiCard({ icon, label, value, color, bg, subtitle }: {
  icon: React.ReactNode; label: string; value: string | number;
  color: string; bg: string; subtitle: string;
}) {
  return (
    <Card hover className="p-4">
      <div className="flex items-center gap-3">
        <div className={`w-10 h-10 rounded-xl ${bg} flex items-center justify-center ${color}`}>
          {icon}
        </div>
        <div className="min-w-0">
          <div className="text-xs text-[var(--text-muted)]">{label}</div>
          <div className={`text-xl font-bold ${color}`}>{value}</div>
          <div className="text-[10px] text-[var(--text-muted)] mt-0.5 truncate">{subtitle}</div>
        </div>
      </div>
    </Card>
  );
}

function SupplyChainSkeleton() {
  return (
    <div className="flex-1 overflow-y-auto">
      <div className="max-w-6xl mx-auto p-6 space-y-6 animate-fade-in">
        <div className="flex items-center justify-between">
          <Skeleton className="h-7 w-44" />
          <Skeleton className="h-8 w-20 rounded-lg" />
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Card key={i} className="p-4">
              <div className="flex items-center gap-3">
                <Skeleton className="w-10 h-10 rounded-xl" />
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-2.5 w-16" />
                  <Skeleton className="h-5 w-12" />
                </div>
              </div>
            </Card>
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {Array.from({ length: 2 }).map((_, i) => (
            <Card key={i} className="p-5 space-y-3">
              <Skeleton className="h-4 w-28" />
              {Array.from({ length: 5 }).map((_, j) => (
                <div key={j} className="flex items-center gap-3">
                  <Skeleton className="h-5 w-5 rounded" />
                  <Skeleton className="h-5 flex-1 rounded-full" />
                </div>
              ))}
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
