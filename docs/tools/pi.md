# Pi 安裝與維護

Pi 本體由 mise 的 npm backend 管理，`bin/mise-cli/pi` 轉交 shim，保留專案 override。版本以 `config/mise/development-tools.toml` 為準。直接依賴固定後，仍要核對間接依賴。

全域規則與自建技能入口見 [Codex 與 Pi 共用設定](agent-config.md)。

## 安裝

先依移轉指南準備 [mise 宣告](../../config/mise/development-tools.toml)的 Node，在一般 zsh 確認 `command -v node npm` 與 `node --version`，再安裝 Pi：

```sh
pi_version=1.10.0
NPM_CONFIG_IGNORE_SCRIPTS=true mise install "npm:@earendil-works/pi-coding-agent@$pi_version"
~/.dotfiles/bin/dotfiles doctor
```

來源見 [mise 工具](mise-tools.md#其餘-cli-與保留安裝的例外)。依[離線驗收](mise-tools.md#pi-與-mssql-離線驗收)檢查相依套件。doctor 不會啟動 Pi，也無法驗證擴充相容性。

選用擴充時，先在本機設定 `PI_PACKAGE` 為已審閱的 npm 套件名稱、`PI_VERSION` 為確切版本。以下命令會修改 Pi 使用者設定及套件目錄。

```sh
pi install "npm:${PI_PACKAGE:?}@${PI_VERSION:?}"
```

其他 Pi 設定、模型認證、MCP 連線、私人擴充功能與服務端設定需另行配置；本文件不會重建它們。第三方套件可執行程式碼，安裝或升級前應審閱來源。

## 更新與檢查

依[供應鏈來源與更新規則](../supply-chain-security.md)逐項更新；不要以整批更新取得待審閱版本。

`pi update --all` 可能先更新擴充，才回報本體不能自行更新。本體仍由 mise 選版；若 Homebrew 版 mise 在 Sigstore 驗證出現 `bad protocol version`，先確認是否低於 [2026.12.2](https://github.com/jdx/mise/releases/tag/v2026.12.2)，不要關閉驗證。

1. 記錄目標套件的目前版本、可信上游、預定版本與本機修改；Pi 本體、npm 擴充及本機擴充分開處理。無法確認來源時先保留現況。
2. 審閱該版變更、安裝腳本、間接依賴及權限需求，備份會被修改的設定與套件資料至 repo 外。直接版本 pin 不代表間接依賴已完整鎖定。
3. 確認目前 Pi／npm 版本支援的單一套件更新方式與確切版本參數，再執行該項更新；上方安裝範例不能直接當作所有版本的升級或回復指令。
4. 驗證目標套件、必要功能及其他套件版本是否符合預期，在 repo 外保存版本紀錄。失敗時依備份回復該項，不用整批升級或自動修復掩蓋問題。

漏洞檢查可使用 `npm --prefix "$HOME/.pi/agent/npm" audit`，但它會連線至設定的 registry 並提交相依套件資訊；先確認目標環境與資料傳送範圍。audit 結果不證明套件沒有惡意程式。發現問題後先審閱修補版本及影響，不直接執行 `audit fix`。

## Worktree 設定檔

`pi-worktree-include` 不會建立 worktree，也不會自動複製檔案。在來源 checkout 啟動 Pi，建立目標 worktree 後執行 `/worktree-include <目標路徑>`；它只複製來源 `.worktreeinclude` 選取且 Git 忽略的檔案，不覆蓋目標既有檔案。`.env` 等可能包含秘密的檔案仍需依所在環境保護。

## 本機擴充功能

分別核對本機自動探索的擴充、npm 套件與純設定目錄，避免重複註冊。設定檔存在無法證明程式已安裝。重建前核對上游 commit、相依套件與本機修改，來源不明時保留原狀。
