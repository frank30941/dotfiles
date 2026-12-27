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

## 在新機重建 PyInstaller

適用於 Apple Silicon Mac 的 arm64 打包工具。[版本清單](../../config/uv/pyinstaller.toml)固定 CPython、PyInstaller、macholib 和其餘四個相依套件。更新版本只改這份清單，再做隔離驗收。dotfiles 的開發環境繼續使用根目錄的 `.python-version` 和 `uv.lock`。

1. 先準備 macOS Command Line Tools，依 [mise 指南](mise-tools.md)安裝 uv。從 dotfiles 根目錄執行下列命令，確認使用 `bin/mise-only/uv`。預演只列印安裝指令，不會下載或安裝。

   ```sh
   bin/mise-only/uv --version
   python3 -IB bin/dotfiles pyinstaller-plan
   ```

2. 核對預演中的版本與[命令清單](../../lib/uv_tools.py)。本流程採用 uv 預設目錄。若已存在 `~/.local/share/uv/tools/pyinstaller` 或 `~/.local/bin` 下的同名入口，先執行 `doctor`。已符合宣告就略過安裝。遇到衝突先確認來源並備份，勿強制覆寫。
3. 取得安裝授權後，從同一目錄依序執行預演列出的兩行指令。第一行以 `--no-bin` 安裝指定的 Python，不改寫 shell 的 `python3`。第一行成功後才執行第二行，讓 uv 以指定直譯器安裝固定版本的 wheel，並用 `--with-executables-from` 一併提供 macholib 的三個命令。下載失敗或找不到對應的 wheel 時停止，保留原環境。
4. 開新的登入 shell，回到 dotfiles 根目錄驗收。預期 `uv pip check` 通過，`doctor` 的 `uv PyInstaller`、`packages` 和 `entries` 三項均顯示 `PASS`。

   ```sh
   bin/mise-only/uv --offline --no-python-downloads pip check --python "$HOME/.local/share/uv/tools/pyinstaller/bin/python"
   python3 -IB bin/dotfiles doctor
   ```

5. 在新的暫存目錄用合成程式測試目錄版與單檔版。兩個執行檔都應印出清單中的 Python 和 macholib 版本。單檔程式啟動時需要作業系統允許建立 semaphore。

   ```sh
   (
     set -eu
     work=$(mktemp -d)
     cd "$work"
     printf '%s\n' 'import sys, macholib' 'print(sys.version.split()[0], macholib.__version__)' > probe.py
     pyinstaller --onedir --name ProbeDir --target-arch arm64 probe.py
     ./dist/ProbeDir/ProbeDir
     pyinstaller --onefile --name ProbeOne --target-arch arm64 probe.py
     ./dist/ProbeOne
   )
   ```

### 判讀飄移與回復

`doctor` 唯讀比對預設目錄中的直譯器連結、`pyvenv.cfg`、uv 安裝紀錄、各套件的 `METADATA` 和九個命令入口。它不執行打包程式，也不檢查每個檔案的雜湊。版本清單不保證下載來源永久可用或打包產物逐位元相同。

| 結果 | 處理方式 |
| --- | --- |
| `WARN` 尚未安裝 | 需要打包工具時再依上方流程重建。 |
| `WARN` 其他入口優先 | 用 `whence -a` 搭配該命令查核目前 PATH 與專案環境。 |
| `FAIL` 宣告、安裝或入口不符 | 依失敗項目核對版本、來源和連結，勿直接編輯 `uv-receipt.toml`。以最後通過驗收的清單在隔離環境重建。 |

若要回復，先使用保留的原環境中命令的絕對路徑，確認可打包後再還原對應的入口。不要移除其他專案仍使用的 Python。需要 Intel 或 universal2 產物時，另用支援目標架構的環境驗證。這套工具不會建立全域 `pip`，也不會載入其他專案的依賴。

## 遷移與移除條件

1. 備份完整環境、套件名稱與版本、工具入口、uv tool receipt，以及 editable 安裝的來源資訊。原始備份與診斷紀錄保留在 repo 外。
2. 使用相同 Python 次版本建立遷移副本。`uv venv --allow-existing --python <版本> <環境路徑>` 可保留既有套件檔案，但不能據此假定原生擴充相容；不要將此方法直接用於跨次版本遷移。
3. 比對全部套件版本，檢查 Python 啟動、SSL、原生擴充及 `uv pip check --python <環境>/bin/python`。工具另驗證入口與實際功能；Cortex 等服務的離線檢查不等同認證或遠端連線驗證。
4. 副本驗證通過後才切換正式環境，再次檢查。既有工具入口、editable 來源與專案程式碼保持不變。
5. 同時確認 `brew uses --installed --recursive <formula>`、虛擬環境、符號連結與原生函式庫均不再引用待移除版本，才移除指定 Homebrew Python。保留其他 formula 需要的 Python。

Homebrew cleanup 可能刪除虛擬環境固定引用的 Cellar 版本。環境備份若仍引用已移除的直譯器，不能單靠複製回原位恢復執行；須先恢復對應直譯器，或使用 uv 重建並驗證。不要手動修改 Homebrew 產生的連結來掩蓋缺少的版本。

回復前核對原直譯器及其相依套件仍可用，再還原配對的環境與工具入口。重新執行上述檢查與各工具的離線功能測試，將結果留在 repo 外。
