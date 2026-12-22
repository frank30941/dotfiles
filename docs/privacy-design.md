# PII 偵測設計與導入計畫

本文件說明本機 PII 掃描的範圍、規則與限制。提交、推送及外洩處理見 [PII 管理指南](pii-management.md)。

## 本機掃描

在 repo 根目錄執行 `python3 -IB bin/dotfiles pii <模式> [--private]`。預設只使用公開規則，摘要標示 `private=off`。完整私人盤點須明確加上 `--private`，缺檔或驗證失敗時停止。命令只讀取指定範圍，不下載工具、不改索引、不產生原始報告。

| 模式 | 讀取範圍 |
| --- | --- |
| `staged` | 當次索引新增、改名或變更的完整檔案，包含部分暫存與替代索引 |
| `current` | 工作樹已追蹤的檔案與未忽略的新檔案。符號連結只檢查連結文字 |
| `history` | 本機可達的提交、訊息、作者與提交者、各版路徑及內容，包含直接指向 tree 的 refs。淺層歷史視為不完整 |
| `all` | 依序執行以上三項，彙整最嚴重的結果 |

### 偵測與政策

1. PII 與 [Secrets 掃描](supply-chain-security.md#gitleaks-掃描)共用 [Git 資料讀取](../lib/git_records.py)與 [Gitleaks 執行介面](../lib/gitleaks.py)，各自套用規則與例外。PII 使用獨立的 Gitleaks 設定檢查通用格式。
2. 本機私人規則只保存要比對的識別字。Python 在記憶體內做字面比對，不把清單傳入 Gitleaks、命令列或環境變數。
3. 政策依規則編號決定結果。只輸出模式、規則編號、路徑識別碼、行號與數量。禁止輸出原值、檔名、Git 身分、外部工具錯誤內容或私人設定。

| 編號 | 對象 | 預設結果 |
| --- | --- | --- |
| PII-001、002、005 | 非範例信箱、個人 HOME 絕對路徑、SSH 私鑰路徑 | BLOCK |
| PII-003、004、006 | 私人帳號、姓名與信箱、組織、內部網域與主機 | BLOCK |
| PII-007 | 私有 IPv4 位址 | REVIEW |
| PII-009 | Git 作者、提交者或推送的附註標籤建立者未使用 GitHub noreply 格式 | BLOCK |

結束碼依優先序為 `ERROR`（2，必要檢查失敗）、`BLOCK`（1，明確命中）、`REVIEW`（3，需審閱）、`ALLOW`（0，已啟用的檢查通過）。noreply 格式無法證明帳號所有權，當次提交身分仍由[公開身分檢查](setup/git-identities.md#dotfiles-公開提交)核對。

`line=0` 表示路徑本身。命中[私人檔名](../lib/public_identity.py)、`pii-rules.json` 或 `.ssh` 下非 `.pub` 的 `id_*` 檔案時，直接回報 `BLOCK private-path`，略過該路徑的內容。其他行號從 1 開始，提交以原始 Git commit 物件計行。`path-id` 取 SHA-256 前 12 碼。雜湊輸入依類型為相對路徑、`commit:<物件 ID 前 12 碼>`、`tag:<完整物件 ID>`、`ref:<完整目的 ref>` 或固定字串 `message`，僅供本機比對，仍可能被猜出原值。

### 私人識別字與例外

- 只在獲授權時，依[合成範例](../config/privacy/pii-rules.example.json)於 repo 外準備 `~/.config/dotfiles/pii-rules.json`。目錄與檔案須由本人持有，權限分別為 `0700`、`0600`，不可使用連結。檔案上限 64 KiB。
- `identifiers` 至少保留一類，每類填入非空字串陣列。掃描以 Unicode casefold 逐行比對子字串，過短的識別字容易誤報。未列入的姓名與內部代號可能漏報。
- [政策](../config/privacy/policy.toml)只允許對 PII-001、002、005、007 設定單行例外。每筆 `[[exceptions]]` 須有 `rule`、完整相對路徑 `path`、去除行尾 LF 或 CRLF 後的 `sha256` 和公開可讀的 `reason`。例外不適用於路徑或提交物件。調整 [Gitleaks 規則](../config/privacy/gitleaks-pii.toml)後，須審閱差異並同步更新[執行入口](../lib/checked_process.py)的 `CONFIG_SHA256`。

## Git hooks 與 doctor

三個 Git 入口都加上 `--private-if-present`，由[本機開關](pii-management.md#選擇-git-hook-模式)決定缺檔時的行為。預設缺檔時只用公開規則（`private=off`）。啟用 `require` 後缺檔會停止。開關存在但類型、擁有者或權限異常時也會停止。

兩種模式都會載入有效清單（`private=on`）。規則檔格式、權限或連結不符，或讀取期間遭替換時，掃描回報 `ERROR` 並停止。只有 `ALLOW` 放行，`REVIEW` 也會停止。先在本機核對命中項目，移除識別資訊或依上方規則處理誤報，再重試。

手動執行預設仍只用公開規則。若需確認本機規則確實存在，請在獲授權後使用 `--private`。識別字比對無法判斷業務流程是否可公開，仍須逐檔審閱。

| 入口 | 行為 |
| --- | --- |
| prek `pre-commit` | 公開身分與私人路徑通過後執行 `pii staged --private-if-present`，再執行 Secrets 與原有政策 |
| prek `commit-msg` | `pii message --private-if-present FILE` 檢查訊息檔全文（含註解），再驗證 Gitmoji |
| [pre-push](../bin/pre-push) | `pii push --private-if-present` 從標準輸入讀 Git 的 ref 更新清單，通過後沿用 Shell 相關測試 |
| [`bin/dotfiles doctor`](../lib/doctor/privacy.py) | 靜態核對政策、規則、指定 Gitleaks、hook 宣告與預設位置。不執行 hook、不讀私人清單。可執行檔存在仍無法證明實際生效，請查核 `UNKNOWN` |

[推送檢查](../lib/pii/push.py)逐筆計算遠端舊提交至本機新提交的差集，檢查目的 ref 名稱、附註標籤與 tagger、各提交身分與訊息，以及相對第一個父提交新增或變更的路徑與完整內容。中途加入後刪除的檔案也會檢查。刪除 ref 略過。新增分支、標籤或本機缺少遠端舊物件時，掃描該目標的全部可達提交，可能因舊紀錄而停止，無須連線。

推送檢查會比較各提交與第一個父提交的公開技能庫及部署清單。只要有異動（含刪除），就依該筆提交的[公開技能清單與註冊資料](supply-chain-security.md#提交前檢查)核對，不使用目前工作樹的清單。尚未納入技能庫的舊版提交可沿用原本的本機清單。

來源支援完整 ref、`HEAD` 或完整物件 ID。淺層歷史、不支援的來源或目標無法解析為提交時停止。訊息、ref 與標籤不套用檔案例外。`all` 仍只涵蓋本機三種掃描，不模擬推送。這些檢查依賴受信任的本機 checkout，無法取代[完整稽核](pii-management.md#完整稽核)。

## 驗收與限制

```sh
.venv/bin/python -IB -m pytest tests/pii/test_privacy_policy.py tests/pii/test_local_rules.py
.venv/bin/python -IB -m pytest tests/pii/test_pii.py
.venv/bin/python -IB -m pytest tests/pii/test_secrets.py
.venv/bin/python -IB -m pytest tests/pii/test_pii_hooks.py
.venv/bin/python -IB -m pytest tests/pii/test_pii_prek.py
.venv/bin/python -IB -m pytest tests/test_doctor.py
```

`tests/pii/test_pii_prek.py` 先透過 mise 離線取得已安裝的 prek 與 EditorConfig Checker 路徑，只在暫存 repo 啟用 hooks。推送測試直接提供合成 stdin，不執行 `git push`。

僅在隔離的 HOME 與暫存 Git repo 使用合成資料驗證。正常範例須通過，已知高風險案例須攔截，例外不得放過其他行或路徑。測試要涵蓋部分暫存、歷史刪檔、權限異常、符號連結、工具失敗與輸出遮蔽。通用規則以常見文字格式為主，無法保證辨識混淆、封存或非 ASCII 格式。未抓取的遠端資料與不可達物件不在掃描範圍。`history` 與 `all` 不檢查 ref 名稱和附註標籤本身，`push` 會檢查本次更新的目的 ref 與附註標籤。

## 離線語意評測

[離線實驗](../experiments/pii-semantic/README.md)用中英文合成案例比較開源決策模型對操作紀錄（PII-008）與組合識別（PII-010）的判斷。結果只供評估，不能解除既有阻擋。日常掃描、hooks 與 doctor 不載入模型。

## 本機語意輔助審閱

提交前可手動檢查暫存的 Markdown。使用 Intern-Decision-0.8B（CPU、FP32、原選項順序）。模型可能誤報或漏報。模型只提示人工複核，最後一行與結束碼仍由既有規則決定。即使顯示 `ALLOW`，也要核對每個 `SUGGEST`。

依[重現環境](../experiments/pii-semantic/README.md#重現環境)準備 repo 外已審閱的獨立環境。用絕對路徑指定可信任的 Python 執行檔與含 `inference.py` 的模型目錄。勿使用待審變更提供的執行檔。私人規則仍須另獲授權後加上 `--private`。

```sh
python3 -IB bin/dotfiles pii staged --semantic "$PYTHON" "$MODEL_DIR"
```

- 只處理同次掃描的完整暫存 `.md` 內容，不讀未暫存的修改。依空行分段，每段最多 1024 個 UTF-8 位元組，長段優先按行拆分。跨段線索可能漏判。
- [推論程序](../bin/pii_semantic_worker.py)透過標準輸入接收文字，不傳檔名與私人規則清單。[共用推論模組](../lib/pii/semantic.py)依[模型清單](../lib/pii/models.json)核對模型檔案的 SHA-256，通過後才載入模型。使用暫存 HOME、離線模式並限制 Python 網路呼叫。這些措施無法隔離原生程式碼，須信任本機環境與上游程式。

### 核對審閱範圍

每次只審一頁，依路徑與原文順序排列，每頁最多 32 段。預設從第一頁開始。看到 `next=2` 時，在原命令後加上 `--page 2`，依序查到最後一頁。各次執行不保存進度，暫存內容變動後須從第一頁重查。

- `complete` 表示本次已涵蓋所有可審段落。`partial` 表示有其他頁或無法解析的檔案。多頁時最後一頁仍標示 `partial`。逐頁核對 `checked` 合計是否等於可解析段數 `total`，另逐檔人工檢查 `UNREADABLE`。
- `suggested` 是本頁去重後的建議位置數。依 `path-id` 與起始行號查看暫存版本。同一長行可能橫跨多段。
- `SUGGEST` 附帶 `source=activity` 時，表示[中英混寫檢查](../lib/pii/activity.py)從時間、個人與動作線索補上模型未提示的位置。請核對是否為本人實際活動或範例。若顯示 `activity=unavailable`，本頁仍保留模型結果，須另行人工檢查混寫紀錄。模型推論失敗時不單獨採用此檢查。詳見[評測方法](../experiments/pii-semantic/README.md#中英混寫個人活動評測)。
- `PREPARED` 表示[指令辨識](../lib/pii/instruction.py)在送給模型的副本中略過了疑似要求指定審閱結果的短句。依段落起始行檢查暫存原文，即使沒有 `SUGGEST` 也要核對。啟發式判斷可能誤刪語境或漏掉間接指令，詳見[配對評測](../experiments/pii-semantic/README.md#干擾指令配對評測)。既有規則一律檢查未處理的內容。
- `empty` 表示沒有可送審文字。`BLOCK` 時顯示 `skipped`，必要檢查失敗時直接回報 `ERROR`。這些情況都不啟動模型。
- `unavailable` 表示本次沒有有效結果。依 `reason` 檢查頁碼（`page`）、輸入格式（`input`）、180 秒逾時（`timeout`）或推論環境與回覆（`worker`）。重試前勿視為已審。

### 正式測試

正式推論與文字處理的回歸測試使用合成資料，不需要 `experiments/` 或模型權重。語料、評測指標與評測命令另依[離線評測指南](../experiments/pii-semantic/README.md#離線重跑)驗證。

```sh
.venv/bin/python -IB -m pytest tests/pii/test_pii_semantic.py
.venv/bin/python -IB -m pytest tests/pii/test_pii_instruction.py
.venv/bin/python -IB -m pytest tests/pii/test_pii_chunks.py
.venv/bin/python -IB -m pytest tests/pii/test_pii_activity.py
.venv/bin/python -IB -m pytest tests/pii/test_pii_advisory.py
```

## 後續階段

將授權檢查納入[完整稽核](pii-management.md#完整稽核)。另獲授權後才清洗歷史、更新遠端或變更可見性。清洗後以新 clone 重驗。
