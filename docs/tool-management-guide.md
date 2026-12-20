# 工具管理操作指南

適用現有 Apple Silicon Mac、Determinate Nix 與 `/opt/homebrew`，不是新機自動安裝器。

## 唯讀診斷

```sh
~/.dotfiles/bin/dotfiles doctor
```

需要 Python 3.11 以上。檢查範圍、結果分級、限制與下一步提示由 doctor 當次輸出，不在文件維護另一份診斷清單。報告（含 WARN／FAIL）寫入 stdout；只有診斷本身無法完成時寫入 stderr。退出碼為 `0`（無明確錯誤）、`1`（有 FAIL）、`2`（無法完成）；警告或未驗證事項不會自動變成錯誤。

PATH 盤點只反映執行 `doctor` 的程序所繼承的環境。每個絕對目錄只掃描第一層，以裝置編號與 inode 合併指向同一目錄的路徑。報告使用從 1 開始的序號，省略私人路徑和清單以外的命令名稱。若看到 `PATH[3]`，可在同一個 zsh 用 `print -r -- "$path[3]"` 查看該項。空白項目與相對路徑會收到警告，不納入盤點，但既有的指定命令查找仍依照 PATH 順序處理。

`PATH positions` 依搜尋順序列出觀察到的入口。多個入口可能來自 wrapper、shim 或實際安裝，數字不代表安裝份數。若有權限不足等 `UNKNOWN`，統計只涵蓋可確認的部分。mise 目錄只比對能對應至 repo 工具的全域宣告，版本差異可能來自專案覆寫。要比較不同 shell，請分別在各自的環境執行 `doctor`。

診斷可在工作樹有變更時執行。Darwin 來源檢查只讀取預期的檔案與引用，完整求值依下方建置流程。doctor 比對目前啟用的 generation、生成與部署的盤點 plist，並以 `launchctl print` 查詢設定的主使用者是否在 GUI domain 註冊該服務。這項查詢只確認註冊狀態及來源，不執行盤點。

doctor 以安裝指南的單行載入器核對 `~/.zshenv` 與 `~/.zprofile`。若檔案另有初始化、是連結，或 `ZDOTDIR` 指向其他目錄，可能回報 `UNKNOWN`，需由使用者核對。診斷不執行 shell 啟動檔或被檢查的工具，且不寫入狀態。受控測試為 `.venv/bin/python -IB -m pytest tests/test_doctor.py`。

依報告及各工具指南判斷是否需要調整來源；安裝、建置、activation 與回復仍使用下方既有流程，不因 doctor 通過就自動執行。

## 狀態與分工

