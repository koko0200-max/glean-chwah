# 鎷鹃仐 GleanChwah 鈥?瀹夎鎸囧崡

> **鐗堟湰**: v0.7.0 | **鏈€鍚庢洿鏂?*: 2026-07-28

## 鐜瑕佹眰

| 杞欢 | 鐗堟湰瑕佹眰 | 璇存槑 |
|------|---------|------|
| Python | **3.12+** (鎺ㄨ崘 3.12.10) | 鏍稿績杩愯鏃?|
| Git | 浠绘剰鐗堟湰 | 鍏嬮殕浠撳簱 |
| pip | 闅?Python 鑷甫 | 鍖呯鐞嗗櫒 |

### 鍙€変緷璧?

| 缁勪欢 | 鐢ㄩ€?| 瀹夎鏂瑰紡 |
|------|------|---------|
| Node.js 20+ | 妗岄潰绔?UI (Electron) | `npm install` in `desktop/ui/` |
| ChromaDB | 鍚戦噺妫€绱?(RAG) | `pip install gleanchwah[heavy]` |
| pywinauto | Windows 妗岄潰鑷姩鍖?| `pip install pywinauto` |
| prometheus-client | 鐩戞帶鎸囨爣瀵煎嚭 | `pip install gleanchwah[security]` |

## 瀹夎姝ラ

### Windows

```batch
# 鏂瑰紡涓€: 涓€閿畨瑁?
cd glean-chwah
scripts\install.bat

# 鏂瑰紡浜? 鎵嬪姩瀹夎
cd glean-chwah
python -m venv .venv
.venv\Scripts\pip install --upgrade pip
.venv\Scripts\pip install -e .
```

### Linux / macOS

```bash
cd glean-chwah
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .
```

### 鍥藉唴缃戠粶鍔犻€?

```bash
# 浣跨敤娓呭崕闀滃儚 (鎺ㄨ崘)
pip install -e . -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 楠岃瘉瀹夎

```bash
# 1. 鐗堟湰妫€鏌?
gleanchwah --help          # 搴斿垪鍑?9 涓瓙鍛戒护
python -c "import gleanchwah; print(gleanchwah.__version__)"  # v0.7.0

# 2. 鎶€鑳芥鏌?
gleanchwah skills list     # 搴斿垪鍑?33 涓妧鑳?

# 3. Agent 妫€鏌?
gleanchwah agents list     # 搴斿垪鍑?8 涓缃?Agent
```

## 閰嶇疆 API Key

### 鏂瑰紡涓€: 鐜鍙橀噺

```bash
# 璁剧疆榛樿 Provider 鐨?Key (DeepSeek)
export GLEANCHWAH_DEEPSEEK_API_KEY=YOUR_DEEPSEEK_API_KEY

# 鎴栭€氱敤鍙橀噺
export GLEANCHWAH_LLM_API_KEY=YOUR_API_KEY
```

### 鏂瑰紡浜? config.json

```bash
gleanchwah config show      # 鏌ョ湅褰撳墠閰嶇疆
gleanchwah config set llm.provider deepseek
gleanchwah config set llm.api_key YOUR_API_KEY
```

## 渚濊禆娓呭崟

### 鏍稿績渚濊禆 (瀹夎鍗崇敤)

```
pydantic>=2.0        # 鏁版嵁楠岃瘉
httpx>=0.27           # HTTP 瀹㈡埛绔?(LLM API 璋冪敤)
fastapi>=0.100        # Web API 妗嗘灦
uvicorn>=0.20         # ASGI 鏈嶅姟鍣?
sqlalchemy>=2.0       # 鏁版嵁搴?ORM
cryptography>=41.0    # 鍔犲瘑 (JWT / 瀵嗙爜瀛樺偍)
jieba>=0.42           # 涓枃鍒嗚瘝 (鎼滅储/璁板繂)
python-jose>=3.3      # JWT 浠ょ墝绠＄悊
```

### 寮€鍙戜緷璧?(dev)

```bash
pip install gleanchwah[dev]
# 鈫?pytest + pytest-asyncio + pytest-cov + pytest-mock
```

### 閲嶉噺绾у彲閫?(heavy)

```bash
pip install gleanchwah[heavy]
# 鈫?statsmodels + prophet + chromadb + torch
```

## 鏁呴殰鎺掗櫎

| 鐥囩姸 | 瑙ｅ喅 |
|------|------|
| `No module named 'gleanchwah'` | 纭鍦ㄦ纭殑 venv 涓? `which python` 搴旀寚鍚?`.venv/` |
| `ModuleNotFoundError: jieba` | `pip install jieba` 鎴栭噸瑁?`pip install -e .` |
| pip 涓嬭浇瓒呮椂 | 浣跨敤闀滃儚: `pip install -e . -i https://pypi.tuna.tsinghua.edu.cn/simple` |
| Windows PermissionError | 涓嶈灏嗛」鐩斁鍦?C:\Program Files 涓?|
| `GLEANCHWAH_DEEPSEEK_API_KEY` 鏈敓鏁?| 鐜鍙橀噺璁剧疆鍚庨渶閲嶆柊鎵撳紑缁堢 |