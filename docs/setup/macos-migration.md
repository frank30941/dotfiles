# 其他 Mac 安裝／移轉指南

> uv／pnpm 由 mise 管理，nix-darwin 承接 Homebrew 清單。每台機器須個別備份、建置與驗收。最新分工、建置與回復見[設計](../tool-management-design.md)、[指南](../tool-management-guide.md)、[runbook](../tool-management-runbook.md)。

這是個人設定來源，不是整台 Mac 的安裝器。先選 **A：shell-only**；需要原有三個 shell 模組時，再評估 **B：standalone Home Manager**。Darwin 的第一階段流程另外依工具管理指南執行；不要把 HM activation 當成 Darwin switch。

## 管理方向

- nix-darwin 第一階段承接既有 Homebrew 清單；不搬移 CLI 的安裝來源、不新增 macOS 偏好設定。
- Home Manager 保持 standalone，管理原有 shell 模組；日後整合到 Darwin module 屬於後續階段。
- mise 管理開發工具，包含 Node 24.22.3、uv 與 pnpm；專案 override 保留。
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
| Node | PATH 保留 Node **24.22.3** 的既有優先順序；不替新機安裝，也不改 mise 全域 Node 版本 |
| Nix | B 與 Darwin 流程需要；須已有可用 Nix、`nix-command` 與 `flakes` |
| Home Manager | B 使用 flake 鎖定的函式庫；不必先裝獨立 CLI。本 repo 設 `programs.home-manager.enable = false`，不會提供 `home-manager` 命令 |
| Python 3 | `bin/dotfiles` 所需；shell-only 本身不需要 |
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

