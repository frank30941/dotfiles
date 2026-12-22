# Dotfiles

用 Git 管理個人 macOS 開發環境。換機時，先離線建立可用的 Zsh 環境，再按需加裝工具。平時可以追蹤設定變更，查出每個專案實際使用的工具版本。

[新機設定](docs/setup/macos-migration.md) · [架構概覽](ARCHITECTURE.md) · [維護指南](docs/maintenance.md) · [文件索引](docs/README.md)

## 主要特色

- **終端機** — 共用 Zsh 的 PATH、別名與補全設定，搭配 Ghostty 和 Starship 自訂外觀。
- **開發工具** — mise 管理全域版本，也能依專案切換版本。uv 負責開發用的 Python 與虛擬環境。
- **系統套件** — 用 nix-darwin 宣告由 Homebrew 安裝的命令列工具與圖形介面應用程式。
- **AI 協作** — 多個 Agent 共用指令與公開技能，各專案保留自己的操作規則。
- **環境檢查** — 新機初始化後可驗證 Zsh 載入結果，日常可診斷工具路徑，提交前會檢查個資與機密資訊。

## 架構圖

```mermaid
flowchart TD
    repo["Dotfiles · 非機密設定"]
    repo --> core["核心"]
    repo --> optional["選配模組"]
    core --> shell["Zsh 啟動與 PATH"]
    optional --> terminal["終端機外觀<br/>Ghostty、Starship"]
    optional --> tools["開發工具<br/>mise、uv"]
    optional --> system["系統管理<br/>nix-darwin、Homebrew"]
    optional --> agents["AI 協作<br/>共用指令與技能"]
```

## 設計理念

- **核心可獨立運作** — Zsh 直接載入 `shell/`。只改別名或補全時，重新載入對應設定即可，不必重建 Darwin 系統。
- **每項工具都有明確的管理者** — 例如 Homebrew 安裝 mise，mise 安裝 uv，uv 管理 Python。要調整版本時，可循[管理樹](docs/tool-management-design.md#管理樹)找到負責的工具。
- **公私分離** — Git 只追蹤可公開的設定與範本。私人 `.zshrc`、憑證和備份留在 repo 外。
- **先驗證，再套用** — 新機設定先預演並備份。變更 Darwin 設定時，先建置、比較差異並確認回復方式，取得授權後才啟用。

## 快速開始

- **設定新 Mac** — 依 [macOS 遷移指南](docs/setup/macos-migration.md) 預演並備份，再用 `bootstrap` 建立缺少的 Zsh 載入器。通過 `verify` 後，再挑選需要的[選配模組](ARCHITECTURE.md#核心與選配模組)。
- **修改既有設定** — 先讀 [AGENTS.md](AGENTS.md) 確認操作邊界，依[開始工作](docs/maintenance.md#開始工作)檢查工作樹，再查[設定來源](docs/maintenance.md#設定來源)與[日常驗證](docs/maintenance.md#日常驗證)。

## 專案目錄

| 用途 | 根目錄下的資料夾與分工 |
| --- | --- |
| 環境設定 | [config/](config/) 工具設定與版本、[shell/](shell/) zsh 啟動與 PATH、[nix/](nix/) 系統套件與排程 |
| Agent 設定 | [AGENTS.md](AGENTS.md) 專案指令、[agent-config/](agent-config/) 共用指令與技能 |
| 工具與整合 | [bin/](bin/) 命令入口、[lib/](lib/) 共用 Python 模組、[integrations/](integrations/) 可獨立部署的整合工具 |
| 規範與範本 | [governance/](governance/) 跨 repo 檢查基準、[.github/](.github/) GitHub Actions 工作流程、[templates/](templates/) 新專案範本 |
| 開發與維護 | [docs/](docs/) 設計文件與操作指南、[tests/](tests/) 測試程式與資料、[experiments/](experiments/) 實驗性程式 |

## 常用命令

在 repo 根目錄執行下列命令。

| 想確認什麼 | 命令 |
| --- | --- |
| 新機初始化會變更哪些檔案 | `python3 -IB bin/dotfiles bootstrap --plan` |
| Zsh 載入器是否設定完成 | `python3 -IB bin/dotfiles verify` |
| 目前工作樹與工具入口 | `bin/dotfiles context --summary` |
| 工具路徑與環境異常 | `bin/dotfiles doctor` |

## 延伸文件

- [維護指南](docs/maintenance.md)涵蓋設定來源、測試、提交與建置流程。
- [工具管理操作指南](docs/tool-management-guide.md)說明如何比較建置結果與套用設定。
- [故障排查與回復](docs/tool-management-runbook.md)說明遇到異常時如何判斷影響範圍與回復環境。

## 授權

本專案的原創程式碼與文件採用 [MIT 授權](LICENSE)。
