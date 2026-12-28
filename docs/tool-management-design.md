# 工具管理設計

本文件說明目前的管理分工與來源。dotfiles 保存個人非機密宣告；各管理工具負責自己的安裝與套用。版本以設定檔為準，實際入口由 doctor 診斷；下方管理樹不另複製一份版本清單。

## 管理樹

```text
本機環境
├── dotfiles：非機密來源、入口、驗證與回復指引
│   ├── 系統工具：nix-darwin → Homebrew
│   │   ├── 宣告：nix/homebrew-manifest.nix
│   │   ├── 範圍：指定 formula 與 GUI casks
│   │   └── 相容檢查／回復入口：bin/dotfiles-homebrew
│   ├── 唯讀磁碟盤點：nix-darwin user LaunchAgent
│   ├── 使用者設定
│   │   ├── Zsh 啟動、PATH、aliases 與補全：shell/
│   │   ├── Prompt 外觀：config/starship/starship.toml
│   │   └── Git 身分範本：config/git/
│   ├── 開發工具：mise（由上層 Homebrew 安裝管理器本體）
│   │   ├── 全域版本：config/mise/development-tools.toml
│   │   ├── 全域設定：config/mise/config.toml
│   │   ├── 指定 CLI 入口：bin/mise-cli/ → shim → 選定版本
│   │   ├── Node 內附 Corepack：config/mise/retained-cli.toml 僅供診斷
│   │   ├── pnpm：由 mise 安裝，供專案套件管理使用
│   │   └── uv：由 mise 安裝，管理開發用 Python、虛擬環境與工具
│   │       └── PyInstaller 打包環境：config/uv/pyinstaller.toml
│   ├── 獨立流程與整合
│   │   ├── Skills Manager CLI：獨立 Nix 封裝與操作指南
│   │   ├── Yaak：建置／資料管理指南，產物與資料在外部
│   │   ├── Pi GPUI Bridge：通用通訊與部署工具，任務設定留在 repo 外
│   │   └── MCP／Pi 擴充：非機密索引、已審閱入口與維護指南
│   └── 共用檢查
│       ├── doctor：宣告、Darwin generation、LaunchAgent、載入入口、已知安裝 metadata 與 PATH
│       ├── lint／tests：靜態檢查與受控行為驗證
│       └── prek：提交檢查與 Gitmoji 訊息格式
├── 各專案：自行管理，不由 dotfiles 改寫
│   ├── 工具版本覆寫、套件管理器選擇與 lockfile
│   └── 專案依賴、測試設定與資料
└── 本機與外部管理者：內容留在 repo 外
    ├── Determinate Nix daemon、macOS 與企業服務
    ├── 私人 .zshrc、外部 hooks、SDK 與補全 cache
    ├── 認證、秘密 env、私人連線設定
    └── 工具安裝產物、技能內容、使用者資料與備份
```

