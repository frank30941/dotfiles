# Codex 與 Pi 專案初始化

先確認 Agent 是否分別收到專案規則與啟動摘要。能讀到 [AGENTS.md](../AGENTS.md) 不代表摘要已載入。日常工作先[判讀摘要](#確認啟動摘要)，新機設定或摘要缺失時再查專案信任。調整載入範圍前先查[規則分工](agent-governance.md)。

## 確認啟動摘要

兩個入口都在當前工作目錄執行 [`context --summary`](../bin/dotfiles)。完整 `context` JSON 含路徑，勿用作啟動訊息或寫入紀錄。以下範例顯示 PATH 入口，無法證明實際版本、shim 目標或 shell alias。

```text
worktree=dotfiles node=mise-wrapper python3=homebrew uv=mise-only pnpm=mise-only
```

| 欄位 | 判讀與處理 |
| --- | --- |
| `worktree` | `dotfiles` 含 linked worktree。`other` 表示其他 Git 工作樹，`none` 表示不在工作樹內。修改前確認目標 checkout。 |
| `node` | `mise-wrapper` 經 `bin/mise-cli/` 選版，專案可覆寫全域版本。 |
| `python3` | 常見入口為 `homebrew`，啟用虛擬環境後可能是 `virtualenv`。 |
| `uv`、`pnpm` | 預期皆為 `mise-only`。若不符，先[診斷](#發現異常時)再使用。 |

`mise-shim` 表示經過 shim，`mise-install` 表示直接命中安裝目錄。`missing` 表示 PATH 找不到命令，`unknown` 表示無法判定。PATH 入口含 `..` 時可能跨過符號連結，摘要保守回報 `unknown`。五欄全為 `unknown` 可能是入口查詢失敗，或 Pi 收到不符合五欄格式的輸出。

缺少摘要或環境改變時，依 [README 的補查步驟](../README.md#開始工作)在同一環境查詢。手動補查只能確認當下環境，無法驗證自動載入。

## 只信任本機的 dotfiles

新機先[核對共用指令入口](tools/agent-config.md#檢查套用與回復)。確認 checkout 為 `~/.dotfiles`，審閱下列入口、`bin/dotfiles` 與它載入的 [checked_process.py](../bin/checked_process.py) 和 [git_commands.py](../bin/git_commands.py)，確認 `/opt/homebrew/bin/python3` 可用。取得授權後才設定信任，勿複製舊雜湊或整份信任檔。

### Codex Desktop

1. 確認 Desktop 已信任此專案。在 **Settings → Hooks** 或 **Review hooks** 中，只啟用並信任 [`.codex/hooks.json`](../.codex/hooks.json) 的 `SessionStart`。核對 matcher 為 `^(startup|resume)$`、逾時 5 秒、命令為上述摘要查詢。定義變更後須[重新審閱](https://developers.openai.com/codex/hooks/#review-and-trust-hooks)。
2. 若用 Desktop 內附的 app-server 查核，在專案根目錄查詢 `hooks/list`。核對 `sourcePath`、`enabled=true` 和 `trustStatus=trusted`，僅啟用仍可能略過 hook。

### Pi

1. 審閱 [Pi 擴充](../.pi/extensions/dotfiles-context.ts)與其他專案資源。從 `~/.dotfiles` 啟動互動式 Pi，在提示或 `/trust` 選目前目錄的 **Trust**。子目錄可能沿用此決定，勿信任父目錄或將全域 `defaultProjectTrust` 設為 `always`。
2. 核對目前 profile 的 `trust.json`（預設在 `~/.pi/agent/`，可由 `PI_CODING_AGENT_DIR` 指定），確認只新增此 checkout 的實際絕對路徑。Pi 1.5.0 在 `ask` 下若無法詢問且沒有信任決定，會略過專案擴充。`--approve` 僅對單次命令有效。

## 驗收新工作階段

1. 審閱會載入的資源，先在終端機補查摘要作為比對基準。Desktop 與終端機的 PATH 可能不同。若無法安全啟動，回報未驗證範圍。
2. 在 Desktop 的 dotfiles 專案開新對話，並從同一根目錄啟動新的 Pi 程序。Pi 不加 `--approve`、`--no-approve`，也不手動指定擴充。兩者都以以下提示作為第一則訊息，勿貼入預期答案。

   > 只根據第一則使用者訊息前自動提供的內容回答。不要使用工具、讀檔、執行命令或猜測。請列出全域與專案規則的標題、專案指定的初始化指南相對路徑和一個指定版本號。另逐字回報獨立收到的啟動環境摘要。若只有欄位說明或範例，請回答「未收到獨立摘要」。

3. 核對[共用指令](../agent-config/AGENTS.md)與[專案指令](../AGENTS.md)。獨立摘要須恰好出現一次，欄位順序同範例、`worktree=dotfiles`，其餘四欄符合各程序的 PATH。只收到規則、事後補查或五欄全為 `unknown` 都不算通過。

| Agent | 自動載入時機 | 2026-12-15 原機驗收 |
| --- | --- | --- |
| Codex | `SessionStart` 在 `startup`、`resume` 輸出一行 | 原為已啟用但未信任。以 `config/value/write` 只更新該 hook 的 `trusted_hash`，經 `hooks/list` 確認後，新對話未呼叫工具即回報規則與摘要。 |
| Pi 1.5.0 | `session_start` 在 `startup`、`new`、`resume` 取得摘要，下一次 `before_agent_start` 傳入隱藏訊息後清空 | 以 `ProjectTrustStore` 只信任此 checkout。新 CLI 程序未加 `--approve`，使用正式信任紀錄、全域指令入口、暫存 HOME 和離線模型替身，首輪輸入含兩份規則及一次摘要。未測遠端模型回覆。 |

## 發現異常時

- 只有規則而無摘要時，先查 [Codex hook 信任](#codex-desktop)或 [Pi 專案信任](#pi)。修改入口後依 [README](../README.md#日常驗證)執行 Agent 初始化測試，再驗收新工作階段。
- 工具入口異常時，在同一環境執行[唯讀診斷](tool-management-guide.md#唯讀診斷)。`WARN` 需比對 [PATH 順序](../README.md#path-與工具優先順序)與專案覆寫。舊版目錄存在不代表正在使用該版本。`FAIL` 時暫停依賴該工具的步驟，繼續其他工作。
- 需確認 mise 選版時，僅在已審閱的專案中執行下列離線查詢，將 `pnpm` 換成目標工具。

  ```sh
  MISE_OFFLINE=1 MISE_AUTO_INSTALL=0 MISE_NO_HOOKS=1 MISE_NO_ENV=1 /opt/homebrew/bin/mise which pnpm
  ```
