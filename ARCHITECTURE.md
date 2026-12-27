# Dotfiles 架構概覽

這個 repo 保存非機密設定、管理工具與驗證程式。修改既有設定時，直接從 [維護指南 的設定來源](docs/maintenance.md#設定來源)查找檔案。需要判斷新元件的歸屬或追查跨目錄相依關係時，再看下方的分工。

## 目錄配置

新增目錄與檔案時預設使用 kebab-case。隱藏項目、程式檔與固定檔名的適用規則見 [alint 命名指南](docs/tools/alint.md#目錄與檔案命名)。

```text
.
├── nix/           nix-darwin 宣告、Homebrew 套件清單
├── config/        工具設定、Git 身分範本與隱私政策
│   ├── mise/      開發工具與版本宣告
│   ├── uv/        Python 管理設定
│   ├── git/       Git 與 SSH 公開範本
│   ├── ghostty/   終端機設定
│   ├── starship/  Shell 提示字元設定
│   └── privacy/   隱私掃描政策與規則範例
├── shell/         zsh 啟動模組與 PATH 順序
├── agent-config/  Agent 共用指令、技能與設定範例
├── bin/           命令入口與 worker
├── integrations/  可獨立部署的整合工具
├── lib/           命令共用的 Python 模組
├── governance/    跨 repo 共用的檢查基準與範例
├── .github/       GitHub Actions 工作流程
├── templates/     新專案範本
├── experiments/   實驗性程式
├── tests/         測試程式與測試資料
└── docs/          設計文件、操作指南與回復程序
```

## 核心與選配模組

新機先建立最小 Zsh 環境，再依用途增加模組。核心流程須能在沒有選配工具、私人設定或網路連線的情況下完成。

| 範圍 | 責任與相依關係 | 驗收方式 |
| --- | --- | --- |
| 核心 | Zsh 從兩個一般檔案載入 `shell/`。初始化命令使用 Python 與 `lib/`，日常啟動不需要 Python | 依[新機指南](docs/setup/macos-migration.md)執行 `verify`，再檢查非互動 PATH |
| 開發工具與終端 | `config/` 提供 mise 宣告與個別工具設定。使用轉接入口時才需要對應的工具 | 依 [mise 指南](docs/tools/mise-tools.md)核對選版與專案覆寫 |
| 系統管理 | `nix/` 管理 Homebrew 與排程。建置、啟用與回復各自驗收 | 依[建置與套用](docs/maintenance.md#建置與套用)比對產物 |
| Agent 與整合 | `agent-config/` 與 `integrations/` 各自部署。個別整合可依賴開發工具 | 依[日常驗證](docs/maintenance.md#日常驗證)選用對應測試，另做實機驗收 |

選配指新機可略過部署。修改 repo 時仍須遵守治理與驗證規則。`governance/`、`templates/` 與 `experiments/` 均不參與核心啟動。新增功能時，只有執行對應命令才能載入選配相依套件或檢查外部服務。

## 職責邊界

### 設定來源與命令入口

修改工具設定時，直接編輯 `config/<工具>/`。既有的 mise、uv、Ghostty 和 Starship 連結若指向舊目錄，需改指向 `config/` 下的對應檔案。Git 與 SSH 直接引用 `config/git/` 下的公開範本。

命令入口留在 `bin/`，依自身位置載入 `lib/` 的實作。需要整組部署的 Bridge 放在 `integrations/`。

- [bootstrap](lib/bootstrap.py) 負責載入器的預檢、預演、建立與驗證，與 doctor 共用 [ZDOTDIR 與載入器判定規則](lib/shell_loaders.py)。[context](lib/context.py) 查詢工作樹和工具入口。
- `bin/dotfiles doctor` 透過 [diagnose](lib/doctor/__init__.py) 統整診斷結果與結束碼。個別檢查放在 `lib/doctor/`，版本判定與供應鏈檢查共用 [tool_versions.py](lib/tool_versions.py)。
- [Darwin 建置](lib/darwin.py)負責檢查來源白名單、準備暫存目錄與執行 Nix，與 bootstrap 共用[本機帳號驗證](lib/local_account.py)。供應鏈檢查只解析暫存的白名單，不執行暫存程式碼。
- PII 與 Secrets 共用 [Git 資料讀取](lib/git_records.py)與 [Gitleaks 執行介面](lib/gitleaks.py)。兩個命令各自處理規則、例外與輸出，可獨立載入。
- GitNexus 與 PII 模組分別放在 `lib/gitnexus/` 和 `lib/pii/`。實驗可引用共用實作。日常命令應能在缺少 `experiments/` 時運作，例如語意掃描與評測共用[推論模組](lib/pii/semantic.py)，合成案例只供評測使用。

測試依功能放在 `tests/<領域>/`，跨領域測試與共用輔助程式留在 `tests/`。`tests/pii/` 驗證正式掃描、推論與文字處理，不依賴實驗目錄。`tests/experiments/` 驗證[語意評測](experiments/pii-semantic/README.md#離線重跑)程式與合成語料。離線測試與主機檢查的命名及執行方式見 [Python 開發環境](docs/maintenance.md#python-開發環境)。

### 系統套件與使用者設定

nix-darwin 透過 Homebrew 管理系統套件。套件清單只維護在 `nix/homebrew-manifest.nix`。

Zsh 直接載入 `shell/` 的 PATH、aliases 與補全。家目錄的 `.zshenv` 和 `.zprofile` 引用 `shell/` 的啟動模組，私人設定留在 repo 外。

### 工具版本與命令入口

`config/mise/` 宣告工具版本，`shell/` 決定 PATH 的搜尋順序。當命令命中 `bin/mise-cli/` 或 `bin/mise-only/` 的轉接入口時，由 mise 依工作目錄選版。

Zsh 啟動、PATH 更新與 `mise-only` 共用 [mise 資料目錄解析](shell/mise-path.zsh)。Python 的 context 與 doctor 共用 [mise_paths.py](lib/mise_paths.py)。POSIX shell 的 [mise-cli-exec](bin/mise-cli-exec) 保持獨立，三者由[跨入口測試](tests/mise/test_mise_only.py)核對一致性。

GitNexus 手動與排程更新共用[固定執行環境](lib/gitnexus/runtime.py)。命令白名單與更新程式使用相同的執行檔路徑，避免專案設定或呼叫端的 PATH 改變選版。

### 共用規則與專案規則

`agent-config/AGENTS.md` 保存跨專案共用指令，根目錄的 `AGENTS.md` 定義本 repo 的操作邊界。Codex App 與 Pi 依專案指令按需執行 `bin/dotfiles context --summary`。

## 模組相依與公開介面

對外腳本使用 [bin/dotfiles](bin/dotfiles) 的子命令。下表列出 repo 內可跨模組使用的主要介面。呼叫端只取需要的函式與資料，避免傳遞整份模組命名空間。以底線開頭的名稱留在模組內，不從其他模組讀取私有函式、全域變數或 `__globals__`。

| 用途 | 介面 | 呼叫端應遵守的約定 |
| --- | --- | --- |
| 啟動與診斷 | `bootstrap(root, home, mode)`、`diagnose(root, home, env)`、`context(summary=True)` | 按命令載入。只需判定工具來源時使用摘要。預檢與預演不建立載入器 |
| 初始化檔案檢查 | [`check_checkout(root, staged=False)`](bin/check-bootstrap) | 工作樹模式讀取指定目錄，暫存模式讀取該目錄的 Git 索引。兩者都須核對工作樹中的備份範例解析器，確認路徑未轉向且內容相符後才載入 |
| 開發工具 | `mise_data_dir(home, env)`、[mise-path.zsh](shell/mise-path.zsh) | 依序採用絕對的 `MISE_DATA_DIR`、絕對的 `XDG_DATA_HOME` 下的 `mise`、家目錄預設值。Zsh 呼叫端以區域變數 `_dotfiles_data` 接收結果 |
| Git 資料 | `staged(skip)`、`current(skip)`、`history_records(skip)` | 前兩者逐筆回傳路徑與內容，歷史資料另附中繼資料旗標。保留略過內容的 `None`，不可改讀工作樹補值 |
| 公開身分 | `private_path(path)`、`is_noreply(email)` | 路徑使用字串，Git 電子郵件使用原始位元組。兩者只判定輸入，不讀取本機設定 |
| 推送掃描 | `push_records(*, git, read_object, skip, updates)` | 傳入 Git 操作函式、路徑判定函式與原始更新資料。略過的路徑保留檔名，不讀取 blob |
| 掃描 | `scanner()`、`scan(tool, tmp, data, pii=...)` | 只用驗證過的工具與隔離暫存目錄。CLI 負責遮蔽結果。結束碼 0 表示通過、1 表示阻擋、2 表示錯誤，PII 另以 3 表示待審 |
| GitNexus | `executable(home)`、`fts_schema(nexus)`、`environment(home, index, environ)`、`validate_command(argv, scheduled=...)` | 手動與排程入口共用固定路徑與環境，分別驗證允許的命令。FTS schema 須唯一且為一般檔案，內容由更新程式驗證。路徑解析不讀本機設定、不啟動更新 |
| Darwin | `clean_source()`、`nix_output(mode)` | 預檢不執行 Nix。建置保留乾淨工作樹、來源白名單、一般檔案與鎖檔限制。暫存區檢查只解析 `FILES` 字面值 |

### 相依方向

- `bin/` 負責分派與組合。共用實作放在 `lib/`，不得從 `lib/` 匯入或以 `runpy` 載入 `bin/`。PII 和 Secrets 必須能各自載入。PII 與 `bin/check-public-commit` 共用[公開身分規則](lib/public_identity.py)。只有後者檢查本機 Git 身分來源與設定檔權限。
- 正式模組不得載入測試、實驗或治理程式。選配功能透過明確入口載入。`mise_paths`、`local_account` 與 `gitnexus/runtime` 不依賴其他 repo 模組。
- 跨領域呼叫限定用途。例如 doctor 以 `load_policy(..., private=False)` 驗證公開政策，受控程序從 GitNexus 命令模組取得驗證函式。兩者都不需要載入更新程式。
- 診斷檔案、檢查 PATH 或以受控子程序啟動 worker，與把 CLI 當 Python 模組載入的風險不同。外部命令仍須遵守 [白名單](docs/maintenance.md#外部命令白名單)。
- `bin/dotfiles` 分派 `verify-plan` 與 `doctor --agents` 給 `lib/agent_checks.py`。前者只做分類，後者透過 `checked_process` 分別執行 pi-judge 和 TLC 的 `--offline-check`。工具各自驗證授權與路由、Java 與 JAR，僅回傳固定欄位的布林值。診斷未通過時回傳 1，逾時、格式錯誤或退出碼與結果不符時回傳 2。
- 非互動 Zsh 只載入啟動所需的 Shell 模組。不要在啟動鏈中執行 Python、Nix 或 mise。互動式回呼與選版入口另以受控測試驗證。

### 如何驗證相依變更

[架構檢查](tests/governance/architecture.py)由 `bin/lint`、prek 提交前檢查和 [CI](.github/workflows/governance.yml) 執行，也可單獨執行。

```sh
python3 -IB tests/governance/architecture.py
.venv/bin/python -IB -m pytest -q tests/governance/test_architecture.py
```

完整工作樹須包含相依清單列出的檔案。必要來源檔案須包含非空白內容，檔案及其父目錄不得經符號連結轉向。最小 Shell 安裝仍只需啟動所需的檔案。

程式碼違規會標示來源、行號與類型。先確認是否已有適用的公開介面。確實需要新相依時，先補上合成案例，再更新檢查器的 `EDGES`（Python 直接相依）或 `CORE`（Zsh 載入關係），並記錄介面、用途與失敗行為。即使列入 `EDGES`，反向載入和循環仍會失敗。

檢查器以 Python 語法樹檢查 `lib/` 和 `bin/` 的一般 Python 檔案，包含無副檔名的命令。它辨識匯入、常見的 `runpy.run_path` 路徑與部分私有名稱存取，也逐行檢查核心 Zsh 的直接載入和命令。它不執行受檢程式。

檢查器依程式碼順序追蹤簡單賦值，函式與類別各自保留區域名稱。載入路徑可以先存入變數。若 `if` 分支結束後的路徑不一致，後續的 `runpy.run_path` 會回報無法判定的目標 `?`。此時可將載入移至能確定目標的分支，並補上回歸測試。動態別名、複雜控制流程、執行期產生的程式碼、完整 Shell 語法與子程序行為仍需人工審閱及領域測試。

## 延伸閱讀

- 判斷新工具由誰管理，查[管理樹](docs/tool-management-design.md#管理樹)。
- 確認哪些設定留在本機，查[納管範圍與例外](docs/environment-coverage.md)。
- 調整 Agent 載入的內容，查[Agent 規則分工](docs/agent-governance.md)。
