# 供應鏈來源與更新規則

沿用 Nix／Homebrew／mise 的分工，讓引入來源、更新差異及回復範圍可審閱。本文件記錄原始碼可證明的防線與待補證據；不代表已驗證整台 Mac、已安裝執行檔或私人 agent 設定。

## 管理責任與證據

| 管理範圍 | 已知來源與鎖定 | 邊界與待補證據 |
| --- | --- | --- |
| Nix inputs | [flake.lock](../nix/flake.lock)記錄 nixpkgs、nix-darwin 的 revision 與內容雜湊 | 鎖定來源不能證明上游無惡意程式；Determinate daemon 的 cache、簽章及 trusted users 設定不由本 repo 管理 |
| Zsh | [shell 模組](../shell/) | 直接載入工作樹內容。外部 SDK 補全、私人 hooks 與可寫 PATH 目錄須分開審閱 |
| Homebrew | [單一清單](../nix/homebrew-manifest.nix)與 [Darwin 模組](../nix/modules/darwin/homebrew.nix) | 清單是安裝責任範圍，不是版本鎖；實際版本、來源 tap、未列項目與相依套件另行盤點 |
| mise | [工具宣告](../config/mise/development-tools.toml)及 [設定](../config/mise/config.toml) | 版本 pin、下載驗證、間接依賴鎖定是不同證據；本 repo 未提供完整安裝內容與 npm 依賴圖的驗證資料 |
| Skills Manager CLI | [獨立 Nix 封裝](../nix/skills-manager-cli.nix)固定版本、網址及 SHA-256 | 技能內容不包含在 CLI 雜湊中；技能來源 revision 缺漏見[維護指南](tools/skills-manager-cli.md) |
| Pi 與擴充 | [Pi 指南](tools/pi.md)說明選版與安裝 | 逐項核對外部擴充來源、版本與間接相依套件 |
| Cortex MCP | [啟動器](../bin/cortex-mcp)指定 server 與 Python 入口 | server 上游 revision、依賴鎖定檔及產物對應尚未記錄；不讀認證或啟動服務來補盤點 |
| Yaak | [建置文件](tools/yaak.md)記錄來源 commit、建置步驟與驗證方式 | bootstrap 子程序需隨版本審閱；本機 ad-hoc 簽章不是上游發布者證明 |

uv／pnpm 繼續由 mise 提供；Python 與專案套件依[現行指南](tools/python-management.md)管理，不新增 Nix 或 Homebrew 的重複頂層安裝。Bazelisk 等會再下載工具的啟動器，以及專案 override，須分別確認實際選版來源，不能只看全域工具 pin。

## 唯讀盤點

- mise 依[工具指南](tools/mise-tools.md)交叉核對宣告、安裝 metadata 與連結。固定版本仍需另驗下載來源和間接依賴。
- 停用 Homebrew 自動更新後，比對宣告與安裝來源。清單外項目先查直接需求及反向依賴，不自動移除或信任 tap。
- Nix 用戶端的 `require-sigs`、`trusted-users`、`sandbox` 與 cache 信任需和 daemon 狀態分開審閱。不要輸出完整設定或連線資訊。
- `bin/dotfiles preflight` 只檢查乾淨工作樹、來源白名單及 symlink，不呼叫 Nix。直接執行 Nix 時須另行確認來源與鎖檔保護。

## 提交前檢查

此 repo 的 pre-commit 先執行 [`bin/check-public-commit`](../bin/check-public-commit)。可在根目錄用 `python3 -IB bin/check-public-commit` 唯讀檢查，或用 `.venv/bin/python -IB -m pytest tests/governance/test_public_commit.py` 在暫存 repo 離線測試。