無論使用哪種方式下載，提交前都要設定並核對[公開提交身分](git-identities.md#dotfiles-公開提交)。新機差異先放在本機分支。推送前核對遠端與個人帳號，依[提交規範](../../README.md#提交規範)另行取得授權。

## 帳號、路徑與架構必查項目

| 位置 | 現況與新機需確認事項 |
| --- | --- |
| `shell/zshenv`、`shell/zprofile` | 來源固定為 `$HOME/.dotfiles`；改 clone 位置需同步調整載入路徑 |
| `shell/startup-path.zsh` | Homebrew `/opt/homebrew`、Node 24.22.3、mise／SDK 路徑；不存在的目錄會略過，不會安裝工具 |
| `nix/hosts/home.nix`、`nix/hosts/darwin.nix` | 共用本機帳號及家目錄。核對 oMLX 的 App 與模型位置，無須修改帳號字串 |
| `bin/dotfiles`、`nix/flake.nix` | 以目標使用者執行，透過暫存 flake 選取 `homeConfigurations.local` 或 `darwinConfigurations.local`。平台仍為 `aarch64-darwin`，Nix 入口為 `/nix/var/nix/profiles/default/bin/nix` |
| `nix/modules/zsh/aliases.zsh` | `cbp`、`cpr`、`laphone` 使用[本機工具設定](#本機工具設定)或個別環境變數 |
| `nix/uv.nix`、`nix/pnpm.nix` | 歷史封裝，現行 HM 不引用；不要重新安裝重複入口 |
| `tests/shell-path.zsh` | 假設所需工具齊全及 Apple Silicon 路徑，不能把新機缺工具視為 shell 語法故障 |

**Intel 不能只改 flake 為 `x86_64-darwin` 就套用 B。** 還需審閱套件 platforms、mise 工具來源、Homebrew `/usr/local` 路徑與測試。這些變更不包含在本指南，須另案驗證。`home.stateVersion = "24.05"` 是相容性設定，不因換機或更新日期而自行升版；保留 `flake.lock`。

## A：最小 shell-only 路徑

此路徑只設定 PATH 與安全 exports，不部署 aliases、補全或 uv／pnpm，不需要 Nix。已存在的 `~/.zsh/path.zsh` 仍可能被載入，先審閱它的內容與來源。

1. 開著目前可用的 Terminal，先備份，不直接覆寫。下面在新機同一個 zsh 視窗執行；備份留在 repo 外並保留符號連結。

   ```zsh
   umask 077
   migration_backup="$HOME/.local/state/dotfiles-migration/$(date +%Y%m%dT%H%M%S)"
   mkdir -p "$migration_backup"
   for name in .zshenv .zprofile; do
     if [[ -e "$HOME/$name" || -L "$HOME/$name" ]]; then
       cp -pP "$HOME/$name" "$migration_backup/$name"
     else
       touch "$migration_backup/$name.absent"
     fi
   done
   printf '%s\n' "$migration_backup"
   ```

2. 審閱原 `.zshenv`、`.zprofile` 及 repo 的 `shell/`。若含私人初始化、秘密或其他管理工具生成的連結，先另行合併；不要直接用下一步蓋掉。範例假設已確認可由兩個一般載入檔取代，且已備份。repo 的 exports 也保留原有 Vagrant／NVM 預設，不適用時先在本機分支調整。

3. 先做不執行設定的語法檢查，再寫入兩個載入器；若原檔是符號連結，先停止，由原管理工具決定遷移方式，不能透過連結覆寫生成檔。

```zsh
() {
for file in "$HOME/.dotfiles"/shell/*; do /bin/zsh -fn "$file" || return 1; done
if [[ -L "$HOME/.zshenv" || -L "$HOME/.zprofile" ]]; then
  print -u2 '啟動檔由符號連結管理，先停止並處理來源'
else
  printf '%s\n' 'source "$HOME/.dotfiles/shell/zshenv"' > "$HOME/.zshenv"
  printf '%s\n' 'source "$HOME/.dotfiles/shell/zprofile"' > "$HOME/.zprofile"
fi
}
```

不要直接複製原機 `.zshrc`。若原來有其他必要初始化，先在 repo 外保留並明確安排載入順序；不要為了讓非互動 shell 找到工具而無條件 source `.zshrc`。

## B：完整 standalone Home Manager 路徑

先完成帳號／平台審閱與備份。此路徑只管理三個 `.zsh/` 模組；uv／uvx／pnpm／pnpx 由 mise 提供。Home Manager 不管理 `.zshenv`／`.zprofile` 載入器，所以仍需 A 的步驟。把上述三個目標檔逐一備份至同一個 repo 外目錄，記錄原本不存在的檔案；不論是否已有 Home Manager，都先記錄 `~/.nix-profile`、使用者 Nix package profile 與 Home Manager profile 的原始連結／generation，並用該機現行 profile 管理方式記錄套件清單。若已有 Home Manager，也記錄其 generation 的實際 store 路徑。activation 除了三個檔案，也會改動這些 profile／套件狀態；無法準備對應回復方式時，先留在 A。

`path:` flake 會把來源目錄帶入 Nix store；**不要把秘密、備份或額外私人檔案放進 `nix/`**。先檢查工作樹與來源清單。`bin/dotfiles` 另外要求工作樹乾淨及 Nix 檔案清單吻合；新機必要修改要逐檔審查並做本機提交，不使用 `git add .`。

先透過 dotfiles 傳入[本機帳號參數](../tool-management-design.md#來源與版本)並預覽建置需求。直接對 repo 的 `nix/` 建置這兩個 configuration 會缺少帳號參數。

```zsh
~/.dotfiles/bin/dotfiles home-preview
```

解析 flake 可能取得鎖定 inputs。缺少 cache 時可能下載或建置大量相依套件。先評估清單與資源需求，無法接受時停在預覽階段。

`bin/dotfiles build` 預設 `--offline`，它會停用 substituters，**不等於保證無網路、無建置或只處理幾個檔案**；缺少 store 產物可能轉成本機大量建置。[Nix 官方參數說明](https://nix.dev/manual/nix/2.32/command-ref/new-cli/nix3-build)

確認可接受下載／建置後，才執行這個不更新 lock、也不啟用的建置：

```zsh
hm_generation=$(~/.dotfiles/bin/dotfiles home-build)
[[ -x "$hm_generation/activate" ]] && printf '%s\n' "$hm_generation"
```

只有建置成功、輸出為單一 `/nix/store/` 路徑且 `activate` 存在時才繼續。審閱產物 `home-files` 的連結與 `activate`，比較前代；檢查目標帳號、home 路徑、三個管理檔案與套件範圍。以產物支援的 `DRY_RUN` 預覽 activation（原機鎖定版本的腳本已確認支援）：

```zsh
DRY_RUN=1 "$hm_generation/activate"
```

遇到既有檔案衝突先停止，審閱並備份後才移開衝突檔；不使用 force、不刪除既有使用者資料。確認預覽符合預期，再選適用方式：

- **新機沒有前代 generation：** `bin/dotfiles activate` 目前會在讀取前代時失敗，不能當首次安裝器。經上述檢查後，直接執行已建置的 `"$hm_generation/activate"`；這次不會建立 repo 工具的 `last-switch.json` 回復紀錄。
- **已有 generation 且 wrapper 的路徑與 configuration 相符：** 使用 `~/.dotfiles/bin/dotfiles activate`，讓它記錄前後代與回復狀態；它會再次建置／比對。先確認目標仍是剛才審閱的來源。

直接 activation 是 Home Manager 的標準產物入口；本段只處理 HM；另有 Darwin configuration，但不可在此步驟執行 `darwin-rebuild switch`。[Home Manager activation 說明](https://home-manager.dev/manual/unstable/internals/activation.html)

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

`storage` 是單一目錄名。工作副本在 `~/.local/share/<storage>/<alias>`，鎖與失敗紀錄在 `~/.local/state/<storage>`。沿用既有部署時先核對兩者，勿以新目錄避開鎖。平日依指定時區判斷，包含開始小時，不含結束小時。此設定不建立排程。用 `.venv/bin/python -IB -m pytest tests/local-settings.py` 離線驗證合成設定。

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

應沒有初始化錯誤，PATH 項數與去重後相同，解析路徑符合新機決定的版本。缺工具先回到前置安裝，不能只為讓測試通過調整預期。符合測試前提時再跑 `/bin/zsh -f ~/.dotfiles/tests/shell-path.zsh`；這只驗證解析與 PATH，不證明 shim 背後工具可執行。

只有私人 `.zshrc` 與 hooks 也已審閱後，才在新 Terminal 分別測 `zsh -ic`、`zsh -lic`，例如各執行 `whence -p node go git`，並確認首次 prompt 與補全。原機受控互動測試不能代替新機驗收。原機去敏後 aliases source 尚未重新啟用，也不能作為新機套用成功的證據。

### Codex Desktop 與 Pi 的專案信任和驗收

無論採 A 或 B，使用 Codex Desktop 或 Pi 時，請在新機為使用的工具個別設定信任。Git checkout 會帶入專案規則、hook 與擴充程式，信任決定留在原機。不要從原機複製 `~/.codex/config.toml`、`~/.pi/agent/trust.json` 或舊的 hook 雜湊。

1. 進入 `~/.dotfiles`，執行 `/opt/homebrew/bin/python3 -IB bin/dotfiles-agent-links check`。依[共用設定指南](../tools/agent-config.md#檢查套用與回復)核對或經授權建立全域規則連結，保留新機原有設定。
2. 依[專案信任步驟](../agent-bootstrap.md#只信任本機的-dotfiles)審閱來源並取得授權。Codex Desktop 只信任這個 checkout 的 `SessionStart` 定義。Pi 在專案根目錄用 `/trust` 保存目前目錄的決定，不信任整個 HOME。
3. 執行 `/opt/homebrew/bin/python3 -IB bin/dotfiles context --summary`，確認能產生五欄摘要。再依[新工作階段驗收](../agent-bootstrap.md#驗收新工作階段)開啟全新 Desktop 對話和不帶 `--approve` 的 Pi 程序。兩者都要能在首次輸入時取得全域規則、專案規則與獨立摘要。若只收到規則，先查 Codex 的 hook 個別信任及 Pi 的專案決定。
4. 分別記錄兩個工具的驗收結果及未驗證項目，不保存完整對話或環境傾印。技能與規則覆寫另依 [Agent 換機驗收](../tools/agent-config.md#agent-換機驗收) 檢查。

### 回復

若要停止自動載入摘要，在 Codex Desktop 停用該專案的指定 hook，或在 Pi 的 `/trust` 將該目錄改為不信任。Pi 也會略過其他受信任機制管理的專案資源。保留其他專案設定。Git 或 Home Manager 回復不會還原這兩項本機決定。

- **A：** 用仍開著的 Terminal，將備份的 `.zshenv`／`.zprofile` 還原；原本不存在的檔案只移除此次建立的載入器。若 shell 無法正常啟動，先使用 `/bin/zsh -f`。還原前核對備份時間與目前檔案，不覆蓋後來新增的修改。
- **B，經 wrapper 套用且已有成功紀錄：** `~/.dotfiles/bin/dotfiles rollback`；僅在目前 generation 仍吻合紀錄時可用，不會回復 shell-only 載入器或 Git 原始碼。
- **B，直接啟用且有前代：** 執行事先記錄、仍存在的前代 store 路徑下的 `activate`，再比對受管檔案。
- **B，首次啟用且無前代：** 沒有可用 generation rollback。依三個目標的備份清單還原檔案只算部分回復；activation 也會建立 Home Manager profile，並在使用者 package profile 安裝 `home-manager-path`。須對照啟用前記錄，按該機原有 profile 管理方式逐項回復套件／profile 狀態；不能只移除三個連結就宣稱已完整還原。不要刪 `/nix/store` 或整批清除 profiles，無法確認原始狀態時停止並個別檢查。

Git 回復只改來源，不等於回復已啟用的 Home Manager。先保留備份與必要 generation，未驗收前不做 garbage collection。

## 官方參考

- [chezmoi：機器差異](https://www.chezmoi.io/user-guide/manage-machine-to-machine-differences/)與[設定原則](https://www.chezmoi.io/user-guide/setup/)：借用機器資料與秘密分層的原則，本 repo 不新增 chezmoi。
- [NixOS 手冊](https://nixos.org/manual/nixos/stable/index.html)：Nix store 不是秘密儲存空間；本 repo 仍是 macOS standalone Home Manager，不改為 NixOS。
- [Git config](https://git-scm.com/docs/git-config)：repo-local／include 可分開個人與公司身分；不以全域作者環境變數覆蓋所有 repo。
