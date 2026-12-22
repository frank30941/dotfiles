# PII 管理指南

寫入檔案、撰寫提交訊息或回報結果前，先判斷單一欄位或多項線索能否識別個人。無法確認時，省略原值，只保留操作方式。

## 哪些資料可以入庫

| 資料 | Agent 的處理方式 |
| --- | --- |
| 可公開的設定 | 保留工具版本、設定結構、驗證步驟與已核准的公開署名。範例和測試用合成資料，例如 `user@example.invalid`。 |
| 個人識別資訊 | 私人姓名、信箱、帳號與含使用者名稱的路徑留在 repo 外。程式從執行環境取得 HOME，文件用 `~` 表示家目錄。 |
| 公司與本機資訊 | 即使無法辨識個人，也不要收錄內部主機、客戶名稱、私人 repo 路徑或實際操作紀錄。用角色描述用途，保留可重現的查驗步驟。 |
| 憑證與連線秘密 | 不讀取、不複製、不輸出。只記錄取得設定的入口，實際值交由 Keychain 或工具既有的認證機制管理。 |

例如，記錄 MCP 工具時，保留公開套件名稱、設定欄位與權限需求。若把主機別名、專案名稱和排程時間放在一起就能推知使用者或團隊，改寫成「如何在目標機器查驗」，不要貼上原機輸出。

設定歸屬見[新項目放哪裡](tool-management-design.md#新項目放哪裡)。私人值的檔案格式與權限見[本機值與未納管內容](setup/macos-migration.md#本機值與未納管內容)，Git 與 SSH 依[身分管理指南](setup/git-identities.md)處理。

## 本機私人規則

以下命令從 repo 根目錄執行。先取得對應的讀寫授權。清單只存要比對的識別字，勿放入密碼、Token 或金鑰。已有清單時直接執行 `check`，不必重新初始化。

### 選擇 Git hook 模式

`bin/dotfiles pii rules status` 只檢查本機開關，不讀清單，也不驗證 hook 是否已安裝。先依[提交規範](maintenance.md#提交規範)核對三個 hook，再依需要選擇模式。

| 命令 | 清單不存在 | 清單有效 | 清單無效 |
| --- | --- | --- | --- |
| `bin/dotfiles pii rules optional`（預設） | 只檢查公開規則 | 同時檢查私人規則 | 停止 |
| `bin/dotfiles pii rules require` | 停止 | 同時檢查私人規則 | 停止 |

`require` 可在清單建立前執行。它會在 HOME 建立權限為 `0700` 的空目錄 `~/.dotfiles-pii-required`。即使整個設定目錄遺失，開關仍生效。切回 `optional` 只移除這個空目錄，保留清單和備份。開關適用於同一 HOME 下使用這套 hook 的 checkout。換機或更換 HOME 後須重新設定。

### 初始化與驗證

1. 參考[合成範例](../config/privacy/pii-rules.example.json)，在 repo 外的私人目錄準備 UTF-8 JSON，檔案權限設為 `0600`。將範例值換成自己的識別字，刪除不用的分類。至少保留一類非空字串陣列。格式檢查無法判斷內容是否齊全。
2. 將下方的 `/path/to/private-input.json` 換成已審閱的來源路徑。用標準輸入傳入資料，勿將識別字直接打在命令列。若有既存目的檔，初始化會停止。

   ```sh
   bin/dotfiles pii rules init < /path/to/private-input.json
   bin/dotfiles pii rules check
   ```

3. 確認輸出為 `OK hooks=required` 或 `OK hooks=optional`。`check` 驗證清單的格式、擁有者、權限與大小。它不掃描 Git。要同時驗證暫存內容，另獲授權後執行 `bin/dotfiles pii staged --private`，確認摘要有 `private=on`。

清單位於 `~/.config/dotfiles/pii-rules.json`。目錄與檔案須由本人持有，權限分別為 `0700` 與 `0600`，檔案上限 64 KiB。禁止符號連結及多重硬連結。工具不會修改既有目錄權限。若回報 `ERROR`（結束碼 2），先核對開關、來源格式、權限與目的檔，勿將私人原文貼入報告。

### 備份與回復

1. 修改前執行 `bin/dotfiles pii rules backup`。每次成功會輸出新的 `backup=ID`。備份只含清單，存放於 `~/.dotfiles-pii-backups/ID/pii-rules.json`。這是同機明文副本，勿放入 Git 或 Nix store。若需防範磁碟遺失，另以核准的加密方式保存異機副本。
2. 將 `ID` 換成輸出的 32 位十六進位字串，執行 `bin/dotfiles pii rules check ID`，確認收到 `OK backup`。這會檢查權限和格式，仍須自行確認備份來源與版本。
3. 回復前建議先啟用 `require`。若目的檔存在，先保存目前版本，確認備份有效並取得授權後，才把原檔移到 repo 外另一個受保護的位置。保留原檔直到回復驗證完成。
4. 執行 `bin/dotfiles pii rules restore ID`，再用 `bin/dotfiles pii rules check` 核對結果。回復只建立缺少的清單，不覆寫檔案、不變更開關。換機時也可從可信的異機副本依上方 `init` 流程匯入。

## 提交前

依[提交規範](maintenance.md#提交規範)逐檔審閱。檢查檔名、符號連結目標、暫存差異、測試資料與提交訊息，並核對[公開身分與私人路徑](supply-chain-security.md#提交前檢查)。新增忽略規則後，仍須確認私人檔案未被追蹤。

[Git hooks](privacy-design.md#git-hooks-與-doctor) 會套用已設定的本機識別規則。新增公開技能時，一併檢查部署清單、註冊資料、參考文件及測試。技能名稱、內部代號或工作流程若僅供特定團隊使用，應留在 repo 外的[預設本機技能庫](tools/skills-manager-cli.md#預設本機技能庫)。

## 推送前

核對目標 repo、分支、標籤與所有待推送的提交，包括中途加入又刪除的內容。依 [Gitleaks 掃描指南](supply-chain-security.md#gitleaks-掃描)執行 `python3 -IB bin/dotfiles secrets all`，保留 [pre-push 檢查](privacy-design.md#git-hooks-與-doctor)。發現私人資料或無法確認推送範圍時，停止推送。

## 完整稽核

- **本機** 在獲授權的範圍內，分別執行 [PII 掃描](privacy-design.md#本機掃描)與 [Gitleaks 掃描](supply-chain-security.md#gitleaks-掃描)。Gitleaks 主要偵測秘密，仍須核對歷次檔名、已刪除的內容、提交訊息、作者與提交者的姓名及信箱。更換提交身分不會改寫舊紀錄。
- **遠端** 核對分支、標籤、PR、Issues、附件、Releases、Wiki 與 CI 紀錄。另查第三方整合的存取範圍。乾淨的 clone 無法涵蓋所有平台資料。
- **回報** 分列工作樹、Git 歷史和遠端的結果。未取得的資料標示「未驗證」，勿據此判定安全。

## 發現誤收或誤提交

- **尚未提交**時，停止暫存或提交受影響的內容，保留使用者的檔案與既有變更。
- **已提交或推送**時，停止後續推送。若私人資料曾推送到公開 repo，即使已從最新版刪除，也要按可能外洩處理。只回報資料類別、數量、受影響的提交及是否已推送。路徑本身含 PII 時也要遮蔽，勿貼原始差異或掃描報告。
- **疑似憑證外洩**時，提醒持有人優先撤銷或輪替，勿用該憑證測試。清理歷史、強制推送與變更可見性須分別取得授權，處理後重新稽核。
