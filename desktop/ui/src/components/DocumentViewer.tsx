import { useState } from "react";
import { FileText, Search, Sparkles, AlertCircle, X, Table2 } from "lucide-react";
import { Card, SectionTitle, Input, Button, Badge, EmptyState } from "./ui/primitives";

const API_BASE = "http://127.0.0.1:8765";

interface DocumentInfo {
  success: boolean;
  text: string;
  pages: number;
  tables: number;
  formulas: number;
  doc_type: string;
  error: string;
  duration_ms: number;
}

interface ExtractedField {
  name: string;
  value: string;
  confidence: number;
}

interface ExtractionResult {
  doc_type: string;
  fields: ExtractedField[];
  summary: string;
  tags: string[];
}

export default function DocumentViewer() {
  const [filePath, setFilePath] = useState("");
  const [docInfo, setDocInfo] = useState<DocumentInfo | null>(null);
  const [extraction, setExtraction] = useState<ExtractionResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const parseDocument = async () => {
    if (!filePath.trim()) return;
    setLoading(true);
    setError("");
    setDocInfo(null);
    setExtraction(null);
    try {
      const res = await fetch(`${API_BASE}/api/document/parse`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: filePath }),
      });
      const data: DocumentInfo = await res.json();
      setDocInfo(data);
      if (!data.success) setError(data.error);
    } catch (e: unknown) {
      setError(`解析失败: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setLoading(false);
    }
  };

  const extractFields = async () => {
    if (!filePath.trim()) return;
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/document/extract`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: filePath }),
      });
      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "提取失败");
      }
      const data: ExtractionResult = await res.json();
      setExtraction(data);
    } catch (e: unknown) {
      setError(`提取失败: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setLoading(false);
    }
  };

  const confidenceColor = (c: number): string => {
    if (c >= 0.7) return 'var(--success)';
    if (c >= 0.3) return 'var(--warning)';
    return 'var(--danger)';
  };

  const tagColors: Record<string, string> = {
    quotation: '#1565c0',
    policy: '#6a1b9a',
    technical_doc: '#00838f',
    report: '#e65100',
    invoice: '#2e7d32',
    contract: '#c62828',
    general: 'var(--text-muted)',
  };

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="max-w-5xl mx-auto px-8 py-6 animate-fade-in">
        <SectionTitle icon={<FileText className="w-4 h-4 text-[var(--accent)]" />}>文档解析</SectionTitle>

        {error && (
          <div
            role="alert"
            className="glass-strong rounded-xl p-3 mb-4 flex items-center gap-2 text-red-400 text-sm border border-red-500/20"
          >
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span className="flex-1">{error}</span>
            <button onClick={() => setError("")} className="p-1 rounded hover:bg-[var(--accent-soft)]" aria-label="关闭">
              <X className="w-3 h-3" />
            </button>
          </div>
        )}

        <Card className="mb-6">
          <div className="flex flex-wrap items-center gap-2">
            <Input
              value={filePath}
              onChange={(e) => setFilePath(e.target.value)}
              placeholder="输入文件路径（如 /path/to/document.pdf）"
              className="flex-1 min-w-[240px]"
            />
            <Button onClick={parseDocument} disabled={loading} magnetic>
              <FileText className="w-4 h-4" />
              {loading ? "解析中..." : "解析"}
            </Button>
            <Button variant="soft" onClick={extractFields} disabled={loading} magnetic>
              <Sparkles className="w-4 h-4" />
              {loading ? "提取中..." : "字段提取"}
            </Button>
          </div>
        </Card>

        {/* Document info */}
        {docInfo && (
          <Card className="mb-6">
            <SectionTitle icon={<Table2 className="w-4 h-4 text-[var(--accent)]" />}>文档信息</SectionTitle>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              <InfoCard label="类型" value={docInfo.doc_type} color={tagColors[docInfo.doc_type] || "#555"} />
              <InfoCard label="页数" value={String(docInfo.pages)} />
              <InfoCard label="表格" value={String(docInfo.tables)} />
              <InfoCard label="公式" value={String(docInfo.formulas)} />
              <InfoCard label="解析耗时" value={`${docInfo.duration_ms.toFixed(0)}ms`} />
              <InfoCard label="字符数" value={String(docInfo.text.length)} />
            </div>
            {docInfo.text && (
              <div className="mt-4">
                <div className="text-xs text-[var(--text-muted)] mb-2">文本预览</div>
                <pre className="chat-message" style={{ maxHeight: 300, margin: 0 }}>
                  {docInfo.text.slice(0, 3000)}
                  {docInfo.text.length > 3000 && "\n\n...(已截断)"}
                </pre>
              </div>
            )}
          </Card>
        )}

        {/* Extraction */}
        {extraction && (
          <Card className="mb-6">
            <SectionTitle icon={<Sparkles className="w-4 h-4 text-[var(--accent)]" />}>字段提取</SectionTitle>
            <div className="flex flex-wrap gap-2">
              <Badge tone="blue">{extraction.doc_type}</Badge>
              {extraction.tags.map((t) => (
                <Badge key={t} tone="gray">
                  {t}
                </Badge>
              ))}
            </div>
            {extraction.summary && (
              <p className="mt-3 text-sm text-[var(--text-primary)] leading-relaxed">{extraction.summary}</p>
            )}
            {extraction.fields.length > 0 && (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-[var(--text-secondary)]">
                      <th className="text-left py-2 px-3 font-medium">字段名</th>
                      <th className="text-left py-2 px-3 font-medium">值</th>
                      <th className="text-left py-2 px-3 font-medium w-24">置信度</th>
                    </tr>
                  </thead>
                  <tbody>
                    {extraction.fields.filter((f) => f.value).map((f, i) => (
                      <tr key={i} className="border-t border-[var(--border-subtle)]">
                        <td className="py-2 px-3 text-[var(--text-primary)]">{f.name}</td>
                        <td className="py-2 px-3 text-[var(--text-secondary)]">{f.value}</td>
                        <td className="py-2 px-3">
                          <span style={{ color: confidenceColor(f.confidence), fontWeight: 600 }}>
                            {(f.confidence * 100).toFixed(0)}%
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        )}

        {!docInfo && !extraction && !loading && (
          <EmptyState
            icon={<FileText className="w-8 h-8" />}
            title="尚未解析文档"
            hint="输入文件路径后点击「解析」"
          />
        )}
      </div>
    </div>
  );
}

function InfoCard({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="rounded-xl p-3 bg-[var(--bg-surface-strong)] border border-[var(--border-subtle)]">
      <div className="text-[11px] text-[var(--text-muted)] mb-1">{label}</div>
      <div className="text-lg font-bold" style={color ? { color } : { color: "var(--text-primary)" }}>
        {value}
      </div>
    </div>
  );
}
