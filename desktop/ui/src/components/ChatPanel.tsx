import { useState, useRef, useEffect, useCallback, useMemo } from "react";
import { useStore } from "../stores/useStore";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Send,
  Loader2,
  Sparkles,
  Bot,
  User,
  ChevronDown,
  Trash2,
  Copy,
  ThumbsUp,
  ThumbsDown,
  Volume2,
  Paperclip,
  GraduationCap,
  Wrench,
  Link2,
  Mic,
  MicOff,
  Shield,
  X,
} from "lucide-react";

const API_BASE = "http://127.0.0.1:8765";

const QUICK_HINTS = [
  { icon: "📊", label: "分析这组数据" },
  { icon: "🐛", label: "帮我 debug 这段代码" },
  { icon: "✍️", label: "写一段产品文案" },
  { icon: "📅", label: "制定项目计划" },
  { icon: "🔍", label: "搜索相关知识" },
  { icon: "🤖", label: "创建一个 Agent" },
];

interface AttachedItem {
  id: string;
  type: "file" | "expert" | "skill" | "connection";
  name: string;
  icon: string;
  path?: string;
  url?: string;
  isImage?: boolean;
  uploading?: boolean;
}

const ATTACH_BUTTONS = [
  { type: "file" as const, icon: Paperclip, label: "文件", color: "text-[var(--accent)]" },
  { type: "expert" as const, icon: GraduationCap, label: "专家", color: "text-amber-500" },
  { type: "skill" as const, icon: Wrench, label: "技能", color: "text-emerald-500" },
  { type: "connection" as const, icon: Link2, label: "连接", color: "text-violet-500" },
];

const PERMISSION_LEVELS = [
  { id: "guest", label: "访客", desc: "只读，不可修改", icon: "👁️" },
  { id: "member", label: "成员", desc: "可对话和查看", icon: "👤" },
  { id: "operator", label: "操作员", desc: "可执行技能", icon: "⚙️" },
  { id: "admin", label: "管理员", desc: "完全控制", icon: "🛡️" },
];

