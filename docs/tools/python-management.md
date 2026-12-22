# Python 管理

mise 管理 uv 的版本；uv 管理開發用 Python、虛擬環境與 Python 工具。Homebrew 工具所需的 Python 相依套件繼續由 Homebrew 管理；其他既有安裝須先檢查外部環境是否仍有引用，再決定是否移除。

dotfiles 的開發環境與 pytest 指令見 [Python 開發環境](../maintenance.md#python-開發環境)。

## 設定來源與啟用

`config/uv/uv.toml` 設定：

```toml
python-preference = "only-managed"
```

如需套用這份設定，將 `~/.config/uv/uv.toml` 連結至 `~/.dotfiles/config/uv/uv.toml`。此連結不由 Nix activation 建立；新機先審閱、備份原有 uv 設定，確認目標不存在後再建立：

```sh
mkdir -p ~/.config/uv
ln -s ~/.dotfiles/config/uv/uv.toml ~/.config/uv/uv.toml
```

`only-managed` 要求 uv 使用由 uv 安裝的 Python，避免在缺少指定版本時改用 Homebrew 或 pyenv。它不會移動既有環境、不會改寫 `python`／`python3` 的 shell 路徑，也不會移除其他來源的 Python。專案設定、環境變數及命令列選項仍可能覆寫使用者設定，應在實際工作目錄確認結果。

來源：[uv 的 Python 選擇規則](https://docs.astral.sh/uv/concepts/python-versions/#requiring-or-disabling-managed-python-versions)、[設定優先順序](https://docs.astral.sh/uv/concepts/configuration-files/)。

## 安裝與確認來源

依專案需求指定 Python 版本；若不需要新增 shell 命令入口，可使用 `--no-bin`：

```sh
uv python install --no-bin 3.13.18
uv python find --no-python-downloads 3.13
```

在預設儲存位置下，後者應指向 `~/.local/share/uv/python/`。需要固定修補版本時，應明確指定完整版本；不要為了遷移環境順便更新專案需求。

檢查既有虛擬環境時，除了閱讀 `pyvenv.cfg`，也要確認實際直譯器，因為設定檔可能保留舊版路徑：

```sh
.venv/bin/python -I -c 'import sys; print(sys.version); print(sys.base_prefix)'
```

## 遷移與移除條件

1. 備份完整環境、套件名稱與版本、工具入口、uv tool receipt，以及 editable 安裝的來源資訊。原始備份與診斷紀錄保留在 repo 外。
2. 使用相同 Python 次版本建立遷移副本。`uv venv --allow-existing --python <版本> <環境路徑>` 可保留既有套件檔案，但不能據此假定原生擴充相容；不要將此方法直接用於跨次版本遷移。
3. 比對全部套件版本，檢查 Python 啟動、SSL、原生擴充及 `uv pip check --python <環境>/bin/python`。工具另驗證入口與實際功能；Cortex 等服務的離線檢查不等同認證或遠端連線驗證。
4. 副本驗證通過後才切換正式環境，再次檢查。既有工具入口、editable 來源與專案程式碼保持不變。
5. 同時確認 `brew uses --installed --recursive <formula>`、虛擬環境、符號連結與原生函式庫均不再引用待移除版本，才移除指定 Homebrew Python。保留其他 formula 需要的 Python。

Homebrew cleanup 可能刪除虛擬環境固定引用的 Cellar 版本。環境備份若仍引用已移除的直譯器，不能單靠複製回原位恢復執行；須先恢復對應直譯器，或使用 uv 重建並驗證。不要手動修改 Homebrew 產生的連結來掩蓋缺少的版本。

回復前核對原直譯器及其相依套件仍可用，再還原配對的環境與工具入口。重新執行上述檢查與各工具的離線功能測試，將結果留在 repo 外。
