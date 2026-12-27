# 環境納管範圍與例外

先從[管理樹](tool-management-design.md#管理樹)找出宣告來源，再用 `bin/dotfiles doctor` 核對目標機器。清單只說明管理責任，無法證明工具已安裝、服務已啟用或整台 Mac 可重建。

## 已納管

| 範圍 | 來源與驗證入口 |
| --- | --- |
| Shell 與終端 | `shell/` 提供啟動與互動模組，`config/starship/`、`config/ghostty/` 提供外觀設定。依 [維護指南](maintenance.md#日常驗證) 分模式測試 PATH |
| 系統工具與排程 | `nix/homebrew-manifest.nix` 與 Darwin 模組宣告安裝範圍及 LaunchAgent。分別核對套件、註冊與[執行結果](reference/local-schedules.md) |
| 開發工具 | `config/mise/config.toml` 與 `config/mise/development-tools.toml` 管理全域預設。依 [mise 指南](tools/mise-tools.md) 驗證入口與專案 override |
| Python 打包工具 | `config/uv/pyinstaller.toml` 固定直譯器和套件版本。依[換機流程](tools/python-management.md#在新機重建-pyinstaller)用 uv 重建，再用 `doctor` 核對版本與入口 |
| 身分與 Agent | 只管理[身分範本](setup/git-identities.md)、[共用規則](tools/agent-config.md)及 [MCP 入口](tools/mcp.md) |

## 外部入口與後續整合

- `.zshrc`、外部 SDK、補全與私人模組須逐段審閱。先確認呼叫順序，再抽出非機密邏輯，保留外部載入入口。
- 逐項核對舊版本檔、IDE、廠商服務及清單外工具的使用者與相依關係。不要根據舊清單重新啟用服務，也不要搬移快取、虛擬環境或 `node_modules`。
- 私人身分、路徑對應、專案環境、Agent 信任與服務註冊由各機器管理。移轉時依[新機指南](setup/macos-migration.md)重建。

## 系統與安全例外

macOS 內建工具、Nix daemon、PAM、sudo 與系統權限需獨立審閱。私鑰、Keychain、登入狀態與連線資料留在安全儲存區，勿放入 Git 或 Nix store。

## 驗收準則

先備份，再比較變更前後的解析結果與功能。各項變更須能追溯來源、部署入口、驗證及[回復方式](tool-management-runbook.md)。實際盤點結果與備份索引留在 repo 外。
