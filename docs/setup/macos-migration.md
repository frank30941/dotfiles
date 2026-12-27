# 其他 Mac 安裝／移轉指南

> uv／pnpm 由 mise 管理，nix-darwin 承接 Homebrew 清單。每台機器須個別備份、建置與驗收。最新分工、建置與回復見[設計](../tool-management-design.md)、[指南](../tool-management-guide.md)、[runbook](../tool-management-runbook.md)。

先完成 **A：shell-only**。若要用 nix-darwin 管理系統套件和排程，再評估 **B：nix-darwin**。

## 管理方向

- nix-darwin 管理 Homebrew 清單與使用者 LaunchAgent。保留 CLI 的安裝來源，不新增 macOS 偏好設定。
- Zsh 直接載入 `shell/`，不需要 Nix。
- mise 管理 Node、uv 與 pnpm 等工具，版本見[全域宣告](../../config/mise/development-tools.toml)。保留專案 override。
- Homebrew 繼續供應現有系統工具、GUI 與字型；不自動移除未列項。

## 先確認環境與責任

```zsh
uname -m
id -un
printf '%s\n' "$HOME" "$SHELL"
command -v git zsh python3 brew mise nix
```

本指南假設 Apple Silicon macOS 與 `/bin/zsh`。分別檢查非互動、login 非互動及受控互動 PATH。其他架構、私人啟動檔與首次 prompt 另行驗證。

| 元件 | 用途與前置條件 |
| --- | --- |
| Git、zsh | 取得 dotfiles 並載入 shell-only 設定。先準備好 macOS 開發工具 |
| Homebrew | 既有工具來源；目前 PATH 假設 `/opt/homebrew`，clone 不會安裝它 |
| mise | Go／Node／Bazel 等工具由使用者另行安裝與管理；shims 存在不代表工具已可執行 |
| Node | 依 [mise 指南](../tools/mise-tools.md)核對選版與優先順序 |
| Nix | B 需要；須已有可用 Nix、`nix-command` 與 `flakes` |
| Python 3.11 以上 | 初始化與驗證命令需要，日常 Zsh 啟動不需要 |
| uv／pnpm | 由 mise 管理；依 [mise 指南](../tools/mise-tools.md) 安裝，pnpm 使用呼叫端 Node |

