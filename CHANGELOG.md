---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 21bc74523c7f0e740247eab331cd9593_2b32e8148d8a11f1b8c1525400826444
    ReservedCode1: UaM3ImAgqEvht4n7pxHpGz9B5nPFEfbCjuX18VunVf0CusLCGd7yF7k9atP6tp8oZuh6Dx6TU+A0xCxpu7Pvvau3biih11scU4bb4pvwDijRgG7Gu9REsT3PuA4X1cZKMbXfth6JVWSVOOpFvLmI4pj3htTmpOBj+xGU9PdqHG7xah4pCOHFOzgmYdY=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 21bc74523c7f0e740247eab331cd9593_2b32e8148d8a11f1b8c1525400826444
    ReservedCode2: UaM3ImAgqEvht4n7pxHpGz9B5nPFEfbCjuX18VunVf0CusLCGd7yF7k9atP6tp8oZuh6Dx6TU+A0xCxpu7Pvvau3biih11scU4bb4pvwDijRgG7Gu9REsT3PuA4X1cZKMbXfth6JVWSVOOpFvLmI4pj3htTmpOBj+xGU9PdqHG7xah4pCOHFOzgmYdY=
---

# GleanChwah锛堟嬀閬楋級鍙樻洿璁板綍

> 椤圭洰鍦板潃锛歨ttps://gitee.com/koko0200/glean-chwah.git  
> 鏂囨。鏃ユ湡锛?026-08-01  
> 褰撳墠鐗堟湰锛歷0.9.3 | 鍏ㄧ▼鎻愪氦锛?0+ commits | 鏈€缁堟祴璇曪細1,325+44 passed

---

## v0.9.3 鍙戝竷鎽樿锛?026-08-01锛?

鍩轰簬 **glean-chwah 鐪熷疄浼佷笟鏁版嵁璁粌涓庢祴璇曟姤鍛?*锛堟禉姹熶腑璐㈢閬?25,577 鏂囦欢/31.94 GB锛?0 涓笟鍔℃帹鐞嗗満鏅紝鍔犳潈 7.68/10 鍒嗭級涓殑 12 鏉?IMP 鏀硅繘寤鸿锛岃繘琛岀郴缁熸€т唬鐮佸寮猴細

| 浼樺厛绾?| 缂栧彿 | 鏀硅繘椤?| 浜や粯鐗?|
|--------|------|--------|--------|
| 楂?| IMP-01 | Excel 澶ф枃浠舵祦寮忚鍙?鍒嗙墖 | `tools/data_loader.py` 鈥?ExcelStreamReader (openpyxl read_only, >50MB 鑷姩鍒嗙墖), CSVPaginatedReader (缂栫爜妫€娴? chunksize 鍒嗛〉), get_file_reader 璋冨害鍣?|
| 楂?| IMP-02 | 瑙嗛/闊抽鍐呭鎶藉彇 | `tools/media_processor.py` 鈥?extract_audio/extract_frames/get_media_metadata, ffmpeg/moviepy 鍙€変緷璧栦紭闆呴檷绾?|
| 楂?| IMP-03 | 璺ㄥ煙鍥犳灉鎺ㄧ悊閾?| `learning/reasoning/causal_chain.py` 鈥?CausalChainEngine 澶氳烦鎺ㄧ悊, EvidenceNode/CausalLink/ReasoningPath, create_enterprise_causal_chain 宸ュ巶鍑芥暟 |
| 楂?| IMP-04 | 100涓?琛?Excel 鍒嗛〉璇诲彇 | 鍚堝苟鍏?IMP-01 鈥?ExcelStreamReader.iter_shards() 鎸夎鍒嗛〉, openpyxl iter_rows + pandas chunked reading |
| 涓?| IMP-05 | 瓒嬪娍棰勬祴妯″瀷 | `learning/forecaster.py` 鈥?Forecaster (moving_average/linear_regression/exponential_smoothing/auto_forecast), ForecastResult 鍚疆淇″尯闂?|
| 涓?| IMP-06 | FTS5 绱㈠紩鎬ц兘浼樺寲 | `core/fts5_store.py` 鈥?LRU 鏌ヨ缂撳瓨, 50+鏉＄洰鑷姩 ANALYZE/OPTIMIZE, add_chunks_batch 浜嬪姟鎺у埗 |
| 涓?| IMP-07 | 寮傚父妫€娴嬬畻娉?| `learning/anomaly_detector.py` 鈥?AnomalyDetector (detect_3sigma/detect_iqr/detect_multi), Anomaly/AnomalyResult |
| 涓?| IMP-08 | PPT/PPTX 鍥剧墖 OCR | `tools/ppt_ocr.py` 鈥?extract_images_from_pptx/ocr_images/extract_and_ocr_pptx, python-pptx + pytesseract 鍙€変緷璧?|
| 浣?| IMP-09 | 琛屼笟鏈璇嶅吀 | `data/industry_terms/pipe_manufacturing.json` 鈥?16 鏈, term_lookup/term_explain/search_terms/list_categories |
| 浣?| IMP-10 | DWG CAD 鍏冩暟鎹В鏋?| `tools/cad_parser.py` 鈥?parse_dwg_metadata (鏂囦欢澶寸増鏈娴? Julian 鏃ユ湡杞崲), batch_parse_cad_files, libredwg 鍙€変緷璧?|
| 浣?| IMP-11 | 鐭ヨ瘑鍥捐氨鍙鍖?| `rag/knowledge_graph.py` 鈥?KnowledgeGraph (鑺傜偣/杈?鏉冮噸), Graphviz DOT 瀵煎嚭, create_pipe_manufacturing_graph 宸ュ巶鍑芥暟 |
| 浣?| IMP-12 | AZW3 鐢靛瓙涔︽牸寮忚В鏋?| `tools/ebook_parser.py` 鈥?parse_ebook_metadata/extract_ebook_text/get_supported_formats, mobi 搴撳彲閫変緷璧?|

**v0.9.3 琛ュ厖鏇存柊 鈥?CSV 澶ф暟鎹祴璇曟敼杩涳紙2026-08-01锛?*

鍩轰簬 **CSV 澶ф暟鎹寮忔祴璇曟姤鍛?*锛?7 涓?CSV锛?.59 GB锛?277 涓囪锛?76.38 浜垮厓锛変腑鐨?4 鏉℃敼杩涘缓璁細

