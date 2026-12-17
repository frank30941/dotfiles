# Python 與 uv 管理邊界

> 歷史文件：原先的 Home Manager uv 管理方式已退役。現行工具來源、Python 選擇與遷移以 [Python 管理](../tools/python-management.md)及 [mise 工具管理](../tools/mise-tools.md)為準；供應鏈檢查見[來源與更新規則](../supply-chain-security.md)。以下保留專案與排程的管理原則，不作為 HM activation 指南。

以 uv 統一專案的 Python 版本、虛擬環境與依賴管理，不把所有專案放進同一個環境，也不替換 macOS 或 Homebrew 的 Python。

## 工具來源

- uv／uvx 現由 mise 管理；不另外使用 `uv self update` 或新增第二套 uv 安裝。
- Homebrew Python 保留給既有工具與 dotfiles 自身的啟動程式。不要將 `python`、`python3` 或 `pip` 全域 alias 成 uv 命令。
- 每個專案以 `.python-version` 固定選用版本，`pyproject.toml` 描述相容範圍，`uv.lock` 鎖定依賴。三者一起審閱；`.venv/` 不提交。
- 不在 shell 啟動、排程或背景檢查中自動安裝 Python、同步依賴或更新 lock。

新專案可參考 [`templates/python-project/`](../../templates/python-project/README.md)。這是手動採用的範本，不會由 Home Manager 部署到 HOME，也不自動改造既有專案。

## 互動開發

先依專案相容性選擇明確版本，再於核准的準備階段安裝所需 Python、產生 lock 與建立環境。既有專案先保留原本的 Python 小版本，不因 uv 可下載新版而升級。

有已審閱 lock 的專案，可在準備階段執行：

```sh
uv sync --locked --no-python-downloads
uv run --no-sync --offline --no-python-downloads python --version
```

第一個命令仍可能下載套件及執行套件建置，不是唯讀檢查；缺少指定 Python 時應停止，另行處理安裝。`--no-sync` 不代表環境符合 lock，必須先完成同步與測試。這些是操作範例，不表示本 repo 已建立專案環境。

`source .venv/bin/activate` 可供互動使用。受控 PATH 測試會確認呼叫端的虛擬環境目錄仍優先於一般工具路徑，不載入私人 `.zshrc`。

## 排程逐項遷移

排程使用已驗證的專案環境，不依賴互動 shell、目前目錄或全域 Python。優先使用絕對路徑：

```sh
/absolute/project/.venv/bin/python /absolute/project/task.py
```

這個入口不會替環境安裝依賴或選擇另一個 Python。若程式依賴工作目錄，須在原排程機制明確設定；不要靠登入 shell 補足。venv 不可搬移，應在最終路徑建立。

1. 盤點每個任務的原入口、工作目錄、Python 版本、依賴、環境變數名稱與既有成功判準。不得將秘密值、私人設定或日誌納入此 repo。
2. 在任務原有維護位置建立專屬版本與依賴宣告，保留原入口及環境。準備依賴時才允許明確的下載／安裝，不在每輪排程做。
3. 以新環境執行語法、單元與不產生副作用的檢查。需要實際維護動作的驗證，沿用任務原有鎖與隔離限制，避免新舊入口重疊執行。
4. 核對退出碼、當輪結果與保護快照後，再修改該任務的排程入口。GitNexus 的索引驗證與 Datadog 的唯讀限制不能因換 Python 而放寬。
5. 切換後確認一輪結果；失敗時還原該任務的入口，不刪除舊環境、不覆寫失敗證據。沒有驗證的任務保持原入口。

uv 遷移不等於 Python 升級。只使用標準函式庫的固定入口若沒有環境漂移問題，可以保留；是否轉換由實際相依與可回復驗證決定。

## 歷史封裝

`nix/uv.nix` 僅保留作歷史來源，不再代表現行 uv／uvx 的提供者。遇到版本差異時，依 [mise 工具管理](../tools/mise-tools.md)確認命令來源、全域宣告及專案 override；不要以 HM activation、手動改連結或新增第二套安裝修正。

參考：[uv 專案](https://docs.astral.sh/uv/guides/projects/)、[Python 版本](https://docs.astral.sh/uv/concepts/python-versions/)、[同步與鎖定](https://docs.astral.sh/uv/concepts/projects/sync/)。
