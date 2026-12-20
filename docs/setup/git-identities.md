# Git 身分管理

每個 repo 選用一個 dotfiles 入口。入口只引用本機私人檔案，Git 仍會把有效姓名與信箱寫入提交。本 repo 的作者與提交者須使用[公開身分](#dotfiles-公開提交)及 GitHub noreply 信箱。SSH 或 HTTPS 的登入帳號不決定提交署名。

| 用途 | 既有入口 | 私人設定 |
| --- | --- | --- |
| 公開提交 | [public.conf](../../config/git/public.conf) | `~/.config/dotfiles/git-public.conf` |
| 個人 | [personal.conf](../../config/git/personal.conf) | `~/.config/dotfiles/git-personal.conf` |
| 公司 | [work.conf](../../config/git/work.conf) | `~/.config/dotfiles/git-work.conf` |

## 新機設定

在 repo 外建立 `~/.config/dotfiles/`（`0700`）。只建立缺少的身分檔（`0600`），由目前使用者持有。每份檔案使用下列格式，將範例換成對應的姓名與信箱。勿把私人檔案加入 Git 或 Nix store。

```ini
[user]
    name = Example User
    email = user@example.invalid
```

## Dotfiles 公開提交

在 `git-public.conf` 的 `[user]` 設定公開名稱與 GitHub 帳號提供的 [noreply 信箱](https://docs.github.com/en/account-and-profile/reference/email-addresses-reference)。實際值留在 repo 外。從 dotfiles 根目錄檢查既有身分來源，確認未設定此入口後執行一次。

```sh
git config --local --add include.path "$HOME/.dotfiles/config/git/public.conf"
```

此設定適用於同一 repo 及其 linked worktrees。公開入口先清空繼承的 `user.name` 和 `user.email`，再載入本機檔案。不要再以 `-c include.path=...` 載入個人身分。其他覆寫仍可能生效，提交前依下方方式核對作者與提交者。[提交前檢查](../supply-chain-security.md#提交前檢查)會核對實際身分與本機公開身分檔。移除入口後，必須恢復公開設定才能通過此 repo 的檢查。若要停用，只移除對應入口。

```sh
git config --local --fixed-value --unset-all include.path "$HOME/.dotfiles/config/git/public.conf"
```

## 新 repo

先檢查既有 `include.path`、`user.name` 與 `user.email` 的來源及順序。未設定身分時，在目標 repo 執行其中一個命令，保留其他 include。

- 個人用 `git config --local --add include.path "$HOME/.dotfiles/config/git/personal.conf"`。
- 公司用 `git config --local --add include.path "$HOME/.dotfiles/config/git/work.conf"`。

## 舊 repo

若 Git 或 SSH 仍引用 `~/.dotfiles/git/` 下的公開範本，請將路徑改為 `~/.dotfiles/config/git/`，保留檔名與載入順序。修改前後核對作者、提交者與 SSH 路由。其他自行建立的本機連結不隨 repo 移轉。移機時逐一核對既有 include，確認目標仍存在。若本機有 `~/.config/git/identity-existing.conf`，保留精確的 gitdir 與 linked worktree 對應，移動 repo 後重新核對。不要依父目錄或 remote 猜測身分。

三個入口都設有 `user.useConfigOnly = true`，避免缺檔時自動推測身分。Git 會略過不存在的 include，其他已設定的身分仍可能生效。未選用入口的 repo 依原有設定運作。

## SSH 身分

[SSH 入口](../../config/git/ssh-github.conf)只載入 `~/.config/dotfiles/ssh-git.conf`（`0600`）。實際 Host alias、HostName、User、IdentityFile 與 IdentitiesOnly 留在私人檔案，金鑰仍由 SSH 管理。Git 提交身分和 SSH 連線身分分開驗證。

既有 SSH 設定若已直接載入私人檔案，保留原路由，勿重複載入同一主機的設定。新機先依[移轉指南](macos-migration.md#取得-dotfiles)取得 repo。若要改用 dotfiles 入口，在原本的全域位置將私人檔案的 Include 換成 `Include ~/.dotfiles/config/git/ssh-github.conf`，保留其他規則與順序。

以 `ssh -G -F ~/.dotfiles/config/git/ssh-github.conf <alias>` 檢查入口，再用 `ssh -G <alias>` 核對實際路由。比對主機、使用者、所有金鑰路徑及 IdentitiesOnly。缺少 Include 時 SSH 仍可能使用預設值，勿只看退出碼。輸出含私人路徑，勿貼入報告。

## 管理與驗證

在目標 repo 用 `git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT` 私下核對結果。若不符，先查檔案、include 順序及覆寫來源，勿直接清除設定或將輸出貼入報告。

從 dotfiles 根目錄執行 `python3 -B tests/git/git-identities.py`，以暫存 HOME 和合成身分驗證路由。測試不連線，也不讀取正式身分。