這棵樹表示管理責任，不代表 shell 載入順序，也不表示子項全部由同一次 activation 套用。`shell/` 與 Starship 的直接載入／連結不依賴 Darwin rebuild。實際優先順序見 [維護指南 的 PATH 說明](maintenance.md#path-與工具優先順序)。

### 套件管理器的分工

mise 管工具版本，pnpm 管採用它的專案依賴；既有專案使用 npm 或 Yarn 時，保留該專案的選擇與 lockfile。mise 的 `npm:` backend 表示套件來源，目前這批 CLI 安裝沿用 npm 並停用安裝腳本，不因日常使用 pnpm 就改變安裝後端。

Yarn 入口透過 mise 的 Corepack 選版，pnpm 宣告優先於 Corepack，避免遮蔽專用 pnpm。Node 內附的 Corepack 另以清單供診斷，不重複安裝或執行 `corepack enable`；來源與限制見 [mise 工具](tools/mise-tools.md#其餘-cli-與保留安裝的例外)。

### Agent 技能與執行環境的分工

mise 管理開發工具版本及執行環境，也可提供與工具版本綁定的技能；Skills Manager 繼續管理共用及個人技能、部署預演與公私分離。每份技能只由一個管理器負責，不讓兩者覆寫同名入口。

mise 2026.12.20 的隔離實驗驗證了技能宣告、不同 Agent 目錄的連結、同名衝突保護及清除自有連結。通用 `[skills]` 仍為實驗性功能，現行設定不啟用全域 `auto_sync` 或 `prune`，也不取代 Skills Manager 的資料庫及部署流程。先以獨立的 Agent 工作階段驗證版本選擇、技能探索與回復，再決定正式導入範圍。

依 [mise 官方整合指南](https://mise.jdx.dev/agents/shells.html)，Codex 的插件提供指引，讓 Agent 透過 `mise exec` 或 `mise run` 使用專案環境；Pi 的插件會取代 Bash 工具。後者須先確認與既有擴充功能相容。兩者都不應自行信任專案或安裝缺少的工具；Pi 的環境查詢失敗時會保留原執行環境，因此仍需核對實際選版。正式插件不在本次導入範圍。

### 新項目放哪裡

| 項目 | 管理位置 | 驗證與回復 |
| --- | --- | --- |
| 系統工具或指定 GUI | Nix 的 Homebrew 清單 | 比較清單與 Darwin 產物；套件降版另行處理 |
| 全域開發 runtime／CLI | mise 宣告；需要時才加指定轉接入口 | doctor、選版與 PATH 受控測試；依當次回復方案處理 |
| 尚不適合搬移的 CLI | 保留安裝清單與工具指南 | 只核對版本及入口；先審閱原生建置或下載行為 |
| 共用非機密 shell 設定 | shell／Starship | 保留載入位置，驗證後按來源類型回復 |
| 專案工具與依賴 | 該專案的設定與 lockfile | 由專案驗證，不改成全域預設 |
| 秘密、私人連線與使用者資料 | repo 外 | 依私人備份與應用程式流程回復 |

每個元件只設一個主要管理者與一份版本來源；管理樹只列一次，其他文件引用該來源。管理器本體的安裝與它管理的套件分層表示，不重複宣告。轉接入口只負責轉交，不另管理版本；保留安裝清單中的套件不再加入一般 mise 安裝宣告。不要為了樹狀整齊重裝工具、搬移私人內容或新增一層包裝器。操作見 [管理指南](tool-management-guide.md)，回復見 [Runbook](tool-management-runbook.md)，詳細邊界見 [納管範圍](environment-coverage.md)。

## 分工與範圍

nix-darwin 管理 [Homebrew 清單](../nix/homebrew-manifest.nix)與[使用者 LaunchAgent](../nix/hosts/darwin.nix)。mise 管理開發工具版本。Darwin 使用 `nix.enable = false`，保留既有 daemon。Zsh 直接載入 `shell/`，修改後不需重建 Darwin。

套用既有清單時不新增 GUI、字型、tap 或套件。保留 Homebrew 安裝與套件來源，不引入 nix-homebrew，不改 macOS 偏好、PAM、企業服務或私人 `.zshrc`。

開發環境使用 uv 安裝的 Python，避免 Homebrew 更新或 cleanup 移除虛擬環境引用的直譯器。Homebrew formula 的 Python 相依套件仍由 Homebrew 管理；移除前須同時檢查 formula 相依關係與外部虛擬環境，不能只依賴 autoremove 的判斷。uv 設定由使用者設定連結至 repo，不納入 Darwin activation，也不改 shell 的 Python PATH。設定與遷移步驟見 [Python 管理](tools/python-management.md)。

Yaak 採自行編譯的獨立更新流程，dotfiles 僅記錄來源版本、建置方式及回復程序。原始碼 checkout、App 產物、使用者資料與備份留在 repo 外，不匯入 Nix store，也不新增 Homebrew `yaak` cask。編譯沿用既有 mise 工具；App 內附的 Node 依上游版本與雜湊取得，不改全域 Node。建置採上游預設功能，不啟用官方發行設定的 `license`／`updater`；保留 MIT 聲明，不修改授權檢查。版本與操作細節見 [Yaak 自行編譯](tools/yaak.md)。

API 請求統一由 Yaak 管理，每個專案使用一個工作區，環境與 Cookie 依實際用途區分。dotfiles 另記錄[資料管理約定](tools/yaak-data.md)，不宣告或同步工作區資料、認證、Cookie、規格與附件；資料整理也不隨 Nix activation 執行。

## 來源與版本

- `nix/flake.nix` 匯出 `darwinConfigurations.local` 和獨立 CLI 套件。
- nix-darwin 26.11 跟隨 flake 的 `nixpkgs-26.11`，由 `flake.lock` 固定版本。
- nix-darwin 的 Homebrew 模組依 `nix/homebrew-manifest.nix` 產生 Brewfile 與套用命令。
- `bin/dotfiles-homebrew render/check/apply` 保留供獨立檢查與回復。Darwin 啟用後由 Darwin 套用變更，避免交替使用兩種流程。
- `bin/dotfiles` 提供[Darwin 預覽與建置命令](tool-management-guide.md#darwin-求值與建置)，不會自動啟用。

`bin/dotfiles` 依執行者的 UID 查詢系統帳號，拒絕 root 或與帳號不符的 HOME。建置時只將 `nix/` 白名單檔案與產生的 `account.json` 放入暫存 flake。Darwin 依 `username` 和 `homeDirectory` 設定主使用者與服務路徑，不讀私人設定，也不需要 `--impure`。這兩個值會進入本機 Nix store，不可加入密碼、金鑰或其他秘密。不要在 repo 建立 `account.json`。

## 保留版本的策略

Darwin Homebrew 設定明確使用 `autoUpdate = false`、`upgrade = false`、`cleanup = "none"`，並停用 analytics、安裝後 cleanup 及已安裝 dependents 檢查。每個 formula／cask 明確設定 `trusted = false`；停用 Homebrew shell integration，沿用目前 PATH。

首次套用前，官方生成的 Brewfile 必須通過唯讀 `bundle check --no-upgrade`。若有缺項就停止，不自動補裝。Homebrew 仍可能在未來安裝時更新必要依賴，因此這些選項不是版本鎖，也不能以 Nix generation rollback 宣稱 Homebrew 套件已降版。

Darwin 套用時保持 mise 宣告及現有工具版本不變，不執行 `mise install`、`brew upgrade`、cleanup 或自動信任 taps。

## 驗證與啟用條件

判讀 `doctor` 的 `Darwin source` 結果時，請參閱 [Darwin 驗證需求](darwin-doctor-requirements.md)。

比較新舊清單、lock 節點與 mise 宣告，確認管理範圍未擴張。分別記錄來源設定、[驗證](tool-management-guide.md#驗證)與[建置](tool-management-guide.md#darwin-求值與建置)結果，以及實際啟用狀態。受控測試不載入完整私人 `.zshrc` 或執行企業工具。

首次啟用也會影響 Homebrew 以外的系統設定。啟用前須[審閱產物與系統差異](tool-management-guide.md#首次啟用審閱範圍)、記錄原始狀態與可回復範圍，並取得變更授權。首次啟用沒有前一代時，須備妥[外部備份回復方案](tool-management-runbook.md#nix-darwin-回復)。

## 官方依據

- [nix-darwin Homebrew 選項](https://nix-darwin.github.io/nix-darwin/manual/#opt-homebrew.enable)
- [Determinate 與 nix-darwin 分工](https://determinate.systems/blog/nix-darwin-updates/)