- **身分** 檢查從本 repo 的 Git 設定確認姓名與信箱來自[公開身分檔](setup/git-identities.md#dotfiles-公開提交)。作者與提交者都必須符合該檔，信箱限 GitHub noreply 格式。缺檔、權限錯誤或身分不符時停止。離線檢查無法驗證帳號所有權。
- **私人路徑** 檢查當次 Git 索引的全部路徑，包含強制加入的私人 Git、SSH、工具設定、環境檔、金鑰及私人備份。保留 `.env.example` 與 `config/git/` 下四個共用設定入口。若被擋下，在本機用 `git diff --cached --name-only` 及 `git ls-files` 核對，僅取消誤加項目的暫存，保留原檔。

`bin/check-public-commit` 不輸出身分值或命中路徑。接著依序執行 `pii-staged` 與 `gitleaks-staged`。提交訊息與推送另有檢查，涵蓋範圍與離線驗證見 [PII 防護](privacy-design.md#git-hooks-與-doctor)。

`bin/check-supply-chain` 只檢查 Git 暫存內容，並以 HEAD 為 checksum 比較基準；不要求工作樹乾淨、不讀取未追蹤檔案，也不建置或啟用 Nix。

| 規則 | 阻擋 | 正常提交 |
| --- | --- | --- |
| mise 版本 | 浮動名稱、範圍、萬用字元、只有主／次版本及空白版本 | 完整數字版本（至少三段，可含預發行後綴）或 `ref:<40／64 位十六進位 commit>` |
| mise checksum | HEAD 中帶有 `checksum` 的工具仍保留，卻刪除或清空該欄位；移動設定檔也會比較 | 同時更新版本與 checksum，或完整移除工具 |
| 公開技能 | 未列入清單的技能、缺少 `SKILL.md`、符號連結、資料庫檔名或不符規格的註冊資料 | 在同一筆提交更新清單、技能來源和對應的本機來源註冊資料 |
| Nix 白名單 | 暫存的 `nix/` 檔案與暫存 [lib/darwin.py](../lib/darwin.py) 的 `FILES` 不符，或包含 symlink／submodule | 修改既有模組；新增或移除模組時一併審閱並暫存白名單變更 |

[公開技能檢查](../lib/public_skills.py)將 [部署清單](../agent-config/local-skills.txt) 與 `agent-config/skills/` 的目錄及 UUID 註冊檔逐一比對。每份技能只能有一筆本機來源紀錄，來源路徑與分支欄位必須為空。清單和註冊資料一起變更時，仍須人工確認技能可以公開。測試使用合成技能與暫存 Git repo，見 [tests/governance/test_commit_policy.py](../tests/governance/test_commit_policy.py) 與 [tests/pii/test_pii_hooks.py](../tests/pii/test_pii_hooks.py)。

checksum 規則只保護 mise 現有欄位，不驗證下載產物，也不解析 Nix 雜湊。沒有 checksum 的既有工具不會因此被擋。版本與 checksum 檢查涵蓋 repo 的 `config/mise/`，提交時也比對舊版 `mise/` 的宣告，不改業務專案 override。未暫存的草稿不影響提交檢查；建置前的 `preflight` 仍會檢查工作樹中的額外 Nix 檔案。

供應鏈規則通過後，標準 local/system hook 以既有 `nix-instantiate --parse` 檢查 `nix/` 及其子目錄下的所有 `.nix` 檔案。只解析語法，不求值、建置或啟用設定；前一項規則失敗即停止，不繼續解析未通過白名單的來源。

從 repo 根目錄執行 `prek run` 檢查提交內容。`prek run --all-files` 的語法檢查會涵蓋所有已追蹤的匹配檔案；供應鏈規則、PII 與 Gitleaks 仍讀取暫存內容。回歸測試為 `.venv/bin/python -IB -m pytest tests/governance/test_tool_versions.py` 與 `.venv/bin/python -IB -m pytest tests/governance/test_commit_policy.py`。

## Gitleaks 掃描

首次使用時，獲授權後在 macOS arm64 執行 `config/mise/gitleaks/install.zsh`。專用 [mise 設定](../config/mise/gitleaks/mise.toml) 固定版本與壓縮檔 SHA-256，安裝到 `~/.local/share/dotfiles/mise-gitleaks`，不修改共用 PATH 或其他 repo 的 hook。更新時一併核對[執行入口](../lib/checked_process.py)的 `BINARY_SHA256`。

在根目錄執行 `python3 -IB bin/dotfiles secrets <模式>`。掃描離線執行，不自動安裝或改用 PATH 上的 Gitleaks。

| 模式 | 範圍 |
| --- | --- |
| `staged` | prek 使用此模式。掃描索引中新增或變更檔案的完整內容，含改名，不讀未暫存的修改 |
| `current` | 工作樹的已追蹤檔案與未忽略的新檔案。符號連結只掃描連結文字 |
| `history` | 本機 `git rev-list --all` 可達的提交、訊息與各版檔案，另含直接指向 tree 的 refs。排除未抓取的遠端歷史與不可達物件 |
| `all` | 依序執行以上三項，用於[推送前檢查](pii-management.md#推送前)與[完整稽核](pii-management.md#完整稽核) |

結束碼 `0` 表示通過，`1` 表示有待審查的命中，`2` 表示工具或掃描異常。命中只顯示模式、路徑雜湊前 12 碼、行號與規則。用 `printf '%s' '相對路徑' | shasum -a 256` 比對 `path-id`，提交本身則以 `commit:` 加上物件 ID 前 12 碼計算。掃描不驗證憑證有效性，也無法保證找出所有秘密。

`history` 會另行驗證 Python 頂層字串字典（`EXPECTED`、`CHECKSUMS`、`SHA256`）中單行的檔名與 SHA-256。只有直接命中的 `generic-api-key` 才適用。每個收錄該版清單的 Git 快照都必須有唯一同名的一般檔案，且內容雜湊一致，才計入 `verified`。檔案缺失、同名、符號連結或校驗碼不符時，仍須審閱。此驗證不適用於 `staged` 和 `current`，也不會略過同檔的其他命中。

只有 `history` 接受已刪除的 `experiments/agent-queue/go.sum` 中的 `go.temporal.io/api v1.63.5` 校驗碼誤報。每筆例外都須同時符合路徑、規則與完整單行 SHA-256。改版後先審閱命中，再更新例外並執行 `.venv/bin/python -IB -m pytest tests/pii/test_secrets.py` 離線驗證。

## 後續唯讀盤點

先確認非互動 shell 的工具路徑，不載入完整私人 `.zshrc`。盤點只取得指定範圍的非機密 metadata，不執行未知工具、hooks、安裝器、同步或 agent 工作。

1. **mise：** 對照宣告與既有安裝 metadata，記錄確切版本、backend、來源網址及已有的驗證資料。無法確認時標示未知，不以重新安裝取得答案。確認現有 mise 版本與 backend 支援後，再規劃 lockfile 或 checksum；不為採用新功能順便升級管理程式。
2. **Homebrew：** 以已確認路徑的 Homebrew 取得本機 formula／cask 清單、版本、來源 tap 與相依關係，停用自動更新，與宣告清單比較。未列項目先辨識用途，不自動移除、信任 tap 或變更系統權限。原始盤點留在 repo 外，只保留必要的非機密摘要。
3. **Nix：** 分別核對已啟用 generation、審閱過的來源與鎖檔。另行限縮查核 daemon 的 substituters、trusted public keys、簽章要求及 trusted users；只取需要的設定項目，不傾印整份環境或可能含認證的連線設定。
4. **技能與 MCP：** 在另行確認的範圍內讀取來源及安裝 metadata，記錄上游、revision／版本、鎖定檔雜湊、本機修改及入口。不要因名稱相同就認定上游；不要以執行 `list` 類命令代替閱讀 metadata，工具初始化仍可能寫資料。私人技能、server、資料庫、對話與機密不在本文件的自動盤點範圍。

每個來源至少記錄「名稱、管理者、可信上游、確切版本／revision、驗證方式、證據日期、未知事項」。現有檔案雜湊只提供未來比對基準；尚未確認來源時，不能把首次雜湊當成可信認證。詳細證據與備份留在 repo 外，不將私人路徑清單、診斷 log 或環境傾印提交 Git。

## 更新與回復

1. 一次提出明確的工具或擴充更新清單，保留[全域 Node 版本](../config/mise/development-tools.toml) 與專案 override，審閱來源變更、發布說明、依賴與安裝腳本。Nix inputs、Homebrew、mise 及 agent 內容分別審閱，不用整批升級消除版本差異。
2. 有上游 checksum、簽章或來源證明時核對預期發布者與產物；來源和驗證資料一起被替換的風險仍需靠審閱與權限限制處理。雜湊不符即停止，不改預期值放行。
3. 先建置、比較及準備回復，再啟用。Homebrew 的停用自動升級設定不等於永久不修補：定期審閱安全公告，緊急漏洞另列明確修補範圍，不自動 cleanup。
4. 更新後確認命令實際來源、版本與必要功能，再更新來源紀錄。Nix generation 回復不會降版 Homebrew、mise、Pi、技能或 Yaak；會遷移資料庫的工具須依各自文件配對回復程式與資料。

這些規則控制引入與更新流程，不能判定目前是否受駭。若已執行疑似惡意程式，需另行處理隔離、證據保存與可能暴露的憑證，單純降版不足以復原。
