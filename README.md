# Dotfiles

用 Git 管理個人 macOS 開發環境，讓換機與日常維護更簡單。在新 Mac 上，可以先離線建立基本的 Zsh 環境，再依需要加入開發工具、終端機設定與 AI Agent。平時可追蹤設定變更，核對工具版本。

[新機設定](docs/setup/macos-migration.md) · [架構概覽](ARCHITECTURE.md) · [工具管理](docs/tool-management-design.md) · [文件索引](docs/README.md)

## 主要特色

- **系統套件** — 用 nix-darwin 宣告由 Homebrew 安裝的命令列工具與圖形介面應用程式。
- **開發工具** — 用 mise 管理全域工具版本，各專案仍可指定自己的版本。
- **終端機** — Zsh 直接載入 `shell/`，不必先建置 Nix。Ghostty 與 Starship 可分別設定。
- **AI 協作** — 集中管理多個 Agent 共用的指令與公開技能，保留各專案的操作規則。
- **公私分離** — `~/.dotfiles` 只保存非機密設定，私人設定與憑證留在 repo 外。
- **環境驗證** — 用 `verify` 核對 Zsh 初始化結果，用 `doctor` 以唯讀方式檢查工具路徑。

## 快速開始

- **設定新 Mac** — 依 [macOS 遷移指南](docs/setup/macos-migration.md) 預演並備份，再用 `bootstrap` 建立缺少的 Zsh 載入器。通過 `verify` 後，再挑選需要的[選配模組](ARCHITECTURE.md#核心與選配模組)。
- **修改既有設定** — 先讀 [AGENTS.md](AGENTS.md) 確認操作邊界，依[開始工作](#開始工作)檢查工作樹，再查[設定來源](#設定來源)與[日常驗證](#日常驗證)。

## 專案目錄

| 用途 | 根目錄下的資料夾與分工 |
| --- | --- |
| 環境設定 | [config/](config/) 工具設定與版本、[shell/](shell/) zsh 啟動與 PATH、[nix/](nix/) 系統套件與排程 |
| Agent 設定 | [AGENTS.md](AGENTS.md) 專案指令、[agent-config/](agent-config/) 共用指令與技能 |
| 工具與整合 | [bin/](bin/) 命令入口、[lib/](lib/) 共用 Python 模組、[integrations/](integrations/) 可獨立部署的整合工具 |
| 規範與範本 | [governance/](governance/) 跨 repo 檢查基準、[.github/](.github/) GitHub Actions 工作流程、[templates/](templates/) 新專案範本 |
| 開發與維護 | [docs/](docs/) 設計文件與操作指南、[tests/](tests/) 測試程式與資料、[experiments/](experiments/) 實驗性程式 |

## 開始工作

1. 用 `git rev-parse --show-toplevel` 確認工作樹根目錄，再用 `git status --short` 檢查並保留既有變更。
2. Codex App 與 Pi 需要確認工作樹或工具入口時，可直接在目前目錄執行下方命令。切換目錄、PATH 或虛擬環境後，以新查詢為準。詳見[環境摘要判讀](docs/agent-bootstrap.md)。

   ```sh
   /opt/homebrew/bin/python3 -IB "$HOME/.dotfiles/bin/dotfiles" context --summary
   ```

3. 只讀取任務所需的來源。不要載入完整私人 `.zshrc`、執行未知 hook，或將憑證、環境傾印、備份與診斷產物放入 Git 或 Nix store。

## 設定來源

| 任務 | 修改入口 | 套用方式或限制 |
| --- | --- | --- |
| Agent 規則與環境查詢 | `AGENTS.md`、`agent-config/AGENTS.md`、[Skills Manager 部署](docs/tools/agent-config.md#檢查套用與回復)、`bin/dotfiles` | [共用設定](docs/tools/agent-config.md)與專案指令分開驗證 |
| Pi GPUI Bridge | [通用程式與部署工具](integrations/pi-gpui-bridge/) | [先預演再套用](docs/tools/pi-gpui-bridge.md)，專案設定與任務留在本機 |
| zsh 啟動、PATH、aliases 與補全 | `shell/` | `~/.zshenv`、`~/.zprofile` 引用來源，下次載入生效。私人設定與 `.zshrc` 留在 repo 外 |
| 開發工具與 Python | `config/mise/config.toml`、[全域工具版本](config/mise/development-tools.toml)、`config/uv/uv.toml` | 保留全域 Node 版本、專案 override 和 uv 的 `only-managed`，不改寫 shell 的 `python3` |
| Homebrew 與系統排程 | `nix/homebrew-manifest.nix`、`nix/modules/darwin/` | 由 nix-darwin 套用。保留 `bin/dotfiles-homebrew` 相容入口，不自行升級、清理或信任 tap |
| 終端外觀與 Git 身分 | `config/starship/starship.toml`、`config/ghostty/config.ghostty`、`config/git/` | 修改來源，保留各 repo 的 Git 身分 |
| 本機工具設定驗證 | [GitNexus](lib/gitnexus/local.py) | `~/.config/dotfiles-local-tools/`（`0700`）與其中的 `gitnexus.json`、[`gitnexus-runtime.json`](docs/setup/macos-migration.md#本機工具設定)（`0600`）須由目前使用者擁有，勿納入 Git |

想知道各目錄的用途或新元件該放在哪裡，請看[架構概覽](ARCHITECTURE.md)。查工具分工請看[管理樹](docs/tool-management-design.md#管理樹)與[納管範圍](docs/environment-coverage.md)。其他指南見[文件索引](docs/README.md)。

## PATH 與工具優先順序

`bin/mise-only/` 排在最前，只提供 `uv` 和 `pnpm`。兩者由 mise 依工作目錄選版，找不到專用安裝時直接失敗。不要改用 Corepack、Codex fallback 或新增 Homebrew／Nix 頂層安裝。

其他命令保留虛擬環境與呼叫端前綴。`node`、`npm`、`npx` 經 [mise 轉接入口](docs/tools/mise-tools.md#指定-cli-的-mise-入口)選版。排查順序時先看 [startup-path.zsh](shell/startup-path.zsh) 和 [refresh-path.zsh](shell/refresh-path.zsh)，再看 [managed-path.zsh](shell/managed-path.zsh) 如何處理固定版本目錄及 oMLX。只有在 `pnpx` 仍由 mise shim 接手時，才略過 pnpm 版本目錄。

Google Cloud SDK 由 Homebrew 提供。`gcloud`、`gsutil` 和 `bq` 直接使用 `/opt/homebrew/bin`。互動式 Zsh 在 `compinit` 後載入 [SDK 補全](shell/completion.zsh)，不另加 SDK 的 `bin` 目錄。

## 日常驗證

遇到入口異常時，執行 `bin/dotfiles doctor` 做[唯讀診斷](docs/tool-management-guide.md#唯讀診斷)。需要確認目前 zsh 的 alias、函式或回呼時，在該 shell 執行 `dotfiles-shell-context`。完整 `bin/dotfiles context` JSON 含路徑，勿直接貼入報告。

修改後從 repo 根目錄選用相關檢查。回報實際結果與未驗證範圍，區分受控測試、正式工作階段、GUI 與 MCP。

| 變更 | 檢查命令 |
| --- | --- |
| 程式與設定 | `bin/lint`，包含架構相依與 EditorConfig 全庫檢查 |
| [模組相依與公開介面](ARCHITECTURE.md#模組相依與公開介面) | `python3 -IB tests/governance/architecture.py`，規則回歸測試用 `.venv/bin/python -IB -m pytest -q tests/governance/test_architecture.py` |
| EditorConfig | `bin/lint --editorconfig`，可在後面指定相對於 repo 根目錄的檔案 |
| [Repo、Agent 指令與 mise 設定](docs/tools/alint.md) | 用 `bin/lint --repo` 檢查工作樹，或用 `bin/lint --repo-changed` 快速檢查變更 |
| [跨 Repo 治理基準](docs/governance.md) | 修改共用規則後用 `zsh -f tests/governance/alint-baseline.zsh` 驗證各種組合 |
| [GitHub Actions](docs/tools/alint.md#github-actions) | `actionlint -shellcheck= .github/workflows/governance.yml`，規則回歸測試用 `zsh -f tests/governance/alint-policy.zsh` |
| Python 嚴格檢查 | `bin/lint --ruff` 檢查 `bin/`、`lib/`、`integrations/`、`tests/`、`experiments/`，也可在指令後指定檔案 |
| 初始化所需檔案、備份範例與 Zsh 語法 | `bin/lint --bootstrap` 檢查工作樹。用 `.venv/bin/python -IB -m pytest tests/governance/test_bootstrap_lint.py tests/governance/test_bootstrap_cli.py tests/governance/test_backup_example.py` 驗證暫存區判定和備份範例標記 |
| 新機初始化與載入器 | `.venv/bin/python -IB -m pytest tests/shell/test_bootstrap.py`、`/bin/zsh -f tests/shell/migration-backup.zsh` |
| Shell 與 PATH | `bin/lint --path-test` 只測試 PATH，不需要 Nix。主機須有 macOS 的 `path_helper`、`/opt/homebrew/bin` 下的工具、mise shims 與 `~/.dotfiles/bin` 下的入口。另用 `python3 -B tests/shell/test_late_shell_path.py` 驗證後續載入行為 |
| mise 宣告 | `python3 -IB tests/mise/mise-tools.py --repo` 檢查目前 checkout，省略 `--repo` 另查本機設定 |
| mise 選版與入口 | `.venv/bin/python -IB -m pytest tests/mise/test_mise_selection.py`、`.venv/bin/python -IB -m pytest tests/mise/test_mise_only.py`、`python3 -B tests/mise/test_mise_cli.py` |
| [Agent 載入範圍與預算](docs/agent-governance.md#context-budget) | `python3 -IB tests/agents/context_budget.py`、`.venv/bin/python -IB -m pytest tests/agents/test_disclosure.py tests/integrations/test_pi_bridge.py` |
| [Pi GPUI 隔離測試](docs/tools/pi-gpui-bridge.md#真實-gui-驗收) | `node --test tests/integrations/pi_gui_*_test.mjs` 跑離線回歸。桌面端另驗證沙箱與兩種 MCP 載入方式 |
| Agent 初始化 | `.venv/bin/python -IB -m pytest tests/agents/test_context.py`、`.venv/bin/python -IB -m pytest tests/agents/test_agent_config.py`、[技能漸進式載入測試](docs/tools/agent-config.md#技能漸進式載入測試) |
| 診斷與磁碟盤點 | `.venv/bin/python -IB -m pytest tests/test_doctor.py`、`.venv/bin/python -IB -m pytest tests/nix/test_disk_watch.py` |
| 文件 | `markdownlint-cli2 README.md`，依實際變更指定檔案 |

### EditorConfig

本機使用 [mise 清單](config/mise/development-tools.toml) 固定的 EditorConfig Checker。首次使用前，確認 mise 已載入清單，取得授權後執行 `mise install github:editorconfig-checker/editorconfig-checker`。用 `editorconfig-checker -version` 確認版本。

prek 檢查暫存的檔案。CI 與 `bin/lint` 預設只檢查 Git 追蹤且仍存在的一般檔案，以及指向一般檔案的符號連結。工作樹中已刪除但尚未暫存的檔案、目錄、指向目錄的連結與失效連結都會略過。

檢查未追蹤的新檔案時，請用 `bin/lint --editorconfig` 指定路徑。明確指定的路徑會直接交給檢查器，即使檔案不存在也不會略過。

三者都保留工具預設排除項目。更新版本時一併核對 mise 和 CI 的發行檔與 SHA-256。

### Python 開發環境

從 repo 根目錄使用 mise 管理的 uv。[.python-version](.python-version) 指定 Python 3.11.18，[pyproject.toml](pyproject.toml) 宣告開發相依套件，[uv.lock](uv.lock) 鎖定版本。首次建立或更新專案的 `.venv` 前，先確認 uv 已安裝指定的 Python，並取得安裝相依套件的授權。

```sh
uv sync --locked --no-python-downloads --no-build
uv lock --check --offline --no-python-downloads
uv pip check --offline --python .venv/bin/python
uv run --no-sync --offline --no-python-downloads python -IB -m pytest -q
```

pytest 只自動收集 `tests/` 下的 `test_*.py`，包含既有的 unittest 案例。新增離線測試請沿用此命名。需讀取主機設定或啟動服務的腳本另取名稱，避免收集時執行。指定單檔可用 `.venv/bin/python -IB -m pytest tests/test_doctor.py`。需要本機服務、Agent 或主機設定的測試請依各工具指南另行執行。測試用 PyHamcrest 比對結果，用 `pytest.raises` 驗證例外，以符合 S101、PT009 與 PT027。日常命令不依賴開發環境，Ruff 仍由 mise 管理。

### 外部命令白名單

Python 程式透過 [checked_process.py](lib/checked_process.py) 依各工具的白名單驗證執行檔與完整參數序列。共用入口先檢查執行檔絕對路徑、參數中的 NUL 與啟動選項。通過白名單驗證後，才依固定格式設定工作目錄或將單一路徑改由標準輸入傳送。所有呼叫都經過同一個 `subprocess.run`，固定使用 `shell=False`，禁止覆寫執行檔。操作人員仍須確認執行檔來源可信，尤其是自行指定的語意掃描用 Python。

- [Git 查詢](lib/git_commands.py) 限定子命令、選項與物件 ID 格式。掃描器透過固定的 `git cat-file --batch` 讀取物件，標準輸入每行只接受一個完整的 SHA-1 或 SHA-256 物件 ID。[推送檢查](lib/pii/push.py) 先用 Python 驗證 ref 名稱，再以 `git rev-list --stdin --` 逐一查詢各 ref 的提交範圍。
- [系統工具](lib/tool_commands.py) 分別限制 Nix、Homebrew、launchctl 與 Skills Manager 的操作和目標。
- GitNexus 的手動更新與排程共用[更新流程](lib/gitnexus/updater.py)，各自套用[命令白名單](lib/gitnexus/commands.py)。只有排程允許強制重建索引與全文搜尋檢查。調整工具版本時也要核對執行檔路徑。
- Gitleaks 僅接受指定的標準輸入掃描模式。語意掃描只允許指定的 Python 以 `-IB` 執行專案的 worker。
- [測試入口](tests/fixture_process.py) 另行允許建立測試用 Git repo 等操作。新增命令時，請在對應的白名單補上允許與拒絕的測試案例。

#### 動態命令的相容性

新增呼叫時，先確認 Python API 能否保留原本的輸出和失敗行為。工具支援標準輸入時，請同時驗證命令與輸入格式。固定 Git 查詢只需在白名單登記一次。[命令比對測試](tests/test_checked_process.py) 會逐一核對執行入口送出的完整參數。

| 呼叫 | 保留動態參數的原因 |
| --- | --- |
| Git `cat-file blob`、`ls-tree`、`diff-tree` | 供應鏈檢查保留 Git 原始錯誤訊息。推送掃描需要明確的父提交與目標提交，`diff-tree --stdin` 在目標不存在時可能仍回傳成功。 |
| GitNexus 更新與索引 | Git 共用停用 hooks 和 LFS 的 `-c` 設定。切換版本須指定已核對的 SHA。索引操作須指定本機工具、別名及隔離目錄。 |
| Nix、Homebrew | 建置來源與 Brewfile 位於各次執行的暫存目錄。啟用命令使用建置結果的 Nix store 路徑。 |
| launchctl、Skills Manager | 查詢目標包含目前使用者的 UID。部署命令使用本機工具路徑與選定的技能清單。 |
| Gitleaks、語意掃描 | 掃描器使用已核對雜湊的安裝路徑。語意掃描須保留操作人員指定的 Python 與模型目錄。 |
| 整合測試 | 測試需啟動實際 CLI、wrapper 和隔離環境中的腳本。Git 單一路徑操作可用 NUL 分隔的標準輸入，`check-ignore` 則保留原本的輸出格式。 |

## 提交規範

每次提交都會執行 `python3 -IB bin/check-bootstrap --staged`，包含只刪除或重新命名檔案的提交。檢查會核對暫存區內的必要檔案、測試相依檔，以及 `bin/dotfiles` 和 `bin/lint` 的執行權限（Git 模式 `100755`）。CI 會在完整 checkout 執行 `bin/lint --bootstrap`，並獨立回報 repo 規則檢查結果。

手動執行 `--staged` 時，Git 查詢以 `bin/check-bootstrap` 所在專案的根目錄為準。從子目錄執行也會檢查完整暫存區。若 `lib/backup_example.py` 的工作樹與暫存版本不同，檢查會在載入解析器前停止。請先核對兩份差異，確認要提交的版本後再重跑。指南本身仍以暫存內容為準。

[移轉指南](docs/setup/macos-migration.md)的備份範例須保留唯一一組 `migration-backup:start` 與 `migration-backup:end` 標記。檢查程式與[隔離測試](tests/shell/migration-backup.zsh)共用[擷取規則](lib/backup_example.py)。若 SHA-256 不符，先審閱標記內的範例，再更新測試中的摘要並重跑。

prek 會依 [Ruff 設定](ruff.toml) 檢查每個暫存的 Python 檔案全文，包含 `bin/` 下未加副檔名的 Python 程式。`ruff check` 和 `ruff format --check` 都通過才能提交。兩項檢查都不會改寫檔案。規則採用 `ALL`，互斥規則保留 D211 和 D212。COM812 仍檢查結尾逗號，新增多行參數時須同時確認格式。

獲授權後逐檔審閱，用 `git add -- <檔案清單>` 明確暫存並檢查 `git diff --cached`。禁止 `git add .`。提交前用 `python3 -IB bin/check-public-commit` 核對公開身分與私人路徑，保留[提交前檢查](docs/supply-chain-security.md#提交前檢查)。

推送須另獲授權。推送前依 [PII 管理指南](docs/pii-management.md#推送前)核對推送範圍並掃描秘密。

新 checkout 先依 [Gitleaks 掃描](docs/supply-chain-security.md#gitleaks-掃描)準備專案專用版本，再檢查既有 hook。獲授權後，依缺少的項目用 `prek install` 安裝 pre-commit、用 `prek install --hook-type commit-msg` 安裝 commit-msg。`bin/pre-push` 需另行連結，勿覆蓋既有 hook。

每筆提交聚焦一個目的，格式為 `<emoji> <英文動詞開頭的簡潔摘要>`，例如 `🐛 Fix npm metadata detection in doctor`。修正用 🐛、功能用 ✨、工具升級用 ⬆️、文件用 📝、重構用 ♻️。不加 scope、`fix:` 或 `feat:` 前綴。正文與摘要空一行。

## 建置與套用

只修改 `shell/` 不需 Nix rebuild。Darwin 來源經審閱、授權提交且工作樹乾淨後，依序執行 `bin/dotfiles preflight`、`bin/dotfiles darwin-preview`，確認建置範圍後執行 `bin/dotfiles darwin-build`。

依[操作指南](docs/tool-management-guide.md)審閱產物與差異，完成備份並取得授權後才啟用。不要手改生成連結或 `/nix/store`。

## 回復

依 [Runbook](docs/tool-management-runbook.md#回復) 判斷影響範圍。Darwin 建置若有異常，停止套用，修正來源後重新建置。

## 授權

本專案的原創程式碼與文件採用 [MIT 授權](LICENSE)。
