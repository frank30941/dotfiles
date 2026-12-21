# 用 alint 檢查工作樹

搬動文件、修改 Agent 指令或調整 CLI 入口時，可從 repo 根目錄手動執行下列檢查。預設的 `bin/lint` 和 prek 不依賴 alint。

[全域 mise 清單](../../config/mise/development-tools.toml)固定 [asamarts/alint 0.24.0](https://github.com/asamarts/alint/releases/tag/v0.24.0) 的 macOS ARM64 發行檔與 SHA-256。新機依 [mise 指南](mise-tools.md)設定後，獲授權時可用 `mise install github:asamarts/alint` 單獨安裝。用 `mise which alint` 和 `alint --version` 核對來源與版本。

| 命令 | 用途 |
| --- | --- |
| `bin/lint --repo` | 執行 `alint check --untrusted --config .alint.yml`，套用 [完整規則](../../.alint.yml)。移動文件或修改規則後用這項檢查。 |
| `bin/lint --repo-changed` | 先用 `--untrusted` 驗證設定，再執行 `alint check --changed --config .alint.yml`。後者需要 Git，僅在已審閱的 repo 使用。變更規則時須另跑完整檢查。 |

[根設定](../../.alint.yml)組合四個範圍。其他 repo 可依[跨 Repo 治理基準](../governance.md)選用。規則檢查必要文件、Markdown 相對連結與標題錨點，以及固定 CLI 是否存在、執行權限和 shebang。`bin/mise-only/` 下的符號連結不套用 CLI 腳本規則。

## 目錄與檔案命名

[專案規則](../../governance/alint/project.yml)檢查 alint 掃描到的根目錄項目與各層子目錄，包含隱藏項目與符號連結名稱。新增或搬移檔案後執行 `bin/lint --repo`，CI 也會執行完整檢查。Git 不會保存空目錄。

| 規則 | 命名方式 | 合法範例 |
| --- | --- | --- |
| `repo-directory-kebab` | 用小寫英文字母與數字組成各段，以單一連字號分隔。隱藏目錄可加一個前導句點 | `pi-gpui-bridge/`、`.github/`、`v2/` |
| `repo-filename` | 一般檔名沿用目錄規則。可省略副檔名，也可用句點連接多段，每段都要符合相同格式 | `pre-push`、`.pre-commit-config.yaml`、`tool-v2.example.json` |
| `repo-source-snake` | `lib/` 下的 Python 模組與全 repo 的 Go 檔案另須符合 snake_case | `tool_commands.py`、`queue_test.go` |
| `repo-case-conflicts` | 同一路徑不能只靠大小寫區分 | 同一目錄只能保留 `README.md` 或 `readme.md` 其中之一 |
| `repo-portable-names` | 檔案路徑的每一段都要避開 Windows 保留名稱 | 用 `output.txt` 取代 `nul.txt` |

`repo-filename` 另允許下列格式。符合多條規則時，每條都必須通過。

- Python 與 Go 可用小寫英文字母開頭的 snake_case，例如 `test_bridge.py` 與 `queue_test.go`。Python 另允許 `__init__.py`。
- Pi GUI 的 `.mjs` 與 `.sb` 檔可用 `pi_gui` 或在其後加底線分隔的小寫英數段。
- 固定名稱保留 `README.md`、`ARCHITECTURE.md`、`AGENTS.md`、`SKILL.md`、`THIRD_PARTY_NOTICES.md`、`LICENSE` 與 `UPSTREAM.txt`。

例如 `bad_name/`、`BadName.md`、`bad--name`、`bad..json` 與 `mixed-name_test.py` 都會被攔下。修改規則時，請同步更新[合成案例](../../tests/governance/alint-policy.zsh)，執行 `zsh -f tests/governance/alint-policy.zsh` 驗證。大小寫衝突案例需要區分大小寫的檔案系統，其他環境會略過此案例，可在 Linux CI 核對結果。

## Agent 指令

- 專案與共用 `AGENTS.md` 各自保留主標題和必要章節順序，可插入其他章節。少於 10 行會警告，超過 300 行會提示。篇幅提示不阻擋檢查。

## 第三方授權與 vendor

1. 執行 `bin/lint --repo`。alint 檢查 [OpenViking 來源紀錄](../../integrations/openviking-mcp-readonly/UPSTREAM.txt)的上游網址、40 位 commit 格式和 Apache-2.0 標示。[第三方聲明](../../THIRD_PARTY_NOTICES.md)須以行內連結列出來源紀錄、授權檔與每個 `vendor/*.mjs`。每個模組須獨立一行，以連字號和空格開頭。此聲明不使用 HTML 註解或程式碼圍欄，以免把隱藏文字當成登記。新增模組卻漏列連結時，會觸發 `notice-vendor-files`。
2. 執行 `python3 -IB tests/integrations/openviking-vendor.py`。[離線驗證程式](../../tests/integrations/openviking-vendor.py)核對確切版本、commit、著作權、完整檔案清單、符號連結與各檔 SHA-256。更新時先從上游獨立核對原始檔案，再調整預期值。勿直接從待驗證目錄產生新的基準。

公開寫作技能保留時，須一併保留[來源清單](../../agent-config/skills/zh-tw-technical-writing/references/sources.md)與[授權聲明](../../agent-config/skills/zh-tw-technical-writing/references/third-party-notices.md)。規則檢查清單是否連到聲明，以及四份 MIT 聲明的標題、署名和授權文字起訖。變更引用範圍時仍須逐份審閱原文，這些格式檢查無法判定授權是否完整。

## 判讀結果

[變更模式](https://alint.org/docs/concepts/targeting/changed-mode/)和完整檢查都讀取工作樹。即使檔案只暫存了一部分，alint 仍會看到尚未暫存的修改。例如 README 連到新文件，只要該文件在工作樹中可見，連結就可能通過檢查。提交前仍須核對暫存差異，確認新文件也包含在內。

保留 [Markdownlint、語法檢查與 Agent 行為測試](../../README.md#日常驗證)。提交時依[提交規範](../../README.md#提交規範)核對身分，執行 PII、Gitleaks 與[供應鏈檢查](../supply-chain-security.md#提交前檢查)。alint 通過無法證明 Git 暫存區符合這些要求。

## 驗收與遷移

修改規則後執行 `zsh -f tests/governance/alint-baseline.zsh` 和 `zsh -f tests/governance/alint-policy.zsh`。在[合成案例](../../tests/governance/alint-policy.zsh)中，合法的符號連結應通過。移除必要文件、破壞相對連結或中文錨點、移除 CLI 執行權限或 shebang 時，應各自觸發對應規則。

驗證 mise 時依序執行 `bin/lint --repo` 和 `python3 -IB tests/mise/mise-tools.py --repo`。前者檢查 Skaffold、uv、pnpm 的指定版本、pnpm backend，以及必要的 shim 是否遭排除。調整這些指定值時，請一併審閱工具清單、規則和合成案例。

[Python 測試](../../tests/mise/mise-tools.py)加上 `--repo` 時，只檢查腳本所在的 checkout。它會檢查 shim 排除清單的型別，並比對全域 Node、GitNexus 宣告、Corepack 清單的 `current_corepack.node_version` 與 [GitNexus 執行環境](../../lib/gitnexus/runtime.py)的固定版本。`check_repo(root)` 從指定工作樹讀取所有宣告，拒絕指向工作樹外的檔案。它只解析 `runtime.py` 頂層的 `NODE_VERSION` 與 `GITNEXUS_VERSION` 字串常數，不執行該檔案，也不載入更新程式或本機設定。省略 `--repo` 會另查本機全域設定連結、include、shim 與命令遮蔽。

要確認 GitNexus 更新入口實際組出的 `PATH`，請另跑 [Node 受控驗證](../tool-management-runbook.md#受控驗證)中的隔離測試。

## GitHub Actions

[Repository governance](../../.github/workflows/governance.yml) 在 PR 和推送至 `main` 時使用 Ubuntu 24.04 x86_64。工作名稱為 `governance`，逾時 10 分鐘。checkout 完成後，即使前一項檢查失敗，後續檢查仍會執行，方便一次查看各項結果。

| 步驟 | 本機重現方式 | 失敗時先確認 |
| --- | --- | --- |
| Check repository policy | `bin/lint --repo` | 完整規則與引用檔案是否都已納入 Git |
| Verify mise declarations | `python3 -IB bin/check-tool-versions` 和 `python3 -IB tests/mise/mise-tools.py --repo` | 工具版本、排除清單與 Node 宣告。CI 另以 `--alint-version` 比對 Linux 與 macOS 宣告 |
| Verify vendored sources and licenses | `python3 -IB tests/integrations/openviking-vendor.py` | 來源、檔案清單、授權聲明與雜湊 |
| Run policy regression tests | `zsh -f tests/governance/alint-policy.zsh` | 規則 ID、合成資料與預期是否一致 |
| Test reusable governance profiles | `zsh -f tests/governance/alint-baseline.zsh` | 共用規則能否單獨使用，以及各組合是否誤依賴 dotfiles |
| Check agent context and read-only MCP | `python3 -IB tests/agents/context_budget.py`、`node integrations/openviking-mcp-readonly/synthetic-test.mjs` 和 `node --test tests/integrations/pi_gui_*_test.mjs` | [啟動來源](../agent-governance.md#context-budget)與合成查詢範圍。超出預算只提醒審閱 |

CI 只要求 `contents: read`，使用 `pull_request`，checkout 後不保留憑證。runner 缺少 zsh 時才透過 apt 安裝。CI 從 [alint 官方發行頁](https://github.com/zeropier/alint/releases/tag/v0.24.0)下載 Linux 版本，先核對 SHA-256，才解壓執行。更新時分別核對 Linux 與 macOS 產物的雜湊，並同步檢查 workflow 和 mise 版本。更新 checkout 時核對完整 commit SHA。

修改 workflow 後執行 `actionlint -shellcheck= .github/workflows/governance.yml`。此命令不呼叫 ShellCheck。已設定 ShellCheck 時可移除 `-shellcheck=` 一併檢查 Bash。PR 若同時修改驗證程式、預期雜湊或規則，仍須逐項審閱。首次推送後先在 Actions 確認各檢查步驟的結果，再評估是否設為合併必要檢查。

## prek 與工作樹

保留既有暫存區檢查。隔離測試顯示，執行 `--all-files` 時，未追蹤的 README 也能讓必要檔案檢查通過。若需要集中入口，可用 [local hook](https://prek.j178.dev/0.5.11/local-hooks/) 執行 `bin/lint --repo`，設定 `stages: [manual]`、`pass_filenames: false` 和 `always_run: true`。
