# mise 開發工具

`config/mise/development-tools.toml` 是全域工具版本的唯一宣告來源。執行 `bin/dotfiles doctor` 檢查宣告、指定工具的安裝 metadata 與 PATH 入口；範圍及未驗證事項見 [唯讀診斷](../tool-management-guide.md#唯讀診斷)。`config/mise/config.toml` 以 `~/.dotfiles/config/mise/development-tools.toml` 載入宣告並管理 settings，`~/.config/mise/config.toml` 連至此檔；mise 2026.11.4 的 include 不支援 settings，不能把設定全放進被引用的檔案。

全域 Node 固定為 **24.24.0**，見[上游安全公告](https://nodejs.org/en/blog/release/v24.24.0)。先核對舊 `.tool-versions`、全域設定和專案 override 的優先序，再依 [Node 安全更新](../tool-management-runbook.md#node-安全更新與回復)隔離驗證。

新增或更新工具時，沿用全域宣告的鍵與 backend；專案覆寫也使用相同鍵。核對安裝時同時看 mise 的 `short`／`full` metadata 與命令入口，不為了統一名稱另裝同一套件。pnpm 保留 `pnpm` 搭配 `npm:pnpm` alias；Markdown、Pi 與 OSV-Scanner 保留既有完整宣告鍵，避免 registry 短名選到不同 backend。

## 指定 CLI 的 mise 入口

`bin/mise-only/uv` 和 `bin/mise-only/pnpm` 共用 `bin/mise-only-exec`。啟動、後段載入與 mise 回呼都把這個目錄排在呼叫端和虛擬環境之前。入口以離線模式執行 `mise which`，停用這次查詢的自動安裝，並檢查解析連結後的路徑。只有 mise 資料目錄下各自的 `installs/uv/` 或 `installs/pnpm/` 可以通過。選版失敗或來源不符時回傳 127。pnpm 入口另停用依 `package.json` 自動切換版本，專案版本請用 mise override。

開新 zsh 或在現有 zsh 執行 `source ~/.dotfiles/shell/node-path.zsh` 後，以 `whence -p uv pnpm` 確認兩者都指向 `~/.dotfiles/bin/mise-only/`。此設定只管透過該 PATH 查找的命令。直接指定路徑、另行改寫 PATH、同名 alias 或函式，以及未繼承設定的 GUI／MCP 程序仍可使用其他來源。`uvx` 和 `pnpx` 維持原有選版。

`bin/mise-cli/` 提供 `node`、`npm`、`npx`、`markdownlint-cli2`、`redocly`、`openapi`、`openwiki`、`asyncapi`、`pi`、`defuddle`、`mssql`、`adr`、`gitnexus`、`gws`、`yarn` 與 `yarnpkg`，各自轉交既有 mise shim，保留參數、工作目錄、輸入及退出碼。shim 依目前目錄解析全域與專案版本，不在入口寫死版本；缺少 shim 或選版失敗時直接失敗，不退回舊 Node 套件。

`doctor` 對 adr、gitnexus、gws、yarn、yarnpkg 及 pnpm／pnpx 同時支援 `bin/<命令>` 連結與 `node_modules/.bin/<命令>` 入口。一般 wrapper 只檢查可執行權限及套件宣告的目標檔案是否存在，不執行或驗證腳本內容。PATH 選到 repo 入口只表示搜尋順序正確，若缺少對應的 shim，依賴 shim 的命令仍無法執行。

`openapi` 與 `redocly` 由同一套件提供。檢查來源時須同時核對套件與命令入口。

啟動、後段與 mise 回呼均保留呼叫端前綴、已啟用的虛擬環境及 `.local/bin`，再放入此目錄；不前置固定 Node bin，也不把整個 mise shims 提前影響其他工具。入口沿用 `MISE_DATA_DIR`，未指定時使用 `$HOME/.local/share/mise`。這些入口不額外限制正常使用時的 mise 行為；受控驗證才停用 hooks、env 與自動安裝。

`python3 -B tests/mise/test_mise_cli.py` 以替身檢查轉交行為與三階段命令解析，不啟動實際 CLI。實際 mise 選版另以隔離設定與暫存專案驗證，不讀業務專案。回復單一工具時依下方各工具指引處理，不移除整段 `bin/mise-cli` PATH；舊副本已移除且備份已清除者，須另行審閱重新安裝方案。既有 shell 需以乾淨環境重新確認來源。

## OpenWiki 來源與回復

OpenWiki 由 mise 的 npm backend 選版。核對 [上游變更](https://github.com/langchain-ai/openwiki/blob/main/CHANGELOG.md)、指定版本的 [npm metadata](https://registry.npmjs.org/openwiki/0.10.0)、tarball SHA-512 integrity 與發布檔案。

安裝使用隔離 HOME、獨立 npm 設定與暫存 shims，停用 mise hooks、env、npm 安裝腳本與 audit。停用腳本可能缺少 `better-sqlite3` 原生元件。先核對來源、版本、Node ABI 與雜湊，再用記憶體資料庫測試。驗收不啟動 MCP、同步或資料遷移。

來源整併不接管 OpenWiki 的認證、知識庫、技能、排程或各應用程式整合。未來若實際執行新版並產生資料變更，程式降版不會回復資料，須另依當時的資料備份處理。

## AsyncAPI 來源與補全

AsyncAPI CLI 以 `npm:@asyncapi/cli` 固定版本，`bin/mise-cli/asyncapi` 轉交既有 mise shim，保留專案選版。來源為 [asyncapi/cli](https://github.com/asyncapi/cli)，安裝產物依 [npm 版本 metadata](https://registry.npmjs.org/@asyncapi%2fcli/6.3.1) 的 SHA-512 integrity 核對。Node 要求為 `>=24.11.0`，沿用既有 Node，不安裝另一個 runtime。

安裝使用隔離 HOME／npm 設定、暫存 shims，停用 mise hooks、env、npm 安裝腳本與 audit。套件的 `postinstall` 會執行補全產生命令並可能讀寫 shell 設定，因此不執行，也不手動執行其替代流程。同一主套件版本或 integrity 不代表間接依賴已完整鎖定。

`shell/asyncapi-completion.zsh` 保留原本的 cache 路徑與可讀才載入的條件，不重建、清除或搬移 cache。受控測試使用替身驗證存在／缺少時的行為及補全順序，不載入真實補全腳本、不啟動 CLI、更新檢查、模板下載或生成服務；實際互動補全與生成能力未驗證。

## 其餘 CLI 與保留安裝的例外

Pi（`@earendil-works/pi-coding-agent`）、defuddle、sql-cli（命令 `mssql`）由 mise 固定既有版本，透過上述轉接入口保留專案 override。來源分別為 [earendil-works/pi](https://github.com/earendil-works/pi)、[kepano/defuddle](https://github.com/kepano/defuddle)、[hasankhan/sql-cli](https://github.com/hasankhan/sql-cli)。安裝前比對 npm tarball 的 SHA-512 integrity，安裝後核對發布檔案與相依套件。

adr、GitNexus、gws 與 Yarn 由 mise 的 npm backend 管理，版本見 [開發工具清單](../../config/mise/development-tools.toml)。來源分別為 [phodal/adr](https://github.com/phodal/adr)、[GitNexus](https://github.com/abhigyanpatwari/GitNexus)、[googleworkspace/cli](https://github.com/googleworkspace/cli) 與 [nodejs/corepack](https://github.com/nodejs/corepack)。

停用安裝腳本後，分別檢查原生元件與首次啟動行為。

- adr 使用合成圖片測試 sharp，GitNexus 使用合成資料測試解析、資料庫原生元件與 ONNX 載入，避免索引實際專案。
- gws 先確認執行檔來源與雜湊，避免首次啟動補下載。Yarn 只核對選版，不執行 `corepack enable`。
- 比對 package metadata、原生元件來源與雜湊。主套件版本相同仍可能解析出不同間接依賴。

`npm:corepack` 必須列在 `pnpm` 宣告之後，讓全域 `pnpm`／`pnpx` 繼續選用專用 pnpm 安裝。`tests/mise/test_mise_selection.py` 用合成安裝與暫存專案驗證此順序及 CLI override，不執行工具或業務設定。`corepack` 命令仍由 Node 24.24.0 內附的 0.37.0 提供；`config/mise/retained-cli.toml` 僅記錄這項內附版本，供 doctor 檢查，不是另一份安裝宣告。Corepack 版本不是 Yarn 實際版本。

回復方式見 [Runbook](../tool-management-runbook.md#node-回復步驟)。請保留轉接入口與私人設定。

## Pi 與 mssql 離線驗收

使用隔離 HOME、暫存工作目錄及合成資料，限制網路、私人檔案讀取與外部程式執行。比對新舊套件的相對路徑、名稱與版本。

- Pi 停用擴充、MCP、技能、範本、主題與上下文檔案載入，再測版本、說明與參數解析。
- mssql 測試設定優先序、SQL 緩衝、格式拒絕、JSON／table／XML／CSV 輸出及模擬資料庫事件，不連線。

Pi 的一般 `--help` 路徑會先建立 runtime 並取得擴充資訊，不能直接在日常環境重跑來取代隔離驗收。mssql 的測試涵蓋模組與合成事件，不等同完整 CLI 連線流程；輸出格式測試也不是所有資料型別與邊界值的完整驗證。依賴差異不等於已發現故障，但同版本主套件不足以證明行為完全等價。

## 舊 Node 同版本 CLI 副本

變更前先備份套件、內含依賴、命令連結與 npm metadata。禁止網路後測試 Markdown 正反案例、Redocly lint 與合成文件處理。另查固定路徑引用，避免直接移除仍被使用的副本。

文件檢查使用 repo 轉接入口或 mise 安裝的 markdownlint-cli2。缺少舊副本時，請參閱[清理後的回復限制](../tool-management-runbook.md#去重副本清理後的回復限制)。

## yamllint 單一來源

`yamllint` 由 mise 的 `pypi:yamllint` backend 提供，版本以全域宣告為準；命令經既有 shim 選版，保留專案 override。變更前核對相依套件與固定路徑，停用 Homebrew 自動更新、autoremove 與 cleanup。

## 建立與驗證

新機先安裝 mise，核對 `config/mise/config.toml` 展開的 HOME 路徑，再備份原全域設定、建立上述連結。執行 `mise install` 會安裝宣告版本；尚未鎖定的下載來源與間接依賴仍須依[供應鏈指南](../supply-chain-security.md)審閱，不代表完整還原本機安裝內容。已有工具的本機不用重裝。 先審閱啟動檔再選用下列測試。禁止外部 hooks 時跳過 `tests/mise/mise-shells.py`。

```sh
~/.dotfiles/bin/lint --repo
python3 ~/.dotfiles/tests/mise/mise-tools.py
~/.dotfiles/.venv/bin/python -IB -m pytest ~/.dotfiles/tests/governance/test_tool_versions.py
~/.dotfiles/.venv/bin/python -IB -m pytest ~/.dotfiles/tests/governance/test_commit_policy.py
python3 ~/.dotfiles/tests/mise/mise-shells.py
~/.dotfiles/bin/lint --path-test
```

doctor 與 `bin/lint` 共用 `bin/check-tool-versions` 的固定版本規則，不另維護人工版本檢查清單；完整數字版本或完整 commit 才能通過。特殊版本格式須先調整規則與測試，不新增跳過檢查的開關，亦不改專案 override。

[pre-commit 配置](../../.pre-commit-config.yaml)重用版本規則，並比較 HEAD 與暫存內容，防止仍保留的工具刪除或清空既有 `checksum`。其中的供應鏈規則在 `prek run` 與 `prek run --all-files` 都讀取暫存內容；正常改版並更新 checksum、或完整移除工具可通過。這不驗證雜湊是否符合上游產物；Nix 語法 hook 的檔案範圍另見[提交前檢查](../supply-chain-security.md#提交前檢查)。

pnpm 使用 npm backend。12.30.1 的 pnpm 與 pnpx 使用原生執行檔。停用 npm 安裝腳本時，套件會保留沒有 shebang 的入口，zsh 可能無法直接執行。先核對平台套件與安裝腳本，再用該版 Node 在隔離環境執行 pnpm 套件的 `install.js`，確認兩個入口與平台套件的執行檔相同。不應執行 `corepack enable pnpm`，以免新增的連結遮蔽 mise。Node 另由 `tests/mise/test_mise_selection.py` 驗證全域與專案選版；轉接入口與 PATH 使用替身測試。測試不載入私人 `.zshrc`；pnpx 以假的 Node 離線測試啟動，不下載套件。

## pnpm、Markdown 與 npm 的來源去重

比對 `mise which`、安裝 metadata 與解析連結後的實際路徑。區分 pnpm 的短名與完整 backend 名稱、Markdown 的不同來源，以及 Node 內附與獨立安裝的 npm。

變更前先備份並預覽精確路徑。之後核對 Node、Corepack、npm 與 shims，使用暫存專案驗證 pnpm override、Markdown 正反案例及退出碼。

## yq 的全域來源

日常使用的 yq 由 Homebrew 提供。prek 產生 GitHub workflow 時使用 yq 4.55.1，版本固定在 [prek 專用 mise 設定](../../config/mise/prek/mise.toml)。

在新機上先檢視該設定，再執行以下指令。安裝完成後，`mise where yq@4.55.1` 會列出 prek 使用的版本目錄。

```sh
mise trust ~/.dotfiles/config/mise/prek/mise.toml
mise -C ~/.dotfiles/config/mise/prek install yq
mise where yq@4.55.1
```

## 舊工具安裝去重

先查版本別名、專案 pin、共享命令與固定路徑。檔案雜湊相同仍可能有不同使用者。清理須另獲授權，逐項核對備份 manifest、目標版本與保留入口。

驗收時用合成專案確認 Node／uv 選版及各 CLI 的離線功能。若命令遺失，依[完整去重回復](../tool-management-runbook.md#舊工具版本與-node-內-cli-回復)處理。

## 啟動與二次下載邊界

互動式模組只接受 `/opt/homebrew/bin/mise`；PATH 若先找到其他同名程式，停止 activation 並提示檢查 PATH。這是提供者路徑檢查，不是對 Homebrew 執行檔的簽章驗證。此檢查不限制日常轉接入口與專案 override。

HM 的 `bazel` alias 仍使用 Bazelisk，但傳入 `USE_BAZEL_FALLBACK_VERSION=error:`。專案 `.bazelversion`、`.bazeliskrc` 或明確的 `USE_BAZEL_VERSION` 繼續選版；沒有指定版本時停止，避免退回最新版。這項 alias 變更要經 HM 建置、比較及 activation 才會套用；直接執行 `bazelisk` 不受此 alias 限制。專案若明確指定浮動版本或其他下載來源，仍需在該專案審閱，不由 dotfiles 覆寫。詳見 [Bazelisk 1.30.0 選版規則](https://github.com/bazelbuild/bazelisk/blob/v1.30.0/README.md#how-does-bazelisk-know-which-bazel-version-to-run)。

`mise lock --global` 即使加 `--dry-run` 仍可能下載產物計算雜湊。使用前確認版本支援，審閱下載來源、npm 依賴圖及鎖檔連結。不要手寫未知 checksum 或直接啟用 `locked` 影響專案 override。

## 備份與回復

在 repo 外保存原設定、連結及目標、版本與安裝 metadata。回復前核對後續修改，僅還原對應項目。若涉及 Home Manager，另記錄前後 generation、建置來源與 lock，確認前代仍可用。

舊 Corepack 連結依賴特定 Node 安裝，還原前須確認目標存在且不會遮蔽 mise。依 [Runbook](../tool-management-runbook.md#mise-指定副本回復)重建入口，再以乾淨環境重新驗證。
