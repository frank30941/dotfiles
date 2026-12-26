# 工具管理操作指南

適用現有 Apple Silicon Mac、Determinate Nix 與 `/opt/homebrew`，不是新機自動安裝器。

## 唯讀診斷

單獨檢查本機評審與驗證環境可執行 `python3 -IB ~/.dotfiles/bin/dotfiles doctor --agents`。沿用下列退出碼。依輸出項目核對[評審設定與部署](tools/agent-config.md)或 [TLC 與驗證選擇](tools/tlc.md)。單模型舊設定仍可做 Standard，但無法通過完整三層檢查。

這項診斷只讀取必要設定，在記憶體中測試送出條件，不印出私人值、不執行 Pi 或 Java、不連網。模型廠商依本機宣告，以 OpenAI 主模型檢查路由。實際訂閱、執行結果和使用者授權需另行核對。診斷通過不授權外送。

```sh
~/.dotfiles/bin/dotfiles doctor
```

需要 Python 3.11 以上。檢查範圍、結果分級、限制與下一步提示由 doctor 當次輸出，不在文件維護另一份診斷清單。報告（含 WARN／FAIL）寫入 stdout；只有診斷本身無法完成時寫入 stderr。退出碼為 `0`（無明確錯誤）、`1`（有 FAIL）、`2`（無法完成）；警告或未驗證事項不會自動變成錯誤。

PATH 盤點只反映執行 `doctor` 的程序所繼承的環境。每個絕對目錄只掃描第一層，以裝置編號與 inode 合併指向同一目錄的路徑。報告使用從 1 開始的序號，省略私人路徑和清單以外的命令名稱。若看到 `PATH[3]`，可在同一個 zsh 用 `print -r -- "$path[3]"` 查看該項。空白項目與相對路徑會收到警告，不納入盤點，但既有的指定命令查找仍依照 PATH 順序處理。

`PATH positions` 依搜尋順序列出觀察到的入口。多個入口可能來自 wrapper、shim 或實際安裝，數字不代表安裝份數。若有權限不足等 `UNKNOWN`，統計只涵蓋可確認的部分。mise 目錄只比對能對應至 repo 工具的全域宣告，版本差異可能來自專案覆寫。要比較不同 shell，請分別在各自的環境執行 `doctor`。

診斷可在工作樹有變更時執行。Darwin 來源檢查確認必要檔案可讀、路徑未經符號連結，且 collector 含有非空白內容。語法、設定及產物另依 [Darwin 驗證需求](darwin-doctor-requirements.md) 分階段驗收。doctor 比對目前啟用的 generation、生成與部署的盤點 plist，並以 `launchctl print` 查詢目前使用者的 GUI domain 是否已註冊該服務。這項查詢只確認註冊狀態及來源，不執行盤點。

doctor 以安裝指南的單行載入器核對 `~/.zshenv` 與 `~/.zprofile`。若檔案另有初始化、是連結，或 `ZDOTDIR` 指向其他目錄，可能回報 `UNKNOWN`，需由使用者核對。診斷不執行 shell 啟動檔或被檢查的工具，且不寫入狀態。

依報告及各工具指南判斷是否需要調整來源；安裝、建置、activation 與回復仍使用下方既有流程，不因 doctor 通過就自動執行。

## 狀態與分工

`darwinConfigurations.local` 宣告 Homebrew 清單與磁碟盤點。驗收順序見 [Runbook](tool-management-runbook.md#新-mac-的-darwin-建置與磁碟盤點)。mise 管理開發工具版本與專案 override。

清單唯一來源是 `nix/homebrew-manifest.nix`。先查看清單並檢查缺項。

```sh
~/.dotfiles/bin/dotfiles-homebrew render
~/.dotfiles/bin/dotfiles-homebrew check
```

確認缺項與來源並取得安裝授權後，才可套用清單。

```sh
~/.dotfiles/bin/dotfiles-homebrew apply
```

Darwin 啟用後，套件變更以 Darwin 為主要入口，避免交替套用兩種流程；相容入口保留供檢查與回復使用。

## Darwin 求值與建置

以目標使用者執行，先審閱並提交變更。Darwin 使用[本機帳號參數](tool-management-design.md#來源與版本)。`preflight` 檢查乾淨工作樹、來源白名單與 symlink，不建置或啟用。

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

此範例不會安裝缺少的套件。求值或檢查失敗時，程式會以非零狀態結束。

## 首次啟用條件

即使 Homebrew 套件齊全，首次 `darwin-rebuild switch` 仍會涉及系統設定。先依[審閱範圍](#首次啟用審閱範圍)列出具體差異，完成備份並取得授權。勿覆寫 activation 檢查、手改生成連結或修改 `/nix/store`。

## Shell 與 mise

Zsh 直接載入 `shell/`，新開的 shell 即可讀到修改。開發工具版本見 [mise 指南](tools/mise-tools.md)。

## 驗證

依[日常驗證](maintenance.md#日常驗證)選用語法、repo、Shell、PATH、mise 與診斷測試。[Git 身分](setup/git-identities.md#管理與驗證)使用合成資料。Homebrew 與供應鏈測試可從 repo 根目錄執行下列命令。

```sh
.venv/bin/python -IB -m pytest tests/nix/test_homebrew.py tests/governance/test_supply_chain.py
```

清單檢查見[狀態與分工](#狀態與分工)，離線求值見 [Darwin 求值與建置](#darwin-求值與建置)。[mise 實機測試](tools/mise-tools.md#建立與驗證)須另行審閱。這些測試不由 doctor 執行，通過也不能證明 GUI 已驗證或 Darwin 已啟用。

## 首次啟用審閱範圍

核對 `system.primaryUser`、lock 節點、生成的 Brewfile 與預期套件清單。每次來源變更後重新建置，保留回傳的 store 路徑。已有 Darwin 時，記錄 `/run/current-system` 的目標與 `darwin-rebuild --list-generations` 的結果，比較新舊產物的 `activate`、`etc` 與 Brewfile。官方 `checkActivation` 分支前仍可能清理舊 builder 或檢查 App Management，勿當作唯讀入口。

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

套用後核對 system profile 與 `/run/current-system` 是否指向已審閱產物。比對 Homebrew 版本、mise 來源、PAM 與 `/etc/profile`，依範圍執行受控測試。發現未預期差異時先停止，勿直接依警告更新或移除套件。

`org.nixos.activate-system` 是一次性工作，核對載入狀態與最近退出碼。重開機、GUI 與私人 shell 需另行驗證。紀錄留在 repo 外，回復條件見 [Runbook](tool-management-runbook.md#nix-darwin-回復)。