Homebrew、mise、Google Cloud SDK、Docker／Colima、prompt、各種開發工具與憑證都不能靠 `git clone` 安裝。需要時分別依 [Homebrew](https://docs.brew.sh/Installation)、[mise](https://mise.jdx.dev/getting-started.html)、[Nix](https://nix.dev/install-nix) 官方說明準備，不要複製另一台的私鑰或憑證。

## 取得 dotfiles

若 `~/.dotfiles` 已存在，先核對來源與本機修改，勿覆蓋。首次下載時，從以下兩種方式擇一。

### 透過 HTTPS 下載

本 repo 已公開。只需取得設定時，無須登入 GitHub 或準備 SSH 金鑰。

```zsh
git clone https://github.com/frank30941/dotfiles.git "$HOME/.dotfiles"
```

### 使用個人 SSH 帳號

已有可用的個人 SSH alias 時沿用原設定。新機尚未 clone 時，可在 `~/.config/dotfiles/ssh-git.conf`（目錄 `0700`、檔案 `0600`）建立個人設定，並在 `~/.ssh/config` 的第一個 Host 或 Match 之前加入 `Include ~/.config/dotfiles/ssh-git.conf`。先檢查既有 Include，勿覆蓋原檔或重複載入。

以下使用範例 alias，請換成新機實際設定。公司身分另用獨立 alias 和金鑰。

```sshconfig
Host github-personal
  HostName github.com
  User git
  IdentityFile ~/.ssh/REPLACE_WITH_PERSONAL_KEY
  IdentitiesOnly yes
```

`IdentityFile` 必須換成新機實際的個人金鑰位置，不能直接套用不存在的範例路徑。不改公司 `Host github.com`、不切換公司 gh 登入、不改全域 Git 身分。主機尚未信任時先核對 [GitHub 官方指紋](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints)，不要關閉主機驗證。

```zsh
ssh -T -o IdentitiesOnly=yes -o IdentityAgent=none \
  -o AddKeysToAgent=no -o UseKeychain=no \
  -o StrictHostKeyChecking=yes -o UpdateHostKeys=no \
  github-personal
```

確認 GitHub 回覆中的帳號是預期的個人帳號，再繼續操作。GitHub 認證成功但不提供 shell 時，退出碼 1 是正常的。需要 passphrase 時在本機輸入，不貼到聊天或寫進 repo。

在目前 shell 設定 `DOTFILES_OWNER` 為儲存庫擁有者。

```zsh
GIT_SSH_COMMAND='ssh -o IdentitiesOnly=yes -o IdentityAgent=none -o AddKeysToAgent=no -o UseKeychain=no -o StrictHostKeyChecking=yes -o UpdateHostKeys=no' \
  git clone "git@github-personal:${DOTFILES_OWNER:?請先指定儲存庫擁有者}/dotfiles.git" "$HOME/.dotfiles"
```

### 提交與推送

無論使用哪種方式下載，提交前都要設定並核對[公開提交身分](git-identities.md#dotfiles-公開提交)。若要強制檢查私人識別字，首次提交前依[本機私人規則](../pii-management.md#本機私人規則)重新啟用開關、匯入清單並驗證。新機差異先放在本機分支。推送前核對遠端與個人帳號，依[提交規範](../maintenance.md#提交規範)另行取得授權。

## 帳號、路徑與架構必查項目

| 位置 | 現況與新機需確認事項 |
| --- | --- |
| `shell/zshenv`、`shell/zprofile` | 來源固定為 `$HOME/.dotfiles`；改 clone 位置需同步調整載入路徑 |
| `shell/startup-path.zsh` | Homebrew `/opt/homebrew`、mise 入口與 shims；不存在的目錄會略過，不會安裝工具 |
| `nix/hosts/darwin.nix` | 共用本機帳號及家目錄。核對 oMLX 的 App 與模型位置，無須修改帳號字串 |
| `bin/dotfiles`、`nix/flake.nix` | 以目標使用者執行，透過暫存 flake 選取 `darwinConfigurations.local`。平台仍為 `aarch64-darwin`，Nix 入口為 `/nix/var/nix/profiles/default/bin/nix` |
| `shell/aliases.zsh` | `cbp`、`cpr`、`laphone` 使用[本機工具設定](#本機工具設定)或個別環境變數 |
| `tests/shell/shell-path.zsh` | 假設所需工具齊全及 Apple Silicon 路徑，不能把新機缺工具視為 shell 語法故障 |

**Intel 不能只改 flake 為 `x86_64-darwin` 就套用 B。** 還需審閱套件 platforms、mise 工具來源、Homebrew `/usr/local` 路徑與測試。這些變更不包含在本指南，須另案驗證。保留 `flake.lock`。

## A：最小 shell-only 路徑

`shell/zshenv` 與 `shell/zprofile` 直接載入 `shell/startup-path.zsh`。互動式設定另由 `shell/zshrc` 載入 `aliases.zsh` 與 `completion.zsh`。先審閱私人 `.zshrc` 與外部 hooks，避免重複載入舊的 `~/.zsh/` 連結。不要直接刪除舊連結或 profile。

1. 保留目前可用的 Terminal。使用一般帳號自己的 HOME 與 Python 3.11 以上版本，勿用 root 或 sudo 執行。先審閱 `shell/`，確認 `ZDOTDIR` 沒有另指其他目錄。下列步驟在同一個乾淨的 `/bin/zsh -f` 工作階段執行，避免載入私人設定與 hook。任何步驟失敗都先停止。

2. 先檢查啟動模組的語法、載入器與建立缺檔所需的寫入權限，再逐項預演。兩個命令都不寫入載入器。若遇符號連結、特殊檔案或其他設定，預檢會阻擋整批寫入。先查明管理來源，勿覆寫既有檔案。

   ```zsh
   python3 -IB "$HOME/.dotfiles/bin/dotfiles" bootstrap --check &&
     python3 -IB "$HOME/.dotfiles/bin/dotfiles" bootstrap --plan
   ```

3. 核對預演結果，取得寫入授權後再備份。每次備份都會在 HOME 建立獨立目錄，備份既有載入器的內容，並用 `.absent` 記錄原本不存在的檔案。只有完整備份才會印出路徑，請記下路徑供回復使用。若來源在備份期間變動、出錯或未印出路徑，勿套用，也不要使用未完成的備份。

   <!-- migration-backup:start -->

   ```zsh
   python3 -IB - <<'PY'
   import os
   import stat
   import tempfile
   from pathlib import Path


   def version(info):
       if not stat.S_ISREG(info.st_mode):
           raise SystemExit("備份只接受一般檔案")
       return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


   def inspect_file(entry):
       try:
           return version(entry.lstat())
       except FileNotFoundError:
           return None


   os.umask(0o077)
   home = Path.home()
   sources = [home / name for name in (".zshenv", ".zprofile")]
   before = {entry: inspect_file(entry) for entry in sources}
   backup = Path(tempfile.mkdtemp(dir=home, prefix=".dotfiles-migration."))
   for entry, initial in before.items():
       target = backup / (entry.name if initial else entry.name + ".absent")
       data = b""
       if initial:
           flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
           with os.fdopen(os.open(entry, flags), "rb") as src:
               if version(os.fstat(src.fileno())) != initial:
                   raise SystemExit("備份來源已變更")
               data = src.read(initial[2] + 1)
               if len(data) != initial[2] or version(os.fstat(src.fileno())) != initial:
                   raise SystemExit("讀取期間來源已變更")
       with target.open("xb") as dst:
           dst.write(data)
           dst.flush()
           saved = version(os.fstat(dst.fileno()))
       if inspect_file(target) != saved or saved[2] != len(data):
           raise SystemExit("備份檔案不完整")
   if any(inspect_file(entry) != initial for entry, initial in before.items()):
       raise SystemExit("備份期間來源已變更")
   print(backup)
   PY
   ```

   <!-- migration-backup:end -->

4. 套用後驗證兩個載入器。命令只建立缺少的 `~/.zshenv` 與 `~/.zprofile` 一般檔案。每個檔案先寫入同目錄的暫存檔，再用硬連結建立目標，避免覆寫同時出現的檔案。若中途失敗，可能只完成其中一個檔案。保留原始備份，排除問題後從預檢重新開始。

   ```zsh
   python3 -IB "$HOME/.dotfiles/bin/dotfiles" bootstrap --apply &&
     python3 -IB "$HOME/.dotfiles/bin/dotfiles" verify
   ```

5. `verify` 要求兩個載入器都符合預期。通過後依[驗證與回復](#驗證與回復)檢查實際 PATH。初始化不安裝套件、不啟用服務，也不會驗證工具版本。

不要直接複製原機 `.zshrc`。若原來有其他必要初始化，先在 repo 外保留並明確安排載入順序；不要為了讓非互動 shell 找到工具而無條件 source `.zshrc`。

需要在 Apple Silicon Mac 打包 Python 程式時，安裝 mise 管理的 uv 後，依[在新機重建 PyInstaller](../tools/python-management.md#在新機重建-pyinstaller)預演、安裝並驗收。Shell 初始化與 Darwin activation 都不會安裝這套工具。

## B：nix-darwin

先完成帳號、平台與備份檢查。Darwin 不管理家目錄的 Zsh 啟動檔。

`path:` flake 會把來源目錄帶入 Nix store；**不要把秘密、備份或額外私人檔案放進 `nix/`**。先檢查工作樹與來源清單。`bin/dotfiles` 另外要求工作樹乾淨及 Nix 檔案清單吻合；新機必要修改要逐檔審查並做本機提交，不使用 `git add .`。

透過 `bin/dotfiles` 傳入[本機帳號參數](../tool-management-design.md#來源與版本)，依[操作指南](../tool-management-guide.md#darwin-求值與建置)預覽與建置。審閱系統變更和使用者連結後，另取得授權才啟用。

## 本機值與未納管內容

本機個人化資料放在 repo 外的 `~/.config/dotfiles/` 與 `~/.config/dotfiles-local-tools/`，依用途採不同格式，不混成一份會影響所有 repo 的全域環境。這是新機手動設定方案，不會自動搬移原機 PII。

### 本機工具設定

兩個私人目錄由目前使用者持有，目錄權限設為 `0700`，檔案設為 `0600`。依需要在 `~/.config/dotfiles/` 建立下列單行純文字檔，直接填入值，不加引號、`export` 或 shell 展開式。非空的環境變數優先。

| 入口 | 環境變數 | 檔名與內容 |
| --- | --- | --- |
| `cbp`、`cpr` | `OBSIDIAN_VAULT` | `obsidian-vault.path` 填入筆記庫絕對路徑 |
| `laphone` | `ANDROID_AVD` | `android-avd` 填入模擬器名稱。SDK 預設在 `~/Library/Android/sdk`，可用 `ANDROID_HOME` 指定 |
| [Cortex MCP](../tools/cortex-mcp.md) | `CORTEX_MCP_SERVER_DIR` | `cortex-mcp-server.path` 填入已審閱的 server 絕對路徑 |

GitNexus 繼續使用 `~/.config/dotfiles-local-tools/gitnexus.json` 限定主機及 repo。同目錄另建 `gitnexus-runtime.json`，兩個更新入口共用此檔。以下為合成範例。

```json
{"storage":"sample-index","timezone":"UTC","start_hour":7,"end_hour":13}
```

`storage` 是單一目錄名。工作副本在 `~/.local/share/<storage>/<alias>`，鎖與失敗紀錄在 `~/.local/state/<storage>`。沿用既有部署時先核對兩者，勿以新目錄避開鎖。平日依指定時區判斷，包含開始小時，不含結束小時。此設定不建立排程。用 `.venv/bin/python -IB -m pytest tests/gitnexus/test_local_settings.py` 離線驗證合成設定。

### 本機路徑：`.env.example` → `local.env`

repo 的 `.env.example` 只包含實際由 `mnr` 使用的 `MONOREPO`。它是可供 zsh 載入的範例，不會自動載入，也不安裝 dotenv 工具。實際 `.env`／`.env.*` 已被 Git 排除，只有 `.env.example` 例外；建議直接把實際值放在 repo 外：

```zsh
umask 077
mkdir -p "$HOME/.config/dotfiles"
if [[ ! -e "$HOME/.config/dotfiles/local.env" && ! -L "$HOME/.config/dotfiles/local.env" ]]; then
  cp "$HOME/.dotfiles/.env.example" "$HOME/.config/dotfiles/local.env"
  chmod 600 "$HOME/.config/dotfiles/local.env"
fi
```

用編輯器把範例路徑改成新機實際專案目錄。確認此檔由自己管理、內容可信且沒有其他指令後，才在需要的 terminal 手動執行：

```zsh
source "$HOME/.config/dotfiles/local.env"
```

`source` 會執行 shell 程式，不是安全的通用 `.env` 解析器。不要載入下載檔、未知專案的 `.env`，也不要自動 source 任意工作目錄下的檔案。此指南不修改全域或既有 `.zshrc` loader。非互動工作需要 `MONOREPO` 時，從已載入的呼叫端繼承或明確傳入；不要假設會載入 `.zshrc`。採 A 不會自動載入 alias；採 B 也需在已審閱的互動設定明確 source aliases 模組，才會有 `mnr`。

### Git 姓名／email：維持 repo-local 身分

依 [Git 身分管理](git-identities.md)在新機建立個人與公司私人檔案，再核對各 repo 的作者與提交者。既有 dotfiles 入口可沿用。不要把姓名或信箱放入 `local.env`，也不要全域匯出 `GIT_AUTHOR_*` 或 `GIT_COMMITTER_*`。

密碼、token、私鑰保留在既有 Keychain／SSH 等安全機制，不放 `local.env`。repo 外檔案也可能因 Nix 的 `builtins.readFile`、生成 `text` 或其他來源引用而進入 store；不能只靠 `.gitignore` 或「放在 repo 外」判定安全，秘密不要注入 Nix store。個人值只在需要時載入，不全域 export 大量資料給所有程序。私人 `.zshrc`、Codex 全域 `~/.codex/AGENTS.md`、其他 agent 設定、登入憑證、history、cache、log 與備份都不在移轉範圍；不要直接複製整個 HOME。

## 驗證與回復

先檢查語法及非互動模式，不執行工具本身：

```zsh
/bin/zsh -fn "$HOME/.zshenv"
/bin/zsh -fn "$HOME/.zprofile"
for mode in -c -lc; do
  env PATH=/usr/bin:/bin:/usr/sbin:/sbin /bin/zsh "$mode" \
    'for tool in brew git python3 node go bazel bazelisk; do whence -p "$tool"; done; unique=("${(@u)path}"); print -r -- "PATH entries=${#path}, unique=${#unique}"'
done
```

應沒有初始化錯誤，PATH 項數與去重後相同，解析路徑符合新機決定的版本。缺工具先回到前置安裝，不能只為讓測試通過調整預期。符合測試前提時再跑 `/bin/zsh -f ~/.dotfiles/tests/shell/shell-path.zsh`；這只驗證解析與 PATH，不證明 shim 背後工具可執行。

只有私人 `.zshrc` 與 hooks 也已審閱後，才在新 Terminal 分別測 `zsh -ic`、`zsh -lic`，例如各執行 `whence -p node go git`，並確認首次 prompt 與補全。在新機另行確認 aliases 是否生效。

### Codex App 與 Pi 驗收

保留新機的本機設定，不複製舊機的信任決定，也不要信任整個 HOME。

1. 進入 `~/.dotfiles`，執行 `/opt/homebrew/bin/python3 -IB bin/dotfiles-agent-links check`。依[共用設定指南](../tools/agent-config.md#檢查套用與回復)核對或經授權建立全域規則連結，保留新機原有設定。
2. 依 [Agent 換機驗收](../tools/agent-config.md#agent-換機驗收)檢查共用與專案指令及技能。
3. 從 `~/.dotfiles/docs` 依[開始工作](../maintenance.md#開始工作)查詢，確認 `worktree=dotfiles`，並核對各工具入口。只記錄結果與未驗證項目。

### 回復

- **A：** 用仍開著的 Terminal，核對步驟 3 記下的完整備份。若有對應的 `.absent` 標記，只移除此次建立且未經修改的載入器。其餘檔案先與備份比較，確認需要回復才還原。若 shell 無法正常啟動，先使用 `/bin/zsh -f`。還原前核對備份時間與目前檔案，不覆蓋後來新增的修改。
- **B：** 依 [Runbook](../tool-management-runbook.md#回復) 核對實際變更與備份。

Git 回復只改來源，不影響已啟用的 Darwin generation。未驗收前保留備份與必要 generation。

## 官方參考

- [chezmoi：機器差異](https://www.chezmoi.io/user-guide/manage-machine-to-machine-differences/)與[設定原則](https://www.chezmoi.io/user-guide/setup/)：借用機器資料與秘密分層的原則，本 repo 不新增 chezmoi。
- [Git config](https://git-scm.com/docs/git-config)：repo-local／include 可分開個人與公司身分；不以全域作者環境變數覆蓋所有 repo。
