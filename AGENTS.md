# Dotfiles 操作邊界

修改前確認工作樹，保留既有變更。按需查閱[設定來源](docs/maintenance.md#設定來源)與[架構概覽](ARCHITECTURE.md)。工具分工以[設計文件](docs/tool-management-design.md)為準。

需要確認工作樹或工具入口時，在目前目錄執行 `/opt/homebrew/bin/python3 -IB "$HOME/.dotfiles/bin/dotfiles" context --summary`。無法確認時保留 `unknown`。入口異常時先做唯讀診斷，勿自行安裝或修復。

## 修改範圍

- 只改本 repo 經審閱的非機密來源。勿修改業務 repo 或舊 nix-darwin repo，也勿將兩者匯入 Nix store。
- 本 repo 已公開，檔案與提交訊息不得含私人資料。處理身分、本機設定或稽核前，先讀 [PII 管理指南](docs/pii-management.md)。
- 不讀歷史紀錄、憑證、`.env`、連線秘密或 Agent 對話。私人備份、環境傾印、產物與診斷紀錄不得加入 Git。
- 遵守 [.editorconfig](.editorconfig)，避免重排無關內容。用 `bin/lint --editorconfig` 驗證。
- 保留現有命令、全域 Node 24.24.0 與專案 mise override。`uv`、`pnpm` 僅用 mise。勿擅自升級 inputs 或工具，也勿自動移除相依套件。
- `.zshenv`、`.zprofile` 維持一般檔案，引用 `shell/`。勿複製私人 `.zshrc`，驗證時避免完整載入。私人設定與外部 hook 須另行審閱。
- Zsh 直接載入 `shell/`，不依賴 Nix 建置。保留 `bin/dotfiles-homebrew check/apply`，未經授權不更新 nixpkgs 或 nix-darwin。

## 驗證與授權

- 依[日常驗證](docs/maintenance.md#日常驗證)選用受控測試，避免執行企業工具、未知 hook、同步及 Agent 工作。
- 寫入 HOME 或使用 Nix daemon 需要權限時，走標準核准流程。不得繞過 sandbox 或 GUI 權限限制，也不得自行清理、信任 tap 或修改系統權限。
- 依[建置與套用](docs/maintenance.md#建置與套用)完成建置與比較，備妥回復方案並取得授權後才執行 activation。Darwin 首次啟用前另須審閱系統框架變更。
- 提交、建立遠端與推送須分別取得明確授權。依[提交規範](docs/maintenance.md#提交規範)明確暫存、逐檔審閱並使用 Gitmoji。必要的原因、驗證與回復限制寫入正文。

## 規則與檢查

| 規則 | 執行方式 |
| --- | --- |
| `lib/` 不直接載入技能或整合工具的 CLI。需要呼叫時用 `checked_process` 限定命令與參數 | prek 與 CI 執行 `python3 -IB tests/governance/architecture.py` |
| EditorConfig 的檔名以 `--` 分隔，保留換行與失敗狀態 | 本機與 CI 執行 `python3 -IB tests/governance/test_editorconfig.py` |
| TLC 的 `.cfg` 檔名使用小寫，模型檔保留模組名稱 | `bin/lint --repo` 的 `repo-filename` 與 `tests/governance/alint-policy.zsh` |