export default function ChatPanel() {
  const {
    messages,
    addMessage,
    isProcessing,
    setProcessing,
    model,
    setModel,
    models,
    setModels,
    apiUrl,
    currentTaskId,
    clearTaskMessages,
    createTask,
  } = useStore();
  const [input, setInput] = useState("");
  const [showModelPicker, setShowModelPicker] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  const [attachments, setAttachments] = useState<AttachedItem[]>([]);
  const [showAttachMenu, setShowAttachMenu] = useState<string | null>(null);
  const [permission, setPermission] = useState("member");
  const [showPermMenu, setShowPermMenu] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState("");
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [availableExperts, setAvailableExperts] = useState<any[]>([]);
  const [availableSkills, setAvailableSkills] = useState<any[]>([]);
  const [availableConnections, setAvailableConnections] = useState<any[]>([]);

  useEffect(() => {
    fetch(`${API_BASE}/api/config`)
      .then((r) => r.json())
      .then((d) => {
        if (d?.llm?.model && !models.includes(d.llm.model)) {
          setModels([d.llm.model, ...models]);
        }
      })
      .catch(() => {});
    fetch(`${API_BASE}/api/agents`)
      .then((r) => r.json())
      .then((d) => setAvailableExperts(d.agents || []))
      .catch(() => {});
    fetch(`${API_BASE}/api/skills`)
      .then((r) => r.json())
      .then((d) => setAvailableSkills(d.skills || []))
      .catch(() => {});
    fetch(`${API_BASE}/api/rag/kbs`)
      .then((r) => r.json())
      .then((d) => setAvailableConnections(d.kbs || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const addAttachment = (item: AttachedItem) => {
    if (!attachments.find((a) => a.id === item.id && a.type === item.type)) {
      setAttachments((prev) => [...prev, item]);
    }
    setShowAttachMenu(null);
  };

  const removeAttachment = (id: string, type: string) => {
    setAttachments((prev) => prev.filter((a) => !(a.id === id && a.type === type)));
  };

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files) return;
    for (let i = 0; i < files.length; i++) {
      const f = files[i];
      const fileId = `file-${f.name}-${Date.now()}`;
      addAttachment({
        id: fileId,
        type: "file",
        name: f.name,
        icon: "📄",
        uploading: true,
      });
      try {
        const formData = new FormData();
        formData.append("files", f);
        const res = await fetch(`${apiUrl}/api/upload`, {
          method: "POST",
          body: formData,
        });
        const data = await res.json();
        if (data.uploaded && data.uploaded.length > 0) {
          const uploaded = data.uploaded[0];
          setAttachments((prev) =>
            prev.map((a) =>
              a.id === fileId
                ? { ...a, path: uploaded.path, url: uploaded.url, isImage: uploaded.is_image, uploading: false, icon: uploaded.is_image ? "🖼️" : "📄" }
                : a
            )
          );
        } else {
          setAttachments((prev) =>
            prev.map((a) => (a.id === fileId ? { ...a, uploading: false } : a))
          );
        }
      } catch {
        setAttachments((prev) =>
          prev.map((a) => (a.id === fileId ? { ...a, uploading: false } : a))
        );
      }
    }
    e.target.value = "";
    setShowAttachMenu(null);
  };

  const sendMessage = async () => {
    if (!input.trim() || isProcessing) return;

    let content = input.trim();
    if (attachments.length > 0) {
      const attachStr = attachments
        .map((a) => `@${a.type === "file" ? "文件" : a.type === "expert" ? "专家" : a.type === "skill" ? "技能" : "连接"}:${a.name}`)
        .join(" ");
      content = `${attachStr}\n${content}`;
    }

    const userMsg = {
      role: "user" as const,
      content,
      timestamp: new Date().toISOString(),
    };
    addMessage(userMsg);
    setInput("");
    setAttachments([]);
    setProcessing(true);

    try {
      const body: any = { query: userMsg.content, model, agent_id: "default" };
      if (permission !== "member") body.permission = permission;
      const fileAttachments = attachments.filter((a) => a.type === "file");
      if (fileAttachments.length > 0) {
        body.files = fileAttachments.map((a) => a.name);
        body.file_paths = fileAttachments.filter((a) => a.path).map((a) => a.path);
      }

      const res = await fetch(`${apiUrl}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      addMessage({
        role: "assistant",
        content: data.reply || "（无响应）",
        timestamp: new Date().toISOString(),
      });
    } catch (err: any) {
      addMessage({
        role: "assistant",
        content: `⚠️ 请求失败：${err.message || "无法连接到后端服务"}`,
        timestamp: new Date().toISOString(),
      });
    } finally {
      setProcessing(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const copyMessage = (idx: number, content: string) => {
    navigator.clipboard.writeText(content).then(() => {
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 1500);
    });
  };

  const startNewConversation = () => {
    createTask();
    setInput("");
    setAttachments([]);
  };

  const clearConversation = () => {
    if (confirm("清空当前对话的所有消息？")) {
      clearTaskMessages(currentTaskId);
    }
  };

  const toggleVoice = useCallback(async () => {
    if (isRecording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream, { mimeType: "audio/webm" });
      audioChunksRef.current = [];

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setIsRecording(false);
        setVoiceStatus("转写中...");
        const blob = new Blob(audioChunksRef.current, { type: "audio/webm" });
        const formData = new FormData();
        formData.append("audio", blob, "recording.webm");
        try {
          const res = await fetch(`${apiUrl}/api/stt`, { method: "POST", body: formData });
          const data = await res.json();
          if (data.text) {
            setInput((prev) => {
              const base = prev.replace(/🎤.*$/, "").trim();
              return base ? `${base} ${data.text}` : data.text;
            });
          } else {
            addMessage({ role: "assistant", content: `⚠️ 语音转写失败: ${data.error || "未知错误"}`, timestamp: new Date().toISOString() });
          }
        } catch (err: any) {
          addMessage({ role: "assistant", content: `⚠️ 语音转写请求失败: ${err.message}`, timestamp: new Date().toISOString() });
        }
        setVoiceStatus("");
      };

      recorder.start();
      mediaRecorderRef.current = recorder;
      setIsRecording(true);
      setVoiceStatus("录音中...");
    } catch (err: any) {
      addMessage({ role: "assistant", content: `⚠️ 无法访问麦克风: ${err.message}`, timestamp: new Date().toISOString() });
    }
  }, [isRecording, apiUrl, addMessage]);

  const currentPerm = PERMISSION_LEVELS.find((p) => p.id === permission)!;

  return (
    <div className="flex flex-col h-full">
      {/* Header — WorkBuddy style greeting */}
      <div className="px-6 pt-5 pb-2 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold" style={{ color: "var(--text-primary)" }}>
            hey! <span style={{ color: "var(--accent)" }}>我是拾遗，GleanChwah。</span>愿化作你拾起青花碎影的手，替你采撷流年遗落的吉光片羽.
          </h1>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
            @引用对话文件 · /调用技能与指令 · 当前任务: {currentTaskId.slice(-8)}
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={startNewConversation}
            title="新建对话"
            className="p-2 text-[var(--text-secondary)] hover:text-[var(--accent)] hover:bg-[var(--accent-soft)] rounded-lg transition-colors"
          >
            <Sparkles className="w-4 h-4" />
          </button>
          <button
            onClick={clearConversation}
            title="清空当前对话"
            disabled={messages.length === 0}
            className="p-2 text-[var(--text-secondary)] hover:text-red-400 hover:bg-red-500/10 rounded-lg transition-colors disabled:opacity-30"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-[var(--text-muted)] space-y-6">
            <div className="relative">
              <div className="w-16 h-16 rounded-full bg-[var(--accent-soft)] flex items-center justify-center">
                <Sparkles className="w-7 h-7 text-[var(--accent)]" />
              </div>
            </div>
            <div className="text-center">
              <p className="text-lg text-[var(--text-primary)] font-medium">今天帮你做些什么？</p>
              <p className="text-sm text-[var(--text-muted)] mt-1">@引用对话文件，/调用技能与指令</p>
            </div>
            <div className="flex flex-wrap gap-2 max-w-xl justify-center">
              {QUICK_HINTS.map((hint) => (
                <button
                  key={hint.label}
                  onClick={() => setInput(hint.label)}
                  className="px-4 py-2 bg-[var(--bg-surface-strong)] border border-[var(--border-subtle)] rounded-full text-sm text-[var(--text-secondary)] hover:bg-[var(--accent-soft)] hover:border-[var(--accent)]/40 hover:text-[var(--accent)] transition-all shadow-sm"
                >
                  <span className="mr-1">{hint.icon}</span>
                  {hint.label}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex gap-3 animate-fade-up ${
              msg.role === "user" ? "justify-end" : "justify-start"
            }`}
          >
            {msg.role === "assistant" && (
              <div className="w-8 h-8 rounded-full bg-gradient-to-br from-indigo-500 to-purple-500 flex items-center justify-center shrink-0">
                <Bot className="w-4 h-4 text-white" />
              </div>
            )}
            <div className="max-w-[75%]">
              <div
                className="rounded-2xl px-4 py-3"
                style={{
                  background: msg.role === "user" ? "var(--accent)" : "var(--bg-surface-strong)",
                  color: msg.role === "user" ? "#fff" : "var(--text-primary)",
                  border: msg.role === "user" ? "none" : "1px solid var(--border-subtle)",
                  boxShadow: msg.role === "user" ? "0 2px 12px var(--accent-glow)" : "0 1px 3px rgba(0,0,0,0.04)",
                }}
              >
                {msg.role === "user" ? (
                  <div className="text-sm whitespace-pre-wrap leading-relaxed">{msg.content}</div>
                ) : (
                  <div className="chat-message text-sm leading-relaxed">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                  </div>
                )}
              </div>
              {msg.role === "assistant" && (
                <div className="flex items-center gap-1 mt-1.5 px-1 opacity-60 hover:opacity-100 transition-opacity">
                  <button
                    onClick={() => copyMessage(i, msg.content)}
                    className="p-1 rounded hover:bg-[var(--accent-soft)] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    title={copiedIdx === i ? "已复制" : "复制"}
                  >
                    <Copy className="w-3 h-3" />
                  </button>
                  <button
                    className="p-1 rounded hover:bg-[var(--accent-soft)] text-[var(--text-muted)] hover:text-emerald-400"
                    title="有用"
                  >
                    <ThumbsUp className="w-3 h-3" />
                  </button>
                  <button
                    className="p-1 rounded hover:bg-[var(--accent-soft)] text-[var(--text-muted)] hover:text-red-400"
                    title="无用"
                  >
                    <ThumbsDown className="w-3 h-3" />
                  </button>
                  <button
                    className="p-1 rounded hover:bg-[var(--accent-soft)] text-[var(--text-muted)] hover:text-[var(--accent)]"
                    title="朗读"
                  >
                    <Volume2 className="w-3 h-3" />
                  </button>
                </div>
              )}
            </div>
            {msg.role === "user" && (
              <div className="w-8 h-8 rounded-full bg-gradient-to-br from-indigo-600 to-purple-600 flex items-center justify-center shrink-0">
                <User className="w-4 h-4 text-white" />
              </div>
            )}
          </div>
        ))}

        {isProcessing && (
          <div className="flex gap-3 animate-fade-up">
            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-indigo-500 to-purple-500 flex items-center justify-center">
              <Bot className="w-4 h-4 text-white" />
            </div>
            <div className="bg-[var(--bg-surface-strong)] border border-[var(--border-subtle)] rounded-2xl px-4 py-3 shadow-sm">
              <div className="flex items-center gap-2 text-[var(--text-secondary)]">
                <Loader2 className="w-4 h-4 animate-spin text-[var(--accent)]" />
                <span className="text-xs">思考中…</span>
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input area */}
      <div className="border-t border-[var(--border-subtle)] px-6 py-3 bg-[var(--bg-surface-strong)]">
        {/* Attachments bar */}
        {attachments.length > 0 && (
          <div className="flex flex-wrap gap-1.5 mb-2">
            {attachments.map((a) => (
              <span
                key={`${a.type}-${a.id}`}
                className={`inline-flex items-center gap-1 px-2 py-0.5 text-xs rounded-full border ${
                  a.uploading
                    ? "bg-amber-500/10 text-amber-600 border-amber-500/30 animate-pulse"
                    : "bg-[var(--accent-soft)] text-[var(--accent)] border-[var(--accent)]/20"
                }`}
              >
                {a.isImage && a.url && !a.uploading ? (
                  <img src={`${apiUrl}${a.url}`} alt={a.name} className="w-5 h-5 rounded object-cover" />
                ) : (
                  <span>{a.uploading ? "⏳" : a.icon}</span>
                )}
                <span className="max-w-[120px] truncate">{a.name}</span>
                <button
                  onClick={() => removeAttachment(a.id, a.type)}
                  className="hover:text-red-400 ml-0.5"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="relative">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="今天帮你做些什么？ @引用对话文件，/调用技能与指令"
            rows={2}
            className="w-full resize-none rounded-xl border border-[var(--border-subtle)] px-4 py-3 pr-32 text-sm bg-transparent text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)] focus:border-transparent transition-all"
          />
          <div className="absolute bottom-3 right-3 flex items-center gap-2">
            {/* Model picker */}
            <div className="relative">
              <button
                onClick={() => setShowModelPicker(!showModelPicker)}
                className="flex items-center gap-1 px-2 py-1 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)] rounded-md hover:bg-[var(--accent-soft)] transition-colors"
              >
                <span className="max-w-[120px] truncate">{model}</span>
                <ChevronDown className="w-3 h-3" />
              </button>
              {showModelPicker && (
                <div className="absolute bottom-full right-0 mb-1 bg-[var(--bg-surface-strong)] border border-[var(--border-subtle)] rounded-lg shadow-glass py-1 z-10 min-w-[160px]">
                  {models.map((m) => (
                    <button
                      key={m}
                      onClick={() => {
                        setModel(m);
                        setShowModelPicker(false);
                      }}
                      className={`block w-full text-left px-3 py-1.5 text-xs whitespace-nowrap transition-colors ${
                        model === m
                          ? "text-[var(--accent)] font-medium bg-[var(--accent-soft)]"
                          : "text-[var(--text-primary)] hover:bg-[var(--accent-soft)]"
                      }`}
                    >
                      {m}
                    </button>
                  ))}
                </div>
              )}
            </div>
            {/* Send button */}
            <button
              onClick={sendMessage}
              disabled={!input.trim() || isProcessing}
              className="p-2 bg-[var(--accent)] text-white rounded-lg hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed transition-all shadow-glow"
            >
              <Send className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Toolbar: Attach + Permission + Voice */}
        <div className="flex items-center justify-between mt-2">
          <div className="flex items-center gap-1">
            {/* Attach buttons */}
            {ATTACH_BUTTONS.map((btn) => (
              <div key={btn.type} className="relative">
                <button
                  onClick={() => {
                    if (btn.type === "file") {
                      fileInputRef.current?.click();
                    } else {
                      setShowAttachMenu(showAttachMenu === btn.type ? null : btn.type);
                    }
                  }}
                  className={`flex items-center gap-1 px-2 py-1 text-xs rounded-md transition-colors ${btn.color} hover:bg-[var(--accent-soft)]`}
                  title={`添加${btn.label}`}
                >
                  <btn.icon className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">{btn.label}</span>
                </button>
                {/* Dropdown menus */}
                {showAttachMenu === btn.type && (
                  <div className="absolute bottom-full left-0 mb-1 bg-[var(--bg-surface-strong)] border border-[var(--border-subtle)] rounded-lg shadow-glass py-1 z-20 min-w-[180px] max-h-[200px] overflow-y-auto">
                    <div className="px-3 py-1 text-[10px] text-[var(--text-muted)] uppercase tracking-wider font-medium">
                      选择{btn.label}
                    </div>
                    {btn.type === "expert" &&
                      (availableExperts.length > 0
                        ? availableExperts.map((exp: any) => (
                            <button
                              key={exp.id}
                              onClick={() =>
                                addAttachment({
                                  id: exp.id,
                                  type: "expert",
                                  name: exp.name || exp.id,
                                  icon: "🧑‍🏫",
                                })
                              }
                              className="block w-full text-left px-3 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--accent-soft)] transition-colors"
                            >
                              🧑‍🏫 {exp.name || exp.id}
                            </button>
                          ))
                        : <div className="px-3 py-2 text-xs text-[var(--text-muted)]">暂无可用专家</div>)}
                    {btn.type === "skill" &&
                      (availableSkills.length > 0
                        ? availableSkills.map((sk: any) => (
                            <button
                              key={sk.skill_id || sk.id}
                              onClick={() =>
                                addAttachment({
                                  id: sk.skill_id || sk.id,
                                  type: "skill",
                                  name: sk.name || sk.skill_id || sk.id,
                                  icon: "🔧",
                                })
                              }
                              className="block w-full text-left px-3 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--accent-soft)] transition-colors"
                            >
                              🔧 {sk.name || sk.skill_id || sk.id}
                            </button>
                          ))
                        : <div className="px-3 py-2 text-xs text-[var(--text-muted)]">暂无可用技能</div>)}
                    {btn.type === "connection" &&
                      (availableConnections.length > 0
                        ? availableConnections.map((kb: any) => (
                            <button
                              key={kb.name || kb.id}
                              onClick={() =>
                                addAttachment({
                                  id: kb.name || kb.id,
                                  type: "connection",
                                  name: kb.name || kb.id,
                                  icon: "🔗",
                                })
                              }
                              className="block w-full text-left px-3 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--accent-soft)] transition-colors"
                            >
                              🔗 {kb.name || kb.id}
                            </button>
                          ))
                        : <div className="px-3 py-2 text-xs text-[var(--text-muted)]">暂无可用连接</div>)}
                  </div>
                )}
              </div>
            ))}
            <input
              ref={fileInputRef}
              type="file"
              multiple
              className="hidden"
              onChange={handleFileSelect}
            />

            {/* Divider */}
            <div className="w-px h-4 bg-[var(--border-subtle)] mx-1" />

            {/* Permission control */}
            <div className="relative">
              <button
                onClick={() => setShowPermMenu(!showPermMenu)}
                className="flex items-center gap-1 px-2 py-1 text-xs rounded-md text-[var(--text-secondary)] hover:bg-[var(--accent-soft)] transition-colors"
                title="权限控制"
              >
                <Shield className="w-3.5 h-3.5" />
                <span>{currentPerm.icon} {currentPerm.label}</span>
              </button>
              {showPermMenu && (
                <div className="absolute bottom-full left-0 mb-1 bg-[var(--bg-surface-strong)] border border-[var(--border-subtle)] rounded-lg shadow-glass py-1 z-20 min-w-[200px]">
                  <div className="px-3 py-1 text-[10px] text-[var(--text-muted)] uppercase tracking-wider font-medium">
                    权限级别
                  </div>
                  {PERMISSION_LEVELS.map((p) => (
                    <button
                      key={p.id}
                      onClick={() => {
                        setPermission(p.id);
                        setShowPermMenu(false);
                      }}
                      className={`block w-full text-left px-3 py-1.5 text-xs transition-colors ${
                        permission === p.id
                          ? "text-[var(--accent)] font-medium bg-[var(--accent-soft)]"
                          : "text-[var(--text-primary)] hover:bg-[var(--accent-soft)]"
                      }`}
                    >
                      <span className="mr-1">{p.icon}</span>
                      <span className="font-medium">{p.label}</span>
                      <span className="ml-2 text-[var(--text-muted)]">{p.desc}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Divider */}
            <div className="w-px h-4 bg-[var(--border-subtle)] mx-1" />

            {/* Voice input */}
            <button

              title={isRecording ? "停止录音" : "语音输入（Whisper）"}
              onClick={toggleVoice}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-medium transition-all ${
                isRecording
                  ? "bg-red-500/20 text-red-400 animate-pulse"
                  : "hover:bg-[var(--accent-soft)] text-[var(--text-muted)]"
              }`}
            >
              <Mic size={14} />
              <span>{voiceStatus || (isRecording ? "录音中..." : "语音")}</span>
            </button>
          </div>

          <div className="flex items-center gap-3 text-[11px] text-[var(--text-muted)]">
            <span>Enter 发送 · Shift+Enter 换行</span>
            <span>{messages.length} 条消息</span>
          </div>
        </div>
      </div>
    </div>
  );
}
