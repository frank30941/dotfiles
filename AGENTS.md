# Dotfiles 操作邊界

開始或恢復工作時，只需依[初始化指南](docs/agent-bootstrap.md#確認啟動摘要)判讀或補查五欄摘要。無法確認時保留 `unknown`。入口異常時先做唯讀診斷，勿自行安裝或修復。

修改前讀 [README](README.md)，確認工作樹並保留既有變更。依[設定來源](README.md#設定來源)選讀相關指南。跨模組修改、調整目錄或新增元件時，先查[架構概覽](ARCHITECTURE.md)。工具分工以[設計文件](docs/tool-management-design.md)為準。

## 修改範圍

- 新增或修改檔案時依路徑遵守 [.editorconfig](.editorconfig)，避免重排無關內容。用 `bin/lint --editorconfig` 驗證。
- 本 repo 已公開，檔案與提交訊息都不得含私人資料。處理身分、本機設定或稽核時，先讀 [PII 管理指南](docs/pii-management.md)。
- 只改本 repo 經審閱的非機密來源。勿修改業務 repo 或舊 nix-darwin repo，也勿將兩者匯入 Nix store。
- 不讀歷史紀錄、憑證、`.env`、連線秘密或 Agent 對話。私人備份、環境傾印、產物與診斷紀錄不得加入 Git。
- 保留現有命令、全域 Node 24.24.0 與專案 mise override。`uv`、`pnpm` 僅用 mise。勿擅自升級 inputs 或工具，也勿自動移除相依套件。
- `.zshenv`、`.zprofile` 維持一般檔案，引用 `shell/`。勿複製私人 `.zshrc`。私人設定與外部 hook 須另行審閱。
- Home Manager 維持 standalone，僅管理既有模組。nix-darwin 接管 Homebrew 前保留 `bin/dotfiles-homebrew check/apply`。新增 nix-darwin input 時保留 nixpkgs 與 Home Manager 的 lock 節點。

## 驗證與授權

- 依[日常驗證](README.md#日常驗證)選用受控測試，避免載入完整 `.zshrc` 或執行企業工具、未知 hook、同步及 Agent 工作。
- 寫入 HOME 或使用 Nix daemon 需要權限時，走標準核准流程。不得繞過 sandbox 或 GUI 的權限限制，也不得自行清理、信任 tap 或修改系統權限。
- 依[建置與套用](README.md#建置與套用)完成建置與比較，備妥回復方案並取得授權後才執行 activation。Darwin 首次啟用前另須審閱系統框架變更。
- 提交須獲授權，依[提交規範](README.md#提交規範)明確暫存並逐檔審閱，使用 Gitmoji。必要的原因、驗證與回復限制寫入正文。建立遠端或推送須另獲明確授權。
