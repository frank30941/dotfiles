# Dotfiles 架構概覽

這個 repo 保存非機密設定、管理工具與驗證程式。修改既有設定時，直接從 [README 的設定來源](README.md#設定來源)查找檔案。需要判斷新元件的歸屬或追查跨目錄相依關係時，再看下方的分工。

## 目錄配置

```text
.
├── nix/           nix-darwin 與 Home Manager 宣告、Homebrew 套件清單
├── homebrew/      Homebrew 套件清單的相容入口
├── mise/          開發工具與版本宣告
├── uv/            uv 的 Python 管理設定
├── shell/         zsh 啟動模組與 PATH 順序
├── git/           Git 設定與身分範本
├── ghostty/       終端機設定
├── starship/      Shell 提示字元設定
├── agent-config/  Agent 共用指令、技能與設定範例
├── .codex/        Codex 專案啟動 hook
├── .pi/           Pi 專案擴充功能
├── bin/           命令入口、共用模組與工具整合程式
├── config/        隱私掃描政策與規則範例
├── governance/    跨 repo 共用的檢查基準與範例
├── .github/       GitHub Actions 工作流程
├── templates/     新專案範本
├── experiments/   實驗性程式
├── tests/         測試程式與測試資料
└── docs/          設計文件、操作指南與回復程序
```

## 職責邊界

### 系統套件與使用者設定

nix-darwin 透過 Homebrew 管理系統套件。套件清單只維護在 `nix/homebrew-manifest.nix`，`homebrew/manifest.nix` 直接引用這份清單。

Home Manager 獨立管理使用者設定的連結、aliases 與補全。家目錄的 `.zshenv` 和 `.zprofile` 引用 `shell/` 的啟動模組，私人設定留在 repo 外。

### 工具版本與命令入口

`mise/` 宣告工具版本，`shell/` 決定 PATH 的搜尋順序。當命令命中 `bin/mise-cli/` 或 `bin/mise-only/` 的轉接入口時，由 mise 依工作目錄選版。

### 共用規則與專案規則

`agent-config/AGENTS.md` 保存跨專案共用指令，根目錄的 `AGENTS.md` 定義本 repo 的操作邊界。`.codex/` 和 `.pi/` 的啟動入口都透過 `bin/dotfiles` 取得環境摘要。

## 延伸閱讀

- 判斷新工具由誰管理，查[管理樹](docs/tool-management-design.md#管理樹)。
- 確認哪些設定留在本機，查[納管範圍與例外](docs/environment-coverage.md)。
- 調整 Agent 載入的內容，查[Agent 規則分工](docs/agent-governance.md)。
