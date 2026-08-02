# 鎷鹃仐 GleanChwah 鈥?蹇€熷叆闂?

> **5 鍒嗛挓浠庨浂鍒拌繍琛?*

## 绗竴姝? 瀹夎

```batch
# Windows (鎺ㄨ崘)
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah
scripts\install.bat
```

```bash
# Linux / macOS
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

## 绗簩姝? 閰嶇疆 API Key

```bash
# 璁剧疆 DeepSeek API Key (鍏嶈垂娉ㄥ唽: https://platform.deepseek.com)
# Windows:
set GLEANCHWAH_DEEPSEEK_API_KEY=YOUR_API_KEY

# Linux/macOS:
export GLEANCHWAH_DEEPSEEK_API_KEY=YOUR_API_KEY
```

## 绗笁姝? 鍚姩

```bash
# 浜や簰寮?Agent
gleanchwah run

# 鏌ョ湅鎵€鏈夊姛鑳?
gleanchwah --help      # 鎬诲府鍔?
gleanchwah skills list  # 33 涓唴缃妧鑳?
gleanchwah agents list  # 8 涓缃?Agent
gleanchwah kits list    # 6 涓笓瀹跺浠?
```

## 棣栨鍚姩寮曞 (Onboarding)

GleanChwah 鍐呯疆棣栨鍚姩寮曞娴佺▼銆備氦浜掑紡浼氳瘽涓細鑷姩寮曞锛?

```
1. Welcome                  鈫?娆㈣繋椤甸潰
2. Choose Provider          鈫?閫夋嫨 LLM 鎻愪緵鍟?(DeepSeek/OpenAI/Ollama/Local)
3. Enter API Key            鈫?杈撳叆 API Key (瀹夊叏瀛樺偍)
4. Test Connection          鈫?娴嬭瘯 LLM 杩炴帴
5. Choose Expert Kit        鈫?閫夋嫨涓撳濂椾欢 (鏁版嵁鍒嗘瀽/寮€鍙?鏂囨。)
6. Complete                 鈫?瀹屾垚璁剧疆
```

寮曞瀹屾垚鍚庣敓鎴愰厤缃枃浠?`config.json`锛屼笅娆″惎鍔ㄨ烦杩囧紩瀵笺€?

### 鎵嬪姩閰嶇疆 (璺宠繃寮曞)

```bash
gleanchwah config set llm.provider deepseek
gleanchwah config set llm.api_key YOUR_API_KEY
gleanchwah run
```

## 甯哥敤宸ヤ綔娴?

### 鏁版嵁鍒嗘瀽

```
> 鍒嗘瀽 data/sales.csv 鐨勮秼鍔垮苟鐢熸垚鍥捐〃
  鈫?Agent 璋冪敤 OLAP 寮曟搸 + 棰勬祴寮曟搸 + Chart 寮曟搸
  鈫?杈撳嚭 PNG 鍥捐〃 + 鍒嗘瀽鎶ュ憡
```

### 浠ｇ爜鐢熸垚

```
> 鐢?Python 鍐欎竴涓簱瀛橀娴嬪嚱鏁?
  鈫?Agent 璺敱鍒?coder 鈫?鐢熸垚浠ｇ爜 + 娴嬭瘯
```

### 鏂囨。鎾板啓

```
> 鏍规嵁涓婂懆閿€鍞暟鎹啓涓€浠藉懆鎶?
  鈫?Agent 鎼滅储璁板繂 鈫?妫€绱㈡暟鎹?鈫?鐢熸垚 Markdown
```

## 妗岄潰绔惎鍔?

```bash
# 鍚姩 API + UI
gleanchwah desktop

# 娴忚鍣ㄦ墦寮€
# http://localhost:8399
```

## 涓嬩竴姝?

- [瀹夎鎸囧崡](INSTALL.md) 鈥?璇︾粏渚濊禆涓庢晠闅滄帓闄?
- [鍏ㄦ櫙璇勬祴鎶ュ憡](PANORAMIC_DEEP_EVALUATION_v0.7.0_final.md) 鈥?1252 娴嬭瘯閫氳繃鐜?98%
- [娣卞害杩愯娴嬭瘎](RUNTIME_DEEP_EVALUATION_20260728.md) 鈥?鎬ц兘鍩哄噯 (FSM 0.018ms/娆?

## 甯歌闂

| 闂 | 绛旀 |
|------|------|
| 闇€瑕?GPU 鍚楋紵 | 涓嶉渶瑕併€侰PU 鍗冲彲杩愯锛孡LM 璋冪敤浜?API |
| 鏀寔鍝簺 LLM锛?| DeepSeek / OpenAI / Ollama / 鏈湴妯″瀷 |
| 鏁版嵁瀛樺偍鍦ㄥ摢閲岋紵 | 椤圭洰鐩綍涓?SQLite 鏂囦欢锛屽彲閰嶇疆鍒?PostgreSQL |
| 鍙互绂荤嚎浣跨敤鍚楋紵 | 閮ㄥ垎鍔熻兘 (闇€ Ollama 鏈湴妯″瀷) |
| 鏀寔澶氱敤鎴峰悧锛?| 鏀寔 (澶氱鎴?+ SSO) |