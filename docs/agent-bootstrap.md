# 環境摘要判讀

Codex App 與 Pi 啟動或恢復工作階段時不自動注入摘要。需要確認工作樹或工具入口時，依 [AGENTS.md](../AGENTS.md) 在目前目錄查詢。命令使用 `~/.dotfiles` 的工具，在子目錄或 linked worktree 中也不必切回主目錄。

摘要只顯示工作樹分類與 PATH 入口，無法確認實際版本、shim 目標或 shell alias。完整 `context` JSON 含路徑，勿寫入紀錄。

```text
worktree=dotfiles node=mise-wrapper python3=homebrew uv=mise-only pnpm=mise-only
```

| 欄位 | 判讀與處理 |
| --- | --- |
| `worktree` | `dotfiles` 含 linked worktree。`other` 表示其他 Git 工作樹，`none` 表示不在工作樹內。修改前確認目標 checkout。 |
| `node` | `mise-wrapper` 經 `bin/mise-cli/` 選版，專案可覆寫全域版本。 |
| `python3` | 常見入口為 `homebrew`，啟用虛擬環境後可能是 `virtualenv`。 |
| `uv`、`pnpm` | 預期皆為 `mise-only`。若不符，先[診斷](#發現異常時)再使用。 |

`mise-shim` 表示經過 shim，`mise-install` 表示直接命中安裝目錄。`missing` 表示 PATH 找不到命令，`unknown` 表示無法判定。PATH 入口含 `..` 時可能跨過符號連結，摘要保守回報 `unknown`。

## 發現異常時

- 查詢失敗時保留 `unknown`，勿自行安裝或修復。
- 工具入口異常時，在同一環境執行[唯讀診斷](tool-management-guide.md#唯讀診斷)。`WARN` 需比對 [PATH 順序](maintenance.md#path-與工具優先順序)與專案覆寫。舊版目錄存在不代表正在使用該版本。`FAIL` 時暫停依賴該工具的步驟，繼續其他工作。
- 需確認 mise 選版時，僅在已審閱的專案中執行下列離線查詢，將 `pnpm` 換成目標工具。

  ```sh
  MISE_OFFLINE=1 MISE_AUTO_INSTALL=0 MISE_NO_HOOKS=1 MISE_NO_ENV=1 /opt/homebrew/bin/mise which pnpm
  ```