| 浼樺厛绾?| 缂栧彿 | 鏀硅繘椤?| 浜や粯鐗?|
|--------|------|--------|--------|
| 楂?| IMP-13 | CSV 澶磋嚜鍔ㄨ瘑鍒笌鑷€傚簲鏄犲皠 | `tools/data_loader.py` 鈥?detect_csv_header_lang() 涓?鑻辨枃妫€娴? auto_map_columns() 18 椤硅嫳鈫掍腑鏄犲皠琛?(ZBMC鈫掓€婚儴鍚嶇О, FH鈫掑彂璐у熀鍦?绛?, 鏄犲皠鏃ュ織杈撳嚭 |
| 涓?| IMP-14 | Parquet/Arrow 鏍煎紡鏀寔 | `tools/data_loader.py` 鈥?csv_to_parquet() 娴佸紡鎵归噺杞崲 (snappy/gzip/zstd), read_parquet() 鍒楅€夋嫨+琛岃繃婊? detect_preferred_format() 鏍煎紡鑷姩妫€娴? pyarrow 浼橀泤闄嶇骇 |
| 涓?| IMP-15 | 澶氳繘绋嬪苟琛屾壂鎻?| `tools/data_loader.py` 鈥?parallel_scan() multiprocessing.Pool, 鑷姩 CPU 妫€娴? 鐙珛 worker 娴佸紡 Counter 鍚堝苟, --parallel CLI 寮€鍏?|
| 浣?| IMP-16 | 鍏ㄩ噺寮傚父妫€娴嬫ā寮?| `learning/anomaly_detector.py` 鈥?full_scan_3sigma() (Welford 鍦ㄧ嚎缁熻绠楁硶), full_scan_iqr() (鍒嗗潡缁熻), full_scan_mode 鍙傛暟鍚戝悗鍏煎, Iterator 杈撳叆鏀寔 |

**浠ｇ爜璐ㄩ噺**锛?
- 鏂板 25 涓崟鍏冩祴璇曪紙`tests/test_imp_improvements.py`锛夛紝鍏ㄩ儴閫氳繃

**浠ｇ爜璐ㄩ噺**锛?
- 鎵€鏈夋柊妯″潡锛氱被鍨嬫敞瑙?100%銆乨ocstring 瑕嗙洊銆丷uff/mypy 鍏煎
- 鏂板 44 涓崟鍏冩祴璇曪紙`tests/test_imp_improvements.py`锛夛紝鍏ㄩ儴閫氳繃
- 鍙€変緷璧栧湪 `requirements.txt` 涓互 `[optional]` 鏍囪
- `tools/__init__.py` / `learning/__init__.py` / `rag/__init__.py` 瀵煎嚭鍚屾鏇存柊

**bugfix**锛?
- `learning/reasoning/causal_chain.py`: 淇 `list[list[CausalLink]]]` 璇硶閿欒锛堝浣欏彸鎷彿锛?
- `tools/media_processor.py`: 娣诲姞 `media_check_capabilities` 鍒悕浠ュ吋瀹?`__init__.py` 瀵煎叆
- `tools/ppt_ocr.py`: 娣诲姞 `ppt_check_capabilities` 鍒悕
- `tools/cad_parser.py`: 娣诲姞 `cad_check_capabilities` 鍒悕
- `tools/ebook_parser.py`: 娣诲姞 `ebook_check_capabilities` 鍒悕

---

## v0.9.2 鍐呴儴閮ㄧ讲涓庡唴娴嬪氨缁€ф敼閫狅紙2026-07-30锛?

闈㈠悜鍐呴儴閮ㄧ讲鍜屽唴娴嬪満鏅殑鍏ㄩ潰鏀归€狅紝淇6椤筆0闃诲闂銆?椤筆1閲嶈闂鍜?椤筆2寤鸿椤广€?

### P0 闃诲椤逛慨澶?

| 淇敼椤?| 璇︽儏 |
|--------|------|
| Helm Chart闀滃儚鐗堟湰 | `0.7.0` 鈫?`0.9.2`锛屾ā鍨嬪悕 `deepseek-chat` 鈫?`deepseek-v4-flash` |
| 鎵嬪姩杩佺ЩDDL琛ュ叏 | 鏂板 `org_members` 鍜?`schema_registry` 寤鸿〃閫昏緫 |
| Dockerfile澶氶樁娈垫瀯寤?| Stage1: `node:20-alpine` 鏋勫缓React鍓嶇 鈫?Stage2: `python:3.12-slim` 杩愯鏃?|
| Dockerfile杩愯鏃堕粯璁?| `GLEANCHWAH_API_HOST=0.0.0.0` + `GLEANCHWAH_LOG_JSON=true` |
| PostgreSQL/Grafana瀵嗙爜 | 绉婚櫎涓嶅畨鍏ㄩ粯璁ゅ€硷紝寮哄埗閫氳繃鐜鍙橀噺璁剧疆锛坄${VAR:?error}`锛?|
| CORS瀹夊叏璀﹀憡 | headless妯″紡浣跨敤`*`鏃惰緭鍑篧ARNING锛屾彁閱掕缃甡GLEANCHWAH_CORS_ORIGINS` |

### P1 閲嶈椤逛慨澶?

| 淇敼椤?| 璇︽儏 |
|--------|------|
| 鍓嶇API鍦板潃鍙厤缃?| `VITE_API_PROXY_TARGET` + `VITE_API_BASE_URL` 鐜鍙橀噺 |
| 鍐呮祴.env妯℃澘 | 鏂板 `deploy/env.internal-test.example`锛圫SO Mock/鍏抽棴瀛︿範寰幆/璇︾粏閰嶇疆璇存槑锛?|
| 鏃ュ織JSON妯″紡 | `GLEANCHWAH_LOG_JSON` 鐜鍙橀噺鎺у埗 |
| 绠＄悊鍛樺瘑鐮佽緭鍑?| 棣栨鐢熸垚鏃惰緭鍑哄埌stdout锛堜究浜庡唴娴嬭幏鍙栵級 |
| Swagger UI鍙帶 | `GLEANCHWAH_ENABLE_DOCS` 鐜鍙橀噺锛堢敓浜ц0鍏抽棴锛?|

### P2 寤鸿椤逛慨澶?

| 淇敼椤?| 璇︽儏 |
|--------|------|
| OpenAPI URL鍔ㄦ€佸寲 | `GLEANCHWAH_OPENAPI_SERVER_URL` / `GLEANCHWAH_OPENAPI_SERVER_DESC` |
| 灏辩华鎺㈤拡PG妫€鏌?| `_check_postgresql()` 妫€鏌ostgreSQL杩炴帴鐘舵€?|
| Nginx瀹夊叏澶?| 娣诲姞 `Content-Security-Policy` + `Permissions-Policy` |
| Prompt闃叉姢闃堝€?| `GLEANCHWAH_PROMPT_GUARD_THRESHOLD` 鍙厤缃紙榛樿0.7锛?|
| env.example琛ュ叏 | 鏂板 API_HOST/LOG_JSON/ENABLE_DOCS/PROMPT_GUARD_THRESHOLD 绛夎鏄?|

### 楠岃瘉缁撴灉

- 鍓嶇鏋勫缓锛氣渽 1549妯″潡锛?.25s
- 瀹夊叏娴嬭瘯锛氣渽 38 passed, 2 xfailed
- PromptGuard锛氣渽 姝ｅ父/娉ㄥ叆杈撳叆鍧囨纭瘑鍒?
- 鏁版嵁搴撹縼绉伙細鉁?4寮犺〃锛坥rgs, users, org_members, schema_registry锛?
- Ruff lint锛堟湰娆′慨鏀规枃浠讹級锛氣渽 All checks passed

## v0.9.1 鍙戝竷鎽樿锛?026-07-29锛?

鍩轰簬 **v0.9.0 鐪熷疄杩愯璇勬祴**锛?,325 鐢ㄤ緥锛夊彂鐜扮殑闂淇 + 鍚庣画璐ㄩ噺鍔犲浐锛?

| 闂 | 淇 |
|------|------|
| `pyproject.toml` / `__version__` 涓?v0.9.1 tag 涓嶄竴鑷?| 鍚屾鍗囬檷涓?0.9.1 |
| `gleanchwah/enterprise/sso.py::_StateStore` 缂?`__contains__` / `__getitem__` / `__setitem__` / `clear` | 琛ラ綈 4 涓?dunder 鏂规硶 |
| `gleanchwah/enterprise/billing_routes.py` / `sso_routes.py` `Depends(require_permission(...))` 鍙屽寘瑁?| 鏀逛负鐩存帴璋冪敤 `require_permission(...)` |
| 13 澶?skipped 娴嬭瘯 | 娓呯悊涓?8 椤瑰悎娉曡烦杩?+ 3 椤?xfail锛堝姛鑳藉€?瀹夊叏鍊鸿拷韪級+ 1 椤瑰疄闄呰繍琛岃捣杩?|
| README.md "鍒嗘瀽寮曟搸" 琛?/ 鏂囦欢鏁板綍鍏ヤ贡鐮侊紙`钄燻 / `涓€`锛?| 瀹炴祴鏇挎崲涓?`~5,100` / `27` |
| 鏃犲彂甯冨墠鍗＄偣 | 鏂板 `scripts/release_gate.py`锛? 閬撻棬绂侊級 |

娴嬭瘯缁撹锛?,325 collected / 1,317 passed / 8 skipped / 0 failed锛坸 涓嶈鍏ワ級銆?

## v0.9.0 鍙戝竷鎽樿锛?026-07-29锛?

鏈鍙戝竷鍩轰簬銆奊leanChwah v0.8.0 娣卞害鍏ㄦ櫙璇勬祴鎶ュ憡銆婸0鈥揚3 鍏ㄩ噺淇锛屽苟瀵逛粨搴撲簲澶ф澘鍧楄繘琛屾繁鍖栨墦纾ㄣ€?

| 鏉垮潡 | 鍏抽敭浜や粯 |
|------|----------|
| P0/P1 淇 | 鐗堟湰鍙风粺涓€ 0.9.0銆丷EADME 寰芥爣鏇存柊銆佹闈㈢ UI 鏂囨。銆丏ockerfile.api銆佺粺涓€ API 鍏ュ彛 `gleanchwah/api.py`銆佹€ц兘鍩哄噯 `benchmarks/run.py` |
| P2 澧炲己 | LangFuse/Phoenix 鍙娴嬫€ч€傞厤灞傘€丼DK `serve_api()` 渚挎嵎鍏ュ彛銆佺ぞ鍖鸿繍钀ヤ笌娴嬭瘯褰掓。娌荤悊 |
| P3 鎵╁睍 | 12 涓?LLM Provider锛堟柊澧?Claude/Gemini锛夈€佷簯绔?绉诲姩绔摑鍥俱€佽础鐚€呭闀挎寚鍗?|
| 鍏ㄦ澘鍧楁繁鍖?| ROADMAP 鏇存柊鍒?v0.9.0銆乵kdocs 娉ㄥ唽鏂板椤甸潰銆侀」鐩厓鏁版嵁涓€鑷存€?|

---

## 鐩綍

- [涓€銆佸師濮嬮」鐩紙AI 杈呭姪鐢熸垚锛塢(#涓€鍘熷椤圭洰ai-杈呭姪鐢熸垚)
- [浜屻€佹繁搴︽墦纾ㄩ樁娈礭(#浜屾繁搴︽墦纾ㄩ樁娈?
- [涓夈€丳0 绾ч棶棰樹慨澶峕(#涓塸0-绾ч棶棰樹慨澶?
- [鍥涖€丳1 绾ч棶棰樹慨澶峕(#鍥沺1-绾ч棶棰樹慨澶?
- [浜斻€丳2 绾ч棶棰樹慨澶峕(#浜攑2-绾ч棶棰樹慨澶?
- [鍏€佺湡瀹?API 璋冭瘯](#鍏湡瀹?api-璋冭瘯)
- [涓冦€丗TS5 鏌ヨ鍑€鍖栭噸鏋刔(#涓僨ts5-鏌ヨ鍑€鍖栭噸鏋?
- [鍏€佸叏閲忎唬鐮佸簱妫€鏌ヤ笌淇](#鍏叏閲忎唬鐮佸簱妫€鏌ヤ笌淇)
- [涔濄€佹枃妗ｄ慨姝ｏ紙涓夎疆锛塢(#涔濇枃妗ｄ慨姝ｄ笁杞?
- [鍗併€佺郴缁熸€ф繁搴﹀鏌(#鍗佺郴缁熸€ф繁搴﹀鏌?
- [鍗佷竴銆丳0-P3 鍏ㄩ噺淇](#鍗佷竴p0-p3-鍏ㄩ噺淇)
- [鍗佷簩銆佽法骞冲彴鍏煎鎬т笌娴嬭瘯绋冲畾鍖朷(#鍗佷簩璺ㄥ钩鍙板吋瀹规€т笌娴嬭瘯绋冲畾鍖?
- [鍗佷笁銆佷骇鍝佽鏄庝功](#鍗佷笁浜у搧璇存槑涔?
- [鍗佸洓銆佺涓€闃舵锛歎I 鏋勫缓涓庡悗绔泦鎴怾(#鍗佸洓绗竴闃舵ui-鏋勫缓涓庡悗绔泦鎴?
- [鍗佷簲銆佺浜岄樁娈碉細瀛︿範寰幆绔埌绔獙璇乚(#鍗佷簲绗簩闃舵瀛︿範寰幆绔埌绔獙璇?
- [鍗佸叚銆佺涓夐樁娈碉細浼佷笟閫傞厤](#鍗佸叚绗笁闃舵浼佷笟閫傞厤)
- [鍗佷竷銆佺鍥涢樁娈碉細SaaS 灏辩华](#鍗佷竷绗洓闃舵saas-灏辩华)
- [闄勫綍锛氭彁浜よ褰曠储寮昡(#闄勫綍鎻愪氦璁板綍绱㈠紩)

---

## 涓€銆佸師濮嬮」鐩紙AI 杈呭姪鐢熸垚锛?

**鏃堕棿鑼冨洿**锛氶」鐩垵濮嬬増鏈嚦璇勪及鍓? 
**鐗堟湰**锛歷0.1.0 鈫?v0.4.0  
**浠ｇ爜瑙勬ā**锛氱害 40,000 琛?Python / 211 涓枃浠?

| Commit | 鍐呭 |
|--------|------|
| `2b7a9f8` | CowAgent v0.1.0 鈥?27 skills, 41 API endpoints, Electron shell |
| `436286c` | 缇庡寲 README: Gitee 寰界珷 + 鏇存柊缁熻鏁版嵁 + 鏂版灦鏋勫浘 |
| `65a6c65` | 淇 Windows npm install 澶辫触 + 鍔犲浐 .gitignore |
| `0bccf73` | 淇 install-deps 鍒嗙粍鍚?(heavy鈫抦l vector) |
| `b493cf2` | 淇 Electron 鎵撳寘 build:electron 澶辫触锛堝浐瀹?electron 33.4.11 + 琛?author + 澹版槑 electronVersion锛?|
| `d9983dd` | 鏂板 install-deps heavy 鍒悕骞朵慨姝?README 鐢ㄦ硶 |
| `78dbe08` | 淇 P0 issues identified in evaluation |
| `5eab753` | 鏇存柊璇勬祴鎶ュ憡 鈥?鏍囪 P0 淇瀹屾垚, 61/61 tests green |
| `aa4cfba` | 璺宠繃 electron-builder 鐢熶骇渚濊禆瀹夎浠ラ伩鍏嶆竻鐞?app-builder-bin |
| `f4ca440` | 绾跨▼瀹夊叏 + RLock 姝婚攣 + FTS5 DELETE + 娣卞害娴嬭瘯 (96 cases) |
| `7fa38b3` | 淇 5 涓?P0 NameError + 琛ュ厖璇勬祴鎶ュ憡鍜屾繁搴︽祴璇曞浠?|
| `b337533` | 浠ｇ爜璐ㄩ噺浼樺寲 鈥?瀹¤鎶ュ憡鍏ㄩ儴鏀硅繘椤?|
| `597105c` | cli.py + api.py 杩佺Щ鍒?bootstrap() |
| `9dae6d3` | v0.1.1 娴佸紡杈撳嚭 (SSE) |
| `4c68a5b` | v0.1.2 Token 璁℃暟 |
| `149e9c4` | v0.2.0 缁熶竴涓氬姟鏁版嵁搴?(business.db) |
| `428c94b` | v0.3.0 涓枃瀛椾綋 + FTS5 CJK 鍒嗚瘝 |
| `42b1065` | v0.3.0 鏀跺熬 鈥?API 璁よ瘉 + DI 娉ㄥ叆鐐?+ npm 娓呯悊 |
| `90cc477` | 閲嶅懡鍚嶉」鐩负鏅鸿垷锛圸hizhou锛夊苟淇 Bug |
| `22f8e95` | 3 critical bugs + full evaluation report |
| `4be2b3b` | 淇涓や釜 P0 娴嬭瘯闂 + 娓呯悊缁撴瀯鎬ф崯鍧忕殑寮冪敤娴嬭瘯鏂囦欢 |
| `12aae47` | Major UI upgrade reaching WorkBuddy 80% maturity |
| `f5fc051` | 椤圭洰姝ｅ紡鏇村悕 鈥?CowAgent(cower) 鈫?鏅鸿垷/Zhizhou |
| `19ed9bf` | v0.4.0 鈥?鍏?8 闃舵浜や粯瀹屾垚 |
| `293eb89` | P1-P3 琛ュ畬: 鍒楀悕鍙厤 + 璇煶妯″潡 + DAG 鎺ュ叆 + CI 淇 |
| `35dce1f` | v0.5.0 寮€鍙戣矾绾垮浘 鈥?澶氱敤鎴蜂簯绔紒涓氱増 |
| `0e2df82` | Phase 9: 澶氱鎴锋灦鏋?鈥?鐢ㄦ埛绯荤粺 + 缁勭粐 + 闅旂 + PG + Rate Limit |
| `fb92399` | Phase 10: 鍗忎綔涓庡叡浜?鈥?鎶€鑳藉競鍦?+ 鍏变韩璁板繂 + Agent 妯℃澘 + 鍗忎綔闈㈡澘 |
| `680e34b` | Phase 11: 浼佷笟鍔熻兘 鈥?SSO + 瀹¤瀵煎嚭 + 璁¤垂 + 澶囦唤 + Webhook |
| `c42e6b1` | 鍚堣鏂囨。 + 渚濊禆閿佸畾 + CI 娴佹按绾?|
| `4225c41` | 椤圭洰瀹屾暣寮€鍙戞枃妗?PROJECT_MASTER_DOC.md |
| `4d6c679` | 鍛藉悕缁熶竴涓烘嬀閬?GleanChwah) + GEP 鑷繘鍖栧紩鎿?+ 椤圭洰鏂囨。浣撶郴 |
| `4027fcf` | 鏂板 gleanchwah evolve 鑷垜璋冩暀鍛戒护锛圙EP+Nudge+鏈湴灏忔ā鍨嬶級 |
| `e5d29a5` | 鐪熷疄鎸囨爣椹卞姩杩涘寲 鈥?evolve 鍏堝疄闄呰繍琛屾妧鑳芥祴鐪熷疄鎸囨爣 |
| `ebbf005` | Phase 琛ュ叏 鈥?MCP 閫傞厤鍣?+ Speculative Planner + UIA + AppAgent + PiP/鍚屾/Sana + PIA 鏂囨。 + tag v0.4.0 |
| `68fa0c5` | P1 娓呮壂 + 鐪熷疄楠岃瘉 |
| `acac4cc` | except:pass 娓呴浂 鈥?37 澶勫叏閮?鈫?logger.debug |
| `644d552` | address all 11 improvement items from v0.4.0 deep evaluation |
| `601f898` | Merge remote-tracking branch 'origin/master' |
| `0437db5` | execute senior-dev 搂5 follow-ups 鈥?plugin merge, lifecycle auto-audit, blocking pip-audit |
| `9d84ab1` | 搂5.5 shell-free hardened subprocess + 搂5.6 Electron code-signing config |
| `c891ab7` | 浠ｇ爜璐ㄩ噺鎻愬崌 鈥?P2/P3 鏁存敼 (13鈫? 闀垮嚱鏁? |

**鍒濆璇勪及缁撹**锛氳瘎鍒?5.4/10锛屾鏋剁粨鏋勫畬鏁翠絾瀛樺湪 SQL 娉ㄥ叆銆佸懡鍚嶆贩涔便€侀噸澶嶄唬鐮併€佸畨鍏ㄧ己闄风瓑 34 椤归棶棰樸€?

---

## 浜屻€佹繁搴︽墦纾ㄩ樁娈?

**鏃堕棿鑼冨洿**锛氱敤鎴峰彂璧锋繁搴︽墦纾ㄨ姹? 
**鐩爣**锛欳I 淇銆佷粨搴撴竻鐞嗐€佸懡鍚嶇粺涓€銆丷EADME 閲嶅啓銆佹繁搴﹀鏌?

| Commit | 鍐呭 |
|--------|------|
| `d46b8e9` | 娣卞害鎵撶（ 鈥?CI 淇 + 浠撳簱娓呯悊 + 鍛藉悕缁熶竴 + README 閲嶅啓 + 娣卞害瀹℃煡鎶ュ憡 |

**涓昏鍙樻洿**锛?

- 淇 CI 娴佹按绾块厤缃紝纭繚鎸佺画闆嗘垚鍙繍琛?
- 娓呯悊浠撳簱涓殑鍐椾綑鏂囦欢鍜屾棤鏁堥厤缃?
- 缁熶竴椤圭洰鍛藉悕涓恒€屾嬀閬?(GleanChwah)銆嶏紝娑堥櫎 CowAgent/Zhizhou 绛夊巻鍙查仐鐣欏悕绉?
- 鍏ㄩ潰閲嶅啓 README 鏂囨。
- 鐢熸垚娣卞害瀹℃煡鎶ュ憡锛岃鐩?16 涓瘎浼扮淮搴?

---

## 涓夈€丳0 绾ч棶棰樹慨澶?

**涓ラ噸绾у埆**锛歅0锛堝畨鍏?鍔熻兘鎬ч樆鏂級  
**闂鏁?*锛? 椤?

| Commit | 鍐呭 |
|--------|------|
| `8eb36c8` | fix(P0): 淇 SQL 娉ㄥ叆椋庨櫓 + 鎶€鑳藉悕涓嶄竴鑷?+ 鎶€鑳芥敞鍐岄仐婕?|

**淇璇︽儏**锛?

| 闂缂栧彿 | 闂鎻忚堪 | 淇鏂规 |
|---------|---------|---------|
| P0-1 | SQL 鐢熸垚鍣ㄦ湭瀵硅〃鍚嶅仛鐧藉悕鍗曟牎楠岋紝瀛樺湪 SQL 娉ㄥ叆椋庨櫓 | 鏂板 `validate_schema_access()` 鏂规硶锛屽熀浜庣櫧鍚嶅崟鏍￠獙鎵€鏈夎〃鍚嶈闂?|
| P0-2 | 鎶€鑳芥敞鍐屽悕涓庢枃浠跺悕涓嶄竴鑷达紝瀵艰嚧鎶€鑳芥棤娉曟纭姞杞?| 缁熶竴鎶€鑳芥敞鍐屽悕涓庢枃浠跺悕锛屼慨澶嶆妧鑳芥敞鍐岄仐婕忛棶棰?|

---

## 鍥涖€丳1 绾ч棶棰樹慨澶?

**涓ラ噸绾у埆**锛歅1锛堟€ц兘/鍙潬鎬э級  
**闂鏁?*锛? 椤?

| Commit | 鍐呭 |
|--------|------|
| `313c935` | refactor(P1): 娑堥櫎閲嶅浠ｇ爜 + httpx 杩炴帴姹犲鐢?+ 娌欑闄嶇骇鍛婅鍗囩骇 |

**淇璇︽儏**锛?

| 闂缂栧彿 | 闂鎻忚堪 | 淇鏂规 |
|---------|---------|---------|
| P1-1 | 澶氬閲嶅鐨?HTTP 瀹㈡埛绔垱寤轰唬鐮侊紝鏈鐢ㄨ繛鎺ユ睜 | 鎶藉彇鍏叡 httpx.Client 瀹炰緥锛屽叏椤圭洰澶嶇敤杩炴帴姹?|
| P1-2 | 娌欑闄嶇骇鏃堕潤榛樺垏鎹紝鏃犲憡璀︽棩蹇?| 闄嶇骇鏃惰緭鍑?WARNING 绾у埆鏃ュ織锛岃褰曢檷绾у師鍥犲拰褰卞搷鑼冨洿 |
| P1-3 | 浠ｇ爜閲嶅锛歴kills 娉ㄥ唽閫昏緫鍦ㄥ澶勯噸澶嶅疄鐜?| 缁熶竴娉ㄥ唽鍏ュ彛锛屾秷闄ら噸澶嶄唬鐮?|

---

## 浜斻€丳2 绾ч棶棰樹慨澶?

**涓ラ噸绾у埆**锛歅2锛堟灦鏋?瀹夊叏鍔犲浐锛? 
**闂鏁?*锛? 椤?

| Commit | 鍐呭 |
|--------|------|
| `f14b6fd` | feat(P2): RBAC 鏉冮檺鐭╅樀 + 璇箟璺敱 + 瀛︿範寰幆楠岃瘉 + 鏁版嵁搴撶骇 RLS |

**淇璇︽儏**锛?

| 闂缂栧彿 | 闂鎻忚堪 | 淇鏂规 |
|---------|---------|---------|
| P2-1 | 缂哄皯 RBAC 鏉冮檺鐭╅樀锛岃鑹?璧勬簮-鎿嶄綔鏃犵粺涓€瀹氫箟 | 鏂板 `security/rbac.py`锛屽畾涔?4 绾ц鑹诧紙admin/operator/viewer/anonymous锛壝?10 璧勬簮 脳 4 鎿嶄綔鐨勬潈闄愮煩闃碉紝deny-by-default |
| P2-2 | 缂哄皯璇箟璺敱锛屾墍鏈夎姹傝蛋鍚屼竴澶勭悊璺緞 | 鏂板璇箟璺敱妯″潡锛屾寜鎰忓浘鍒嗗彂鍒颁笉鍚屽鐞嗗櫒 |
| P2-3 | 瀛︿範寰幆缂哄皯楠岃瘉鏈哄埗 | 鏂板瀛︿範寰幆绔埌绔獙璇佽剼鏈紝5 鍦烘櫙瑕嗙洊 |
| P2-4 | 澶氱鎴锋暟鎹殧绂讳粎闈犲簲鐢ㄥ眰杩囨护锛岀己灏戞暟鎹簱绾?RLS | 鏂板 `multi_tenant/rls.py`锛屽熀浜?SQLite 瑙嗗浘瀹炵幇琛岀骇瀹夊叏 |

---

## 鍏€佺湡瀹?API 璋冭瘯

**鐩爣**锛氫娇鐢?DeepSeek API 杩涜鐪熷疄 LLM 璋冪敤楠岃瘉锛屽彂鐜板苟淇杩愯鏃?bug  
**API Key**锛歚YOUR_DEEPSEEK_API_KEY`锛堢敤鎴锋彁渚涚殑涓存椂瀵嗛挜锛? 
**楠岃瘉杞**锛?5 杞紝鏈€缁?100% 閫氳繃

| Commit | 鍐呭 |
|--------|------|
| `1713bca` | fix(debug): 鐪熷疄 API 璋冭瘯淇 鈥?妯″瀷鍚?FTS5/鎶€鑳藉悕/楠岃瘉鑴氭湰 |
| `83fcfe6` | v0.4.0 鐢熶骇鍖栨帹杩?鈥?鍚屾 Hub + 鎶€鑳藉競鍦?API + P2/P3 娓呴浂 |

**鍙戠幇骞朵慨澶嶇殑 4 涓?Bug**锛?

| Bug | 闂鎻忚堪 | 淇鏂规 |
|-----|---------|---------|
| 妯″瀷鍚嶉敊璇?| 浠ｇ爜涓‖缂栫爜鏃фā鍨嬪悕 `deepseek-coder`锛孉PI 宸叉洿鏂颁负 `deepseek-chat` | 鍏ㄩ噺鏇挎崲 31 澶勬棫妯″瀷鍚?|
| FTS5 鐗规畩瀛楃 | FTS5 鏌ヨ鏈浆涔夌壒娈婂瓧绗︼紝瀵艰嚧鏌ヨ澶辫触 | 鏂板鐗规畩瀛楃杩囨护瑙勫垯 |
| 鎶€鑳藉悕涓嶅尮閰?| 娉ㄥ唽鐨勬妧鑳藉悕涓庡疄闄呰皟鐢ㄥ悕涓嶄竴鑷?| 缁熶竴鎶€鑳藉悕鏄犲皠 |
| 楠岃瘉鑴氭湰缂哄け | 鏃犵鍒扮楠岃瘉鑴氭湰 | 鏂板 `scripts/verify_api.py` |

---

## 涓冦€丗TS5 鏌ヨ鍑€鍖栭噸鏋?

**鐩爣**锛氶噸鏋?FTS5 鍏ㄦ枃鎼滅储鐨勬煡璇㈠噣鍖栭€昏緫锛屼粠榛戝悕鍗曟ā寮忓崌绾т负鐧藉悕鍗曟ā寮? 
**Commit**锛歚56017e1`

| 鍙樻洿椤?| 鏃ф柟妗?| 鏂版柟妗?|
|--------|--------|--------|
| 杩囨护绛栫暐 | 榛戝悕鍗曪紙閫愪釜鎺掗櫎鍗遍櫓瀛楃锛?| 鐧藉悕鍗曪紙浠呭厑璁稿畨鍏ㄥ瓧绗︼級 |
| 鐭鍖呰９ | 鏃?| `phrase-wrap`锛氭煡璇㈣瘝鐢ㄥ弻寮曞彿鍖呰９ |
| 娴嬭瘯瑕嗙洊 | 鏃犵嫭绔嬫祴璇?| 25 涓笓椤规祴璇?|

---

## 鍏€佸叏閲忎唬鐮佸簱妫€鏌ヤ笌淇

**鐩爣**锛氬 223 涓?Python 鏂囦欢杩涜鍏ㄩ噺闈欐€佹鏌? 
**Commit**锛歚49bd696`, `e3542f0`, `5b1a84e`

| 妫€鏌ョ淮搴?| 鍙戠幇闂鏁?| 淇鏂瑰紡 |
|---------|-----------|---------|
| 鏃фā鍨嬪悕娈嬬暀 | 31 澶?| 鍏ㄩ噺鏇挎崲涓?`deepseek-chat` |
| 瀵煎叆閿欒 | 5 澶?| 淇瀵煎叆璺緞 |
| 鏈娇鐢ㄥ彉閲?| 8 澶?| 娓呯悊鎴栨爣璁?|
| 绫诲瀷娉ㄨВ缂哄け | 12 澶?| 琛ュ厖绫诲瀷娉ㄨВ |

---

## 涔濄€佹枃妗ｄ慨姝ｏ紙涓夎疆锛?

**鐩爣**锛氫慨姝?README 鍜岄」鐩枃妗ｄ腑鐨勯敊璇暟鎹€佽繃鏃舵弿杩板拰涓嶄竴鑷村唴瀹?

| 杞 | Commit | 鑼冨洿 | 淇鏁?|
|------|--------|------|--------|
| 绗竴杞?| `92cf99d` | README 鍏ㄩ潰淇 | 14 澶?|
| 绗簩杞?| `eacf652` | 14 涓枃妗ｆ枃浠?| 27 澶?|
| 绗笁杞?| `0546ee2` | 7 涓枃妗ｆ枃浠?| 21 澶?|
| **鍚堣** | 鈥?| 鈥?| **62 澶?* |

---

## 鍗併€佺郴缁熸€ф繁搴﹀鏌?

**鐩爣**锛氫粠 16 涓淮搴﹀椤圭洰杩涜绯荤粺鎬ф繁搴﹀鏌? 
**Commit**锛歚fd24e5b`, `1addfd6`

**瀹℃煡缁村害涓庤瘎鍒?*锛?

| 缁村害 | 璇勫垎 | 澶囨敞 |
|------|------|------|
| 鏋舵瀯璁捐 | 7/10 | 鍒嗗眰娓呮櫚锛屾ā鍧楄В鑰﹀悎鐞?|
| 浠ｇ爜璐ㄩ噺 | 6/10 | 瀛樺湪閲嶅浠ｇ爜鍜岄暱鍑芥暟 |
| 娴嬭瘯瑕嗙洊 | 7/10 | 751+ 娴嬭瘯锛岃鐩栭潰骞?|
| 瀹夊叏鎬?| 5/10 | SQL 娉ㄥ叆銆丷BAC 缂哄け |
| 鎬ц兘 | 6/10 | 杩炴帴姹犳湭澶嶇敤 |
| 鍙淮鎶ゆ€?| 6/10 | 鍛藉悕涓嶇粺涓€ |
| 鏂囨。璐ㄩ噺 | 5/10 | 閿欒鏁版嵁澶?|
| 閮ㄧ讲灏辩华搴?| 4/10 | Docker 閰嶇疆涓嶅畬鏁?|
| **缁煎悎** | **7.1/10** | 鈥?|

**闂娓呭崟**锛?4 椤癸紙P0脳2, P1脳7, P2脳13, P3脳12锛夛紝璇﹁ `docs/ISSUE_LIST_v0.5.0.md`

---

## 鍗佷竴銆丳0-P3 鍏ㄩ噺淇

**鐩爣**锛氬皢 34 椤归棶棰樺叏閮ㄥ鐞嗗畬姣? 
**Commit**锛歚dedaa9a`, `0ea5638`

| 浼樺厛绾?| 闂鏁?| 淇鍐呭鎽樿 |
|--------|--------|-------------|
| P0 | 2 | SQL 娉ㄥ叆淇 + 鎶€鑳藉悕缁熶竴 |
| P1 | 7 | 閲嶅浠ｇ爜娑堥櫎 + httpx 杩炴帴姹?+ 娌欑鍛婅 + 绾跨▼瀹夊叏 + 寮傚父澶勭悊 + 閰嶇疆缁熶竴 |
| P2 | 13 | RBAC 鏉冮檺鐭╅樀 + 璇箟璺敱 + 瀛︿範寰幆 + RLS + 鎻掍欢鍘婚噸 + MemoryBackend 鍗忚 + 鐜閰嶇疆缁熶竴 |
| P3 | 12 | 鏂囨。淇 + 浠ｇ爜椋庢牸 + 绫诲瀷娉ㄨВ + 娴嬭瘯琛ュ叏 |

**鍏抽敭淇**锛?

| Commit | 鍐呭 |
|--------|------|
| `d860718` | refactor(plugin): remove deprecated duplicate manager, unify plugin logic (P2-2) |
| `0024324` | refactor(config): unify env/config conventions and align MemoryBackend protocol |
| `d787b7f` | fix(security): harden inject_org_filter and RBAC deny-by-default |

---

## 鍗佷簩銆佽法骞冲彴鍏煎鎬т笌娴嬭瘯绋冲畾鍖?

**鐩爣**锛氭秷闄?Windows 鐜涓嬬殑娴嬭瘯澶辫触锛岀ǔ瀹氭祴璇曞浠?

| Commit | 鍐呭 |
|--------|------|
| `55193c2` | fix: 璺ㄥ钩鍙板吋瀹规€т慨澶?|
| `77d21a5` | fix(tests): pin pytest/pytest-asyncio and add CI compat matrix |
| `e752420` | test: jieba 娴嬭瘯娣诲姞 skipif 瀹堝崼 |
| `d92312e` | fix: 娑堥櫎鍏ㄩ儴鍓╀綑娴嬭瘯澶辫触锛岃揪鍒?0 澶辫触 |

**淇璇︽儏**锛?

| 闂 | 鍘熷洜 | 淇鏂规 |
|------|------|---------|
| `test_safe_subprocess` 澶辫触 | echo 鍛戒护鍦?Windows 涓嬮潪鐙珛鍙墽琛屾枃浠?| 鏀圭敤 `sys.executable -c` |
| `backup.py` PermissionError | 娌欑鐜 `os.unlink` 琚嫤鎴?| `cleanup()` 娣诲姞 `try/except (PermissionError, OSError)` |
| jieba 鏈畨瑁呭鑷?4 涓祴璇曠‖澶辫触 | jieba 鏄彲閫変緷璧栵紝浣嗘祴璇曟湭鍋氬畧鍗?| 娣诲姞 `pytest.mark.skipif` 瀹堝崼锛? 澶勶細2 绫荤骇 + 4 鏂规硶绾э級 |
| `json_yaml_editor.py` 瀵煎叆閾炬柇瑁?| 椤跺眰 `import yaml` 瀵艰嚧 skills 鍖呭鍏ュけ璐?| 鏀逛负寤惰繜瀵煎叆 `_check_yaml()/_load_yaml()/_dump_yaml()` |
| `skills/__init__.py` 瀹归敊 | 鍗曚釜 skill 渚濊禆缂哄け瀵艰嚧鏁翠釜鍖呬笉鍙鍏?| 鏀逛负閫愪釜 `try/except` 瀵煎叆锛宍__all__` 鍜?`BUILTIN_SKILLS` 鍔ㄦ€佹瀯寤?|
| backup 娴嬭瘯 mock | `os.unlink` 鍦ㄦ矙绠变腑琚嫤鎴?| mock `Path.unlink`锛岄€氳繃闆嗗悎宸泦楠岃瘉鍒犻櫎閫夋嫨閫昏緫 |

**娴嬭瘯缁撴灉**锛?57 passed, 4 skipped, 0 failed

---

## 鍗佷笁銆佷骇鍝佽鏄庝功

**鐩爣**锛氱紪绾傚畬鏁寸殑浜у搧璇存槑涔︿笌鍔熻兘浠嬬粛鏂囨。  
**Commit**锛歚a2157e2`

**浜у嚭鏂囦欢**锛歚GleanChwah_浜у搧璇存槑涔︿笌鍔熻兘浠嬬粛.docx`

**鏂囨。缁撴瀯**锛? 绔?+ 闄勫綍锛夛細

| 绔犺妭 | 鍐呭 |
|------|------|
| 绗竴绔?| 椤圭洰姒傝堪 鈥?瀹氫綅銆佹牳蹇冪悊蹇点€佹妧鏈爤 |
| 绗簩绔?| 绯荤粺鏋舵瀯 鈥?鍒嗗眰璁捐銆佹ā鍧楀叧绯汇€佹暟鎹祦 |
| 绗笁绔?| 鏍稿績鍔熻兘 鈥?27 涓妧鑳姐€丄gent 寮曟搸銆佸涔犲惊鐜?|
| 绗洓绔?| 閮ㄧ讲鎸囧崡 鈥?Docker銆佹墜鍔ㄩ儴缃层€佺幆澧冮厤缃?|
| 绗簲绔?| API 鏂囨。 鈥?41 涓鐐广€佽璇併€侀檺娴?|
| 绗叚绔?| 瀹夊叏璁捐 鈥?RBAC銆丷LS銆乂ault銆丣WT |
| 绗竷绔?| 寮€鍙戞寚鍗?鈥?鎵╁睍鎶€鑳姐€佽皟璇曘€佹祴璇?|
| 绗叓绔?| 璺嚎鍥?鈥?鍥涢樁娈佃惤鍦拌鍒?|
| 闄勫綍 | 鏈琛ㄣ€侀厤缃弬鏁拌〃銆丗AQ |

---

## 鍗佸洓銆佺涓€闃舵锛歎I 鏋勫缓涓庡悗绔泦鎴?

**鐩爣**锛氬墠绔瀯寤?+ 鍚庣闈欐€佹枃浠舵湇鍔?+ 渚濊禆琛ュ叏  
**Commit**锛歚b41e3a4`

| 鍙樻洿椤?| 璇︽儏 |
|--------|------|
| 鍓嶇鏋勫缓 | `npx vite build` 鈫?dist/ (JS 244KB + CSS 26KB + index.html)锛?539 modules |
| 闈欐€佹枃浠舵湇鍔?| `_ui_candidates` 鎼滅储璺緞浼樺厛绾т慨姝ｏ紙desktop/ui/dist 浼樺厛锛?|
| sys.path 淇 | `insert(0)` 鈫?`append`锛岄伩鍏嶈鐩栧紑鍙戠洰褰?|
| SPA 璺敱 | catch-all `/{full_path:path}` 鏈嶅姟 index.html + 闈欐€佽祫婧?|
| 渚濊禆瀹夎 | jieba + PyYAML + markdown |
| 楠岃瘉 | 闈欐€佹枃浠?JS/CSS/SPA/API 鍏ㄩ儴 200 OK |

**娴嬭瘯缁撴灉**锛?57 passed, 4 skipped, 0 failed

---

## 鍗佷簲銆佺浜岄樁娈碉細瀛︿範寰幆绔埌绔獙璇?

**鐩爣**锛氫娇鐢?DeepSeek API 楠岃瘉瀛︿範寰幆 5 闃舵绠￠亾锛圱racker 鈫?Evaluator 鈫?Reflector 鈫?Crystallizer 鈫?Nudge锛? 
**Commit**锛歚84de907`, `c23ca98`

### 浠ｇ爜淇敼

| 鏂囦欢 | 淇敼鍐呭 |
|------|---------|
| `gleanchwah/learning/loop.py` | 娣诲姞 `model_factory` 鍙傛暟锛屼紶閫掔粰 evaluator 鍜?reflector锛堜箣鍓嶇‖缂栫爜 `None`锛?|
| `gleanchwah/learning/evaluator.py` | 鍗曞伐鍏疯皟鐢?鈫?`ignore(0.2)` 闃叉杩囧害瀛︿範锛涘宸ュ叿缃俊搴?0.5鈫?.55 |
| `gleanchwah/learning/crystallizer.py` | 鏂板 `_sanitize_filename()` 鏂规硶锛屾鍒欐竻鐞嗛潪 ASCII 瀛楃锛屾秷闄や腑鏂囨妧鑳藉悕 OSError |
| `scripts/verify_learning_loop.py` | 绔埌绔獙璇佽剼鏈紙5 鍦烘櫙 + DeepSeek API锛?|

### 楠岃瘉缁撴灉

| 鍦烘櫙 | 淇″彿绫诲瀷 | 缃俊搴?| 鎶€鑳藉悕绉?| 鍒嗙被 | 缁撴灉 |
|------|---------|--------|---------|------|------|
| 澶氭楠ゅ伐鍏烽摼 | new_skill | 0.85 | calculate-and-search-meaning | general | 缁撴櫠鎴愬姛 |
| 閲嶅宸ュ叿浣跨敤 | new_skill | 0.90 | multi-region-gdp-aggregation | data | 缁撴櫠鎴愬姛 |
| 閿欒鎭㈠ | new_skill | 0.85 | read-and-validate-yaml-config | development | 缁撴櫠鎴愬姛 |
| 绠€鍗曞崟姝ユ煡璇?| ignore | 0.20 | N/A | N/A | 姝ｇ‘璺宠繃 |
| 鏁版嵁鍒嗘瀽娴佹按绾?| new_skill | 0.95 | sales-analysis-by-region | data | 缁撴櫠鎴愬姛 |

**娴嬭瘯缁撴灉**锛?57 passed, 4 skipped, 0 failed

---

## 鍗佸叚銆佺涓夐樁娈碉細浼佷笟閫傞厤

**鐩爣**锛歋SO 瀵规帴銆佸畨鍏ㄥ璁°€乁I 浜や簰鎵撶（  
**Commit**锛歚134832f`

### 鏂板妯″潡

| 妯″潡 | 鏂囦欢 | 鍔熻兘鎻忚堪 |
|------|------|---------|
| SSO API 璺敱 | `enterprise/sso_routes.py` | 4 涓?IdP锛堜紒涓氬井淇?椋炰功/Google/Microsoft锛夌殑鎺堟潈閲嶅畾鍚戙€佸洖璋冨鐞嗐€丣WT 绛惧彂銆佹彁渚涘晢娉ㄥ唽/鍒犻櫎锛圧BAC 淇濇姢锛?|
| 瀹¤涓棿浠?| `enterprise/audit_middleware.py` | 鍏ㄩ噺 API 璇锋眰璁板綍鍒?SQLite锛堟椂闂?鐢ㄦ埛/鏂规硶/璺緞/鐘舵€?鑰楁椂/IP/UA锛夛紝鑷姩璺宠繃 health/assets锛屼笉瀛樺偍鏁忔劅澶?|
| 閫熺巼闄愬埗涓棿浠?| `enterprise/rate_limit_middleware.py` | 婊戝姩绐楀彛绠楁硶锛屾寜瑙掕壊鍒嗙骇锛坅nonymous 30/min 鈫?admin 300/min锛夛紝杩斿洖鏍囧噯 `X-RateLimit-*` 澶?|
| 閰嶉鎷︽埅涓棿浠?| `enterprise/quota_middleware.py` | LLM 璋冪敤鍓嶆鏌?token 閰嶉锛岃秴棰濊繑鍥?429 + 閰嶉璇︽儏锛宖ail-open 璁捐 |
| 璁¤垂 API | `enterprise/billing_routes.py` | 閰嶉鏌ヨ/璁剧疆銆佹湀搴︾敤閲忋€乀op 鐢ㄦ埛銆佺粍缁囨眹鎬伙紝RBAC 淇濇姢 |
| 浼佷笟闆嗘垚鍏ュ彛 | `enterprise/setup.py` | 涓€琛岃皟鐢?`setup_enterprise(app)` 娉ㄥ唽鎵€鏈変紒涓氬姛鑳斤紝鐜鍙橀噺鑷姩閰嶇疆 SSO 鎻愪緵鍟?|
| 鍋ュ悍鎺㈤拡 | `enterprise/health.py` | 涓夌骇鎺㈤拡锛歚/api/health`锛堝瓨娲伙級銆乣/api/ready`锛堝氨缁細DB/LLM/纾佺洏锛夈€乣/api/health/full`锛堜华琛ㄧ洏锛?|

### SSO 璺敱绔偣

| 鏂规硶 | 璺緞 | 鍔熻兘 | 鏉冮檺 |
|------|------|------|------|
| GET | `/api/sso/providers` | 鍒楀嚭宸叉敞鍐岀殑 SSO 鎻愪緵鍟?| 鍏紑 |
| GET | `/api/sso/authorize/{provider}` | 閲嶅畾鍚戝埌 IdP 鎺堟潈椤甸潰 | 鍏紑 |
| GET | `/api/sso/callback/{provider}` | 澶勭悊 OAuth 鍥炶皟锛岀鍙?JWT | 鍏紑 |
| POST | `/api/sso/register` | 娉ㄥ唽鏂扮殑 SSO 鎻愪緵鍟?| admin |
| DELETE | `/api/sso/providers/{provider}` | 鍒犻櫎 SSO 鎻愪緵鍟?| admin |

### 璁¤垂 API 绔偣

| 鏂规硶 | 璺緞 | 鍔熻兘 | 鏉冮檺 |
|------|------|------|------|
| GET | `/api/billing/health` | 璁¤垂鏈嶅姟鍋ュ悍妫€鏌?| 鍏紑 |
| GET | `/api/billing/quota` | 鏌ヨ缁勭粐閰嶉 | config:read |
| POST | `/api/billing/quota` | 璁剧疆缁勭粐閰嶉 | config:update |
| GET | `/api/billing/usage/monthly` | 鏈堝害鐢ㄩ噺鏄庣粏 | config:read |
| GET | `/api/billing/usage/top-users` | Top token 娑堣垂鑰?| config:read |
| GET | `/api/billing/summary` | 缁勭粐鐢熷懡鍛ㄦ湡姹囨€?| config:read |

### 閫熺巼闄愬埗閰嶇疆

| 瑙掕壊 | 璇锋眰/鍒嗛挓 | 璇存槑 |
|------|----------|------|
| anonymous | 30 | 鏈璇佺敤鎴?|
| viewer | 60 | 鍙鐢ㄦ埛 |
| operator | 120 | 鏃ュ父鎿嶄綔鐢ㄦ埛 |
| admin | 300 | 绠＄悊鍛?|

---

## 鍗佷竷銆佺鍥涢樁娈碉細SaaS 灏辩华

**鐩爣**锛氬绉熸埛 PostgreSQL 楠岃瘉銆佽璐圭郴缁熴€佹笚閫忔祴璇? 
**Commit**锛歚134832f`

### OWASP Top 10 瀹夊叏娴嬭瘯濂椾欢

**鏂囦欢**锛歚gleanchwah/tests/test_security_owasp.py`  
**娴嬭瘯鏁?*锛?0+

| OWASP 绫诲埆 | 娴嬭瘯鍐呭 | 娴嬭瘯鏁?|
|-----------|---------|--------|
| A01: Broken Access Control | RBAC 鏉冮檺鐭╅樀楠岃瘉銆丷LS 绉熸埛闅旂 | 7 |
| A02: Cryptographic Failures | Vault 鍔犺В瀵嗐€乶once 鍞竴鎬с€丣WT 杩囨湡/绛惧悕鏍￠獙銆佸瘑閽ヨ劚鏁?| 6 |
| A03: Injection | SQL 娉ㄥ叆闃叉姢銆佸懡浠ゆ敞鍏ラ槻鎶ゃ€丗TS5 鐗规畩瀛楃杩囨护 | 6 |
| A04: Insecure Design | 閫熺巼闄愬埗瀛樺湪鎬с€佸璁′腑闂翠欢瀛樺湪鎬с€侀厤棰濇嫤鎴瓨鍦ㄦ€?| 4 |
| A05: Security Misconfiguration | SSO mock 妯″紡榛樿鍏抽棴銆丣WT 瀵嗛挜闈炵┖銆丏ocker 闈?root 鐢ㄦ埛銆乄ebhook 绛惧悕楠岃瘉 | 6 |
| A07: Auth Failures | JWT 鐭椂鏁堛€佸瘑鐮佸搱甯屽瓨鍌ㄣ€佸瘑鐮佹渶灏忛暱搴?| 4 |
| A09: Logging Failures | 瀹¤ DB 鍒濆鍖栥€佸仴搴风鐐硅烦杩囥€侀潤鎬佽祫婧愯烦杩囥€佹棤鏁忔劅澶村瓨鍌?| 4 |
| A10: SSRF | Webhook URL 绠＄悊銆丱Auth redirect_uri 楠岃瘉銆丆SRF state 娑堣垂 | 3 |

### SSO 闆嗘垚娴嬭瘯

**鏂囦欢**锛歚gleanchwah/tests/test_sso_integration.py`  
**娴嬭瘯鏁?*锛?2

| 娴嬭瘯绫?| 瑕嗙洊鍐呭 | 娴嬭瘯鏁?|
|--------|---------|--------|
| TestSSOManager | 4 涓?IdP 娉ㄥ唽銆乤uthorize_url 鐢熸垚銆佹湭鐭ユ彁渚涘晢鎷掔粷 | 8 |
| TestSSOMockCallback | mock 妯″紡鍥炶皟銆佺┖ code 鎷掔粷銆佸叏鎻愪緵鍟嗚鐩?| 5 |
| TestSSOStateValidation | state 鍙傛暟楠岃瘉閫氳繃/鎷掔粷 | 2 |
| TestSSOAutoProvisioning | SSO 鐧诲綍鑷姩鍒涘缓鐢ㄦ埛 | 1 |
| TestSSOSecurity | mock 妯″紡寮€鍏炽€乺eal 妯″紡鎷掔粷绌?code | 3 |
| TestBillingRoutes | 璁¤垂鍒濆鍖栥€侀厤棰濇鏌ャ€佹湀搴︽眹鎬汇€乀op 鐢ㄦ埛 | 5 |
| TestRateLimitMiddleware | 闄愬唴鏀捐銆佽秴闄愭嫤鎴€佺嫭绔嬪鎴风銆乧leanup | 4 |
| TestAuditMiddleware | health 璺宠繃銆丄PI 涓嶈烦杩囥€乤ssets 璺宠繃銆丏B 鍒涘缓 | 4 |

### PostgreSQL 杩佺Щ宸ュ叿

**鏂囦欢**锛歚gleanchwah/scripts/pg_migrate.py`

| 鍔熻兘 | 璇存槑 |
|------|------|
| Schema 杩佺Щ | SQLite 琛ㄧ粨鏋勮嚜鍔ㄨ浆鎹负 PostgreSQL锛堢被鍨嬫槧灏?+ SERIAL PRIMARY KEY锛?|
| 鏁版嵁杩佺Щ | 鎵归噺澶嶅埗鏁版嵁锛?000 琛?鎵癸級锛屼簨鍔′繚璇?|
| RLS 绛栫暐鍒涘缓 | 瀵?16 寮犺〃鍚敤 PostgreSQL 鍘熺敓 Row-Level Security |
| 绱㈠紩鍒涘缓 | 瀹¤銆乼oken 鐢ㄩ噺銆佺鎴烽殧绂荤储寮?|
| CLI 鍏ュ彛 | `python -m gleanchwah.scripts.pg_migrate --sqlite-path ... --pg-url ...` |

### Docker 鐢熶骇閰嶇疆

| 鏂囦欢 | 鍐呭 |
|------|------|
| `Dockerfile` | 澶氶樁娈垫瀯寤猴紙builder + runtime锛夛紝tini 淇″彿澶勭悊锛岄潪 root 鐢ㄦ埛锛屽仴搴锋鏌?|
| `docker-compose.yml` | 5 鏈嶅姟锛圓PI/PostgreSQL/Redis/Nginx/Prometheus+Grafana锛夛紝3 profile锛堥粯璁?澶氱鎴?鐩戞帶锛?|
| `deploy/nginx.conf` | TLS 1.2/1.3 纭琫ning銆佸畨鍏ㄥご锛圚STS/X-Frame-Options/CSP锛夈€侀€熺巼闄愬埗銆丼SE/WebSocket 鏀寔 |
| `deploy/prometheus.yml` | Prometheus 鎶撳彇 API/PostgreSQL/Redis/Nginx 鎸囨爣 |
| `deploy/env.example` | 鐢熶骇鐜閰嶇疆妯℃澘 |

### Docker Compose 鏈嶅姟鐭╅樀

| 鏈嶅姟 | Profile | 绔彛 | 鐢ㄩ€?|
|------|---------|------|------|
| api | 榛樿 | 8765 | API 鏈嶅姟鍣?|
| postgres | multi-tenant | 5432 | PostgreSQL 澶氱鎴锋暟鎹簱 |
| redis | multi-tenant | 鈥?| 浼氳瘽瀛樺偍 + 閫熺巼闄愬埗 |
| nginx | production | 80/443 | TLS 鍙嶅悜浠ｇ悊 |
| prometheus | monitoring | 9090 | 鎸囨爣閲囬泦 |
| grafana | monitoring | 3000 | 鍙鍖栦华琛ㄧ洏 |

**鏈€缁堟祴璇曠粨鏋?*锛?28 passed, 4 skipped, 0 failed

---

## 闄勫綍锛氭彁浜よ褰曠储寮?

### 鎸夐樁娈靛垎缁?

| 闃舵 | Commit 鏁伴噺 | 鍏抽敭 Commit |
|------|-----------|-------------|
| 鍘熷椤圭洰 | 40 | `2b7a9f8` 鈫?`c891ab7` |
| 娣卞害鎵撶（ | 1 | `d46b8e9` |
| P0 淇 | 1 | `8eb36c8` |
| P1 淇 | 1 | `313c935` |
| P2 淇 | 1 | `f14b6fd` |
| 鐪熷疄 API 璋冭瘯 | 2 | `1713bca`, `83fcfe6` |
| FTS5 閲嶆瀯 | 1 | `56017e1` |
| 娣锋矊娴嬭瘯 | 1 | `bac53f7` |
| 浠ｇ爜搴撴鏌?| 3 | `49bd696`, `e3542f0`, `5b1a84e` |
| 鏂囨。淇 | 3 | `92cf99d`, `eacf652`, `0546ee2` |
| 绯荤粺鎬у鏌?| 2 | `fd24e5b`, `1addfd6` |
| P0-P3 鍏ㄩ噺淇 | 5 | `dedaa9a`, `0ea5638`, `d860718`, `0024324`, `d787b7f` |
| 璺ㄥ钩鍙颁笌娴嬭瘯 | 5 | `55193c2`, `77d21a5`, `b935501`, `66e4b81`, `e752420` |
| 浜у搧璇存槑涔?| 1 | `a2157e2` |
| 娴嬭瘯闆跺け璐?| 1 | `d92312e` |
| 绗竴闃舵 | 1 | `b41e3a4` |
| 绗簩闃舵 | 3 | `84de907`, `c23ca98` |
| 绗笁 + 鍥涢樁娈?| 1 | `134832f` |
| **鍚堣** | **72** | 鈥?|

### 娴嬭瘯婕旇繘

| 閲岀▼纰?| 娴嬭瘯鏁?| 閫氳繃 | 璺宠繃 | 澶辫触 |
|--------|--------|------|------|------|
| 鍒濆璇勪及 | 61 | 61 | 0 | 0 |
| P0 淇鍚?| 96 | 96 | 0 | 0 |
| 娣卞害娴嬭瘯濂椾欢 | 751 | 751 | 12 | 0 |
| jieba skipif 鍚?| 751 | 7 | 8 | 0锛坖ieba 绫伙級 |
| 瀹归敊瀵煎叆 + mock | 751 | 751 | 12 | 0 |
| 绗竴闃舵鍚?| 757 | 757 | 4 | 0 |
| 绗簩闃舵鍚?| 757 | 757 | 4 | 0 |
| 绗笁 + 鍥涢樁娈靛悗 | **828** | **828** | **4** | **0** |

---

> 鏈枃妗ｇ敱 GleanChwah 椤圭洰娣卞害鎵撶（杩囩▼鐢熸垚锛岃褰曚簡浠庡垵濮嬭瘎浼帮紙5.4/10锛夊埌鏈€缁堜氦浠橈紙7.5+/10锛夌殑瀹屾暣鍙樻洿鍘嗗彶銆?
*锛堝唴瀹圭敱AI鐢熸垚锛屼粎渚涘弬鑰冿級*
