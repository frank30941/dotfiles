# Dotfiles

這個 repo 管理 `~/.dotfiles` 的非機密設定。先讀 [AGENTS.md](AGENTS.md) 確認操作邊界，再依任務查[設定來源](#設定來源)。新機移轉從 [macOS 指南](docs/setup/macos-migration.md) 開始。

## 開始工作

1. 用 `git rev-parse --show-toplevel` 確認工作樹根目錄，再用 `git status --short` 檢查並保留既有變更。
2. 啟用受信任的專案入口後，Codex 與 Pi 啟動時會提供工作樹與工具入口摘要。若未收到，或切換目錄、PATH、虛擬環境後需要確認來源，在同一環境執行下方命令。信任設定與新工作階段驗收見 [Agent 初始化指南](docs/agent-bootstrap.md)。

   ```sh
   /opt/homebrew/bin/python3 -IB "$HOME/.dotfiles/bin/dotfiles" context --summary
   ```

3. 只讀取任務所需的來源。不要載入完整私人 `.zshrc`、執行未知 hook，或將憑證、環境傾印、備份與診斷產物放入 Git 或 Nix store。

## 設定來源

| 任務 | 修改入口 | 套用方式或限制 |
| --- | --- | --- |
| Agent 規則與啟動摘要 | `AGENTS.md`、`agent-config/AGENTS.md`、`.codex/hooks.json`、`.pi/extensions/`、`bin/dotfiles` | [共用設定](docs/tools/agent-config.md)與專案信任分開驗證 |
| zsh 啟動與 PATH | `shell/` | `~/.zshenv`、`~/.zprofile` 引用來源，下次載入生效。私人設定與 `.zshrc` 留在 repo 外 |
| 開發工具與 Python | `mise/config.toml`、`mise/development-tools.toml`、`uv/uv.toml` | 保留全域 Node 24.22.3、專案 override 和 uv 的 `only-managed`，不改寫 shell 的 `python3` |
| Home Manager | `nix/home.nix`、`nix/modules/zsh/` | 維持 standalone，管理既有連結、aliases 與補全 |
| Homebrew 與系統排程 | `nix/homebrew-manifest.nix`、`nix/modules/darwin/` | 由 nix-darwin 套用。保留 `bin/dotfiles-homebrew` 相容入口，不自行升級、清理或信任 tap |
| 終端外觀與 Git 身分 | `starship/starship.toml`、`ghostty/config.ghostty`、`git/` | 修改來源，保留各 repo 的 Git 身分 |
| 本機工具設定驗證 | [GitNexus](bin/gitnexus_local.py)、[OpenViking](bin/openviking-mcp-readonly/bridge.mjs) | `~/.config/dotfiles-local-tools/`（`0700`）與其中的 `gitnexus.json`、[`gitnexus-runtime.json`](docs/setup/macos-migration.md#本機工具設定)、`openviking.json`（`0600`）須由目前使用者擁有，勿納入 Git |

完整分工見[管理樹](docs/tool-management-design.md#管理樹)、[納管範圍](docs/environment-coverage.md)與[文件索引](docs/README.md)。

## PATH 與工具優先順序

`bin/mise-only/` 排在最前，只提供 `uv` 和 `pnpm`。兩者由 mise 依工作目錄選版，找不到專用安裝時直接失敗。不要改用 Corepack、Codex fallback 或新增 Homebrew／Nix 頂層安裝。

其他命令保留虛擬環境與呼叫端前綴。`node`、`npm`、`npx` 經 [mise 轉接入口](docs/tools/mise-tools.md#指定-cli-的-mise-入口)選版。排查順序時先看 [startup-path.zsh](shell/startup-path.zsh) 和 [node-path.zsh](shell/node-path.zsh)，再看 [managed-path.zsh](shell/managed-path.zsh) 如何處理固定版本目錄及 oMLX。只有在 `pnpx` 仍由 mise shim 接手時，才略過 pnpm 版本目錄。

## 日常驗證

遇到入口異常時，執行 `bin/dotfiles doctor` 做[唯讀診斷](docs/tool-management-guide.md#唯讀診斷)。需要確認目前 zsh 的 alias、函式或回呼時，在該 shell 執行 `dotfiles-shell-context`。完整 `bin/dotfiles context` JSON 含路徑，勿直接貼入報告。

修改後從 repo 根目錄選用相關檢查。回報實際結果與未驗證範圍，區分受控測試、正式工作階段、GUI 與 MCP。

| 變更 | 檢查命令 |
| --- | --- |
| 程式與設定 | `bin/lint` |
| Shell 與 PATH | `bin/lint --path-test`、`python3 -B tests/late-shell-path.py`、`python3 -B tests/local-modules-pyenv.py` |
| mise 選版與入口 | `python3 -B tests/mise-selection.py`、`python3 -B tests/mise-only.py`、`python3 -B tests/mise-cli.py` |
| Agent 初始化 | `python3 -B tests/context.py`、`node tests/session-context.mjs`、`python3 -B tests/agent-config.py` |
| 診斷與磁碟盤點 | `python3 -B tests/doctor.py`、`python3 -B tests/disk-watch.py` |
| 文件 | `markdownlint-cli2 README.md`，依實際變更指定檔案 |

## 提交規範

獲授權後逐檔審閱，用 `git add -- <檔案清單>` 明確暫存並檢查 `git diff --cached`。禁止 `git add .`。提交前用 `python3 -IB bin/check-public-commit` 核對公開身分與私人路徑，保留[提交前檢查](docs/supply-chain-security.md#提交前檢查)。

推送須另獲授權。推送前依 [PII 管理指南](docs/pii-management.md#推送前)核對推送範圍並掃描秘密。

新 checkout 先依 [Gitleaks 掃描](docs/supply-chain-security.md#gitleaks-掃描)準備專案專用版本，再檢查既有 hook。獲授權後，依缺少的項目用 `prek install` 安裝 pre-commit、用 `prek install --hook-type commit-msg` 安裝 commit-msg。`bin/pre-push` 需另行連結，勿覆蓋既有 hook。

每筆提交聚焦一個目的，格式為 `<emoji> <英文動詞開頭的簡潔摘要>`，例如 `🐛 Fix npm metadata detection in doctor`。修正用 🐛、功能用 ✨、工具升級用 ⬆️、文件用 📝、重構用 ♻️。不加 scope、`fix:` 或 `feat:` 前綴。正文與摘要空一行。

## 建置與套用

只修改 `shell/` 不需 Nix rebuild。Home Manager 來源經審閱、授權提交且工作樹乾淨後，依序執行 `bin/dotfiles preflight`、`bin/dotfiles build`、`bin/dotfiles check`。缺少 store 產物時，即使使用離線模式，建置仍可能連網。

確認差異、備妥回復方案並取得授權後，才執行 `bin/dotfiles activate`。Darwin 另依[操作指南](docs/tool-management-guide.md)建置與審閱，不手改生成連結或 `/nix/store`。

## 回復

依 [Runbook](docs/tool-management-runbook.md#回復) 判斷回復範圍。`bin/dotfiles rollback` 僅適用於[符合條件的 Home Manager activation](docs/tool-management-runbook.md#home-manager-回復條件)，不會還原 Git、私人 shell 檔案或 Homebrew 套件。

## 授權

本專案的原創程式碼與文件採用 [MIT 授權](LICENSE)。收錄的 OpenViking 共用程式庫沿用 [Apache License 2.0](bin/openviking-mcp-readonly/vendor/LICENSE)，來源與適用檔案見[第三方授權聲明](THIRD_PARTY_NOTICES.md)。