`darwinConfigurations.local` 宣告 Homebrew 清單、磁碟盤點與 Home Manager。驗收順序見 [Runbook](tool-management-runbook.md#新-mac-的-darwin-建置與磁碟盤點)。mise 管理開發工具版本與專案 override。

清單唯一來源是 `nix/homebrew-manifest.nix`。可用以下命令檢查或套用清單。

```sh
~/.dotfiles/bin/dotfiles-homebrew render
~/.dotfiles/bin/dotfiles-homebrew check
# 僅在另外確認缺項與來源後使用；本次遷移不安裝缺項：
~/.dotfiles/bin/dotfiles-homebrew apply
```

Darwin 啟用後，套件變更以 Darwin 為主要入口，避免交替套用兩種流程；相容入口保留供檢查與回復使用。

## Darwin 求值與建置

以目標使用者執行，先審閱並提交變更。Home Manager 與 Darwin 共用[本機帳號參數](tool-management-design.md#來源與版本)。`preflight` 檢查乾淨工作樹、來源白名單與 symlink，不建置或啟用。

`darwin-preview` 可能連網取得鎖定的 inputs。新機先確認可下載，再執行預覽，讓後續的 `tests/nix/darwin.py` 能離線求值。以下命令都不更新 lock。

```sh
~/.dotfiles/bin/dotfiles preflight && \
~/.dotfiles/bin/dotfiles darwin-preview && \
python3 -B ~/.dotfiles/tests/nix/darwin.py
```

確認建置規模後，再執行：

```sh
darwin_output=$(~/.dotfiles/bin/dotfiles darwin-build)
```

建置只產生 store 產物，不切換 system profile。檢查 `$darwin_output/activate`、`$darwin_output/etc` 及生成的 Homebrew 段落；不得把 activation 當成 dry-run 執行。

官方 Brewfile 可不建置直接求值；以下檢查使用臨時檔並停用 Homebrew 自動更新：

```sh
~/.dotfiles/bin/dotfiles preflight && python3 -B - <<'PYTHON'
from pathlib import Path
import os, subprocess, tempfile
root = Path.home() / '.dotfiles'
content = subprocess.check_output([root / 'bin/dotfiles', 'darwin-brewfile'], text=True)
env = {k: v for k, v in os.environ.items() if not k.startswith('HOMEBREW_BUNDLE_')}
env.update(HOMEBREW_NO_AUTO_UPDATE='1', HOMEBREW_NO_ANALYTICS='1')
with tempfile.TemporaryDirectory(prefix='dotfiles-darwin-check-') as tmp:
    path = Path(tmp) / 'Brewfile'
    path.write_text(content)
    subprocess.run(['/opt/homebrew/bin/brew', 'bundle', 'check', '--no-upgrade',
                    '--file=' + str(path)], env=env, check=True)
PYTHON
```

求值或檢查失敗時，此範例會以非零狀態結束；缺項不在本次遷移中補裝。

## 首次啟用條件

即使 Homebrew 套件都已安裝，首次 `darwin-rebuild switch` 仍可能建立 `/run/current-system`、system profile 與 `/etc` 管理項目。必須先列出產物中的具體變更、保存會被修改的原檔／連結及原本不存在的路徑，再確認是否屬於本次授權範圍。

本文件不提供可直接貼上的首次 switch 指令，避免將尚未審閱的系統變更當成套件清單遷移。不要覆寫 activation 檢查、手改生成連結或對 `/nix/store` 動手。回復限制見 [runbook](tool-management-runbook.md)。

## Home Manager 與 mise

Home Manager 隨 Darwin 啟用。首次整合前，記錄原有使用者 profile、Home Manager generation 和 `~/.zsh/` 下的 `aliases.zsh`、`path.zsh`、`completion.zsh` 連結。先比對內容，遇到未受管的同名檔案就停止，不覆寫。啟用後核對三個連結及內容。開發工具版本見 [mise 指南](tools/mise-tools.md)。

## 驗證

```sh
~/.dotfiles/bin/lint --path-test
~/.dotfiles/.venv/bin/python -IB -m pytest ~/.dotfiles/tests/nix/test_homebrew.py
~/.dotfiles/.venv/bin/python -IB -m pytest ~/.dotfiles/tests/governance/test_supply_chain.py
python3 -B ~/.dotfiles/tests/git/git-identities.py
~/.dotfiles/bin/lint --repo
python3 -B ~/.dotfiles/tests/mise/mise-tools.py
python3 -B ~/.dotfiles/tests/mise/mise-shells.py
~/.dotfiles/bin/dotfiles preflight && python3 -B ~/.dotfiles/tests/nix/darwin.py
~/.dotfiles/bin/dotfiles-homebrew check
```

上述為依範圍選用的驗證命令，不是 doctor 的執行清單；其中 `tests/mise/mise-shells.py` 會執行真實 mise activation，部分模式載入 HOME 啟動檔，不適用於禁止外部 hooks 的診斷。測試結果也不代表 GUI 已驗證或 Darwin 已啟用。

## 首次啟用審閱範圍

比對 lock 節點、Home Manager derivation、生成的 Brewfile 與預期套件清單。每次來源變更後重新建置，審閱新產物的 `activate` 與 `etc`。官方 `checkActivation` 分支前仍可能清理舊 builder 或檢查 App Management，勿當作唯讀入口。

| 位置或行為 | 啟用前確認 |
| --- | --- |
| `/etc/synthetic.conf`、`/run` | 核對內容、擁有者及權限，確認是否會調整為 `644` 或更新 run 項目 |
| `/etc/static`、`/etc/terminfo` | 查明既有檔案與連結歸屬 |
| `/run/current-system`、system profile、GC root | 記錄既有 generation 與參照，缺少前代時另備回復方案 |
| `org.nixos.activate-system` | 核對 plist 與開機服務註冊 |
| `/Applications/Nix Apps`、`/Library/Fonts/Nix Fonts` | 即使未宣告 App 或字型，仍須檢查管理目錄 |
| PAM、舊 Linux builder、hosts 與 SSH 備份 | 檢查條件式清理及還原範圍，停用 PAM 管理仍可能清理舊標記 |

### 備份、實際套用與驗收

在 repo 外保存已審閱來源、套用前的版本與連結、受影響檔案及其權限、原本不存在的路徑與回復順序。核對備份可用並取得系統變更授權後，才進行管理員驗證。

入口使用官方 `nix-env --profile /nix/var/nix/profiles/system --set <已審閱產物>`，再執行該產物的 `darwin-rebuild activate`；這與官方 switch 的 profile／activation 步驟一致，不在 root 階段重新解析可變來源。

套用後核對 system profile 與 `/run/current-system` 是否指向已審閱產物。比對 Homebrew 版本、mise 來源、HM generation、PAM 與 `/etc/profile`，依範圍執行受控測試。發現未預期差異時先停止，勿直接依警告更新或移除套件。

`org.nixos.activate-system` 是一次性工作，核對載入狀態與最近退出碼。重開機、GUI 與私人 shell 需另行驗證。紀錄留在 repo 外，回復條件見 [Runbook](tool-management-runbook.md#nix-darwin-第一期回復)。
