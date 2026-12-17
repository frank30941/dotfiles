# uv 專案範本

供新的、非套件型 Python 任務參考，不是已安裝環境。請將本目錄的設定檔複製到個別專案，修改名稱與版本後再使用；不要在 dotfiles repo 直接建立 `.venv` 或執行同步。

範例使用 Python 3.11.13，且只接受 3.11 系列。這不是對既有任務的升級要求；遷移時將 `.python-version` 與 `requires-python` 一起改成該任務已驗證的版本。依賴清單刻意為空，需依實際 imports 與原環境核對後填入，不可直接視為完整相依盤點。

在核准的準備階段，使用選定的已安裝 Python 執行 `uv lock --no-python-downloads`，再執行 `uv sync --locked --no-python-downloads`。這些命令可能連網及執行套件建置；缺少 Python 或依賴時停止處理，不讓排程自動補裝。測試通過後提交實際產生的 `uv.lock`，不要手寫 lock 或沿用其他專案的 lock。

排程使用最終路徑的 `.venv/bin/python`，不執行 `uv sync`。詳細驗證與回復流程見 [Python 管理](../../docs/reference/python-projects.md)。
