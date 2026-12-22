# 文件總索引

[回到日常使用入口](../README.md)。本目錄依閱讀目的分類：核心文件保留穩定路徑，安裝與工具指南放入子資料夾。外部備份與回復方法請查 Runbook。

## 核心規則與操作

| 文件 | 何時閱讀 |
| --- | --- |
| [Dotfiles 維護指南](maintenance.md) | 查找設定來源、排查 PATH、選用測試、提交變更與套用設定 |
| [環境摘要判讀](agent-bootstrap.md) | Codex App 與 Pi 按需查詢工作樹與工具入口、處理異常 |
| [跨 Repo 治理基準](governance.md) | 選用 Core、Agent、Supply Chain 與自訂 Project 規則 |
| [Agent 規則分工](agent-governance.md) | 決定規則放在哪裡、哪些資料按需讀取，以及哪些驗證須獨立維護 |
| [PII 管理指南](pii-management.md) | 判斷哪些資料可提交、稽核公開內容、處理誤提交與外洩 |
| [PII 偵測設計](privacy-design.md) | 執行離線掃描、設定私人規則、判讀結果與確認涵蓋範圍 |
| [納管範圍與例外](environment-coverage.md) | 判斷哪些設定由 dotfiles 管理、哪些留在外部 |
| [管理樹與工具管理設計](tool-management-design.md#管理樹) | 一覽管理者、設定來源、專案與私人邊界，以及新項目歸屬 |
| [Darwin 驗證需求](darwin-doctor-requirements.md) | 查閱 Doctor、lint、eval 與 build 的責任及驗收條件 |
| [工具管理操作指南](tool-management-guide.md) | 修改宣告、建置、比較與套用 |
| [Runbook](tool-management-runbook.md) | 異常診斷、備份條件與回復 |
| [供應鏈來源與更新規則](supply-chain-security.md) | 安裝或更新工具前，確認來源、版本與提交檢查 |

## 安裝與身分：`setup/`

| 文件 | 用途 |
| --- | --- |
| [其他 Mac 安裝／移轉](setup/macos-migration.md) | shell-only 與完整 Nix 路徑的準備、套用與驗收 |
| [Git 身分管理](setup/git-identities.md) | 個人／公司身分範本及既有 repo 的處理方式 |

## 工具維護：`tools/`

| 文件 | 用途 |
| --- | --- |
| [mise 開發工具](tools/mise-tools.md) | 全域版本、專案 override、驗證與回復 |
| [alint](tools/alint.md) | 檢查必要檔案、文件連結與命令入口，區分工作樹和暫存區 |
| [Python 管理](tools/python-management.md) | uv 管理的 Python 與既有環境處理 |
| [Pi](tools/pi.md) | 安裝、更新與本機擴充邊界 |
| [本機 LLM：oMLX](tools/omlx.md) | 安裝來源、模型資料與本機驗收 |
| [Codex 與 Pi 共用設定](tools/agent-config.md) | 全域規則、自建技能、載入順序與回復 |
| [Skills Manager CLI](tools/skills-manager-cli.md) | 獨立 Nix profile、相容性與回復 |
| [Yaak 自行編譯](tools/yaak.md) | App 建置、更新及版本回復 |
| [Yaak 資料管理](tools/yaak-data.md) | 工作區、環境、Cookie 與私人資料邊界 |
| [Cortex MCP](tools/cortex-mcp.md) | 本機啟動入口與來源、權限邊界 |
| [MCP 管理總覽](tools/mcp.md) | 非機密清單、版本依據、共用入口與應用程式管理分工 |

## 補充參考

| 文件／目錄 | 定位 |
| --- | --- |
| [Python 專案與排程原則](reference/python-projects.md) | 管理專案環境、鎖定依賴與切換排程入口 |
| [本機排程查驗與停用](reference/local-schedules.md) | 核對宣告、註冊、最近結果與停用方式 |
| [Python 專案範本](../templates/python-project/README.md) | 手動採用，不自動修改專案 |

## 文件維護方式

- 根目錄 [README](../README.md) 介紹專案與常用命令。設定來源、驗證步驟與提交規範集中在[維護指南](maintenance.md)。
- 核心規則維持本目錄既有檔名，避免破壞專案與本機指引的引用。
- 安裝文件放 `setup/`，工具文件放 `tools/`，補充參考放 `reference/`；只有形成明確類別時才新增資料夾。
- Runbook 保留操作與回復條件。逐機紀錄、實際排程、備份索引及驗收輸出存放於 repo 外。
- 搬動文件時同步更新相對連結與本索引；秘密、環境傾印、私人備份及診斷 log 不入庫。
