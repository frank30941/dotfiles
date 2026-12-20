# Dotfiles 架構概覽

這個 repo 保存非機密設定、管理工具與驗證程式。修改既有設定時，直接從 [README 的設定來源](README.md#設定來源)查找檔案。需要判斷新元件的歸屬或追查跨目錄相依關係時，再看下方的分工。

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
| 系統管理 | `nix/` 管理 Homebrew 與排程。建置、啟用與回復各自驗收 | 依[建置與套用](README.md#建置與套用)比對產物 |
| Agent 與整合 | `agent-config/` 與 `integrations/` 各自部署。個別整合可依賴開發工具 | 依[日常驗證](README.md#日常驗證)選用對應測試，另做實機驗收 |

選配指新機可略過部署。修改 repo 時仍須遵守治理與驗證規則。`governance/`、`templates/` 與 `experiments/` 均不參與核心啟動。新增功能時，只有執行對應命令才能載入選配相依套件或檢查外部服務。

## 職責邊界

### 設定來源與命令入口

修改工具設定時，直接編輯 `config/<工具>/`。既有的 mise、uv、Ghostty 和 Starship 連結若指向舊目錄，需改指向 `config/` 下的對應檔案。Git 與 SSH 直接引用 `config/git/` 下的公開範本。

命令入口留在 `bin/`，依自身位置載入 `lib/` 的實作。需要整組部署的 Bridge 放在 `integrations/`。

- [bootstrap](lib/bootstrap.py) 負責載入器的預檢、預演、建立與驗證，與 doctor 共用 [ZDOTDIR 與載入器判定規則](lib/shell_loaders.py)。[context](lib/context.py) 查詢工作樹和工具入口。
- `bin/dotfiles doctor` 透過 [diagnose](lib/doctor/__init__.py) 統整診斷結果與結束碼。個別檢查放在 `lib/doctor/`，版本判定與供應鏈檢查共用 [tool_versions.py](lib/tool_versions.py)。
- GitNexus 與 PII 模組分別放在 `lib/gitnexus/` 和 `lib/pii/`。實驗可引用共用實作。日常命令應能在缺少 `experiments/` 時運作，例如語意掃描與評測共用[推論模組](lib/pii/semantic.py)，合成案例只供評測使用。

測試依功能放在 `tests/<領域>/`，跨領域測試與共用輔助程式留在 `tests/`。`tests/pii/` 驗證正式掃描、推論與文字處理，不依賴實驗目錄。`tests/experiments/` 驗證[語意評測](experiments/pii-semantic/README.md#離線重跑)程式與合成語料。離線測試與主機檢查的命名及執行方式見 [Python 開發環境](README.md#python-開發環境)。

### 系統套件與使用者設定

nix-darwin 透過 Homebrew 管理系統套件。套件清單只維護在 `nix/homebrew-manifest.nix`。

Zsh 直接載入 `shell/` 的 PATH、aliases 與補全。家目錄的 `.zshenv` 和 `.zprofile` 引用 `shell/` 的啟動模組，私人設定留在 repo 外。

### 工具版本與命令入口

`config/mise/` 宣告工具版本，`shell/` 決定 PATH 的搜尋順序。當命令命中 `bin/mise-cli/` 或 `bin/mise-only/` 的轉接入口時，由 mise 依工作目錄選版。

### 共用規則與專案規則

`agent-config/AGENTS.md` 保存跨專案共用指令，根目錄的 `AGENTS.md` 定義本 repo 的操作邊界。Codex App 與 Pi 依專案指令按需執行 `bin/dotfiles context --summary`。

## 延伸閱讀

- 判斷新工具由誰管理，查[管理樹](docs/tool-management-design.md#管理樹)。
- 確認哪些設定留在本機，查[納管範圍與例外](docs/environment-coverage.md)。
- 調整 Agent 載入的內容，查[Agent 規則分工](docs/agent-governance.md)。
