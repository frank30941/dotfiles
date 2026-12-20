# Skills Manager CLI

CLI 依本 repo「Nix 為主」的原則管理。`nix/skills-manager-cli.nix` 固定官方 v1.46.0 macOS arm64 binary、來源與 SHA-256；`dontFixup` 保留原始程式碼簽章。GUI、skill 內容、資料庫與憑證均不放進 Nix store。

此套件透過 flake 的 `packages.aarch64-darwin.skills-manager-cli` 匯出，不加入 Home Manager 的 `home.packages`。它使用獨立 profile `~/.local/state/nix/profiles/skills-manager-cli`，由一般 symlink `~/.local/bin/skills-manager-cli` 指向 profile 內的命令；沿用既有 PATH。這個新連結不由 Home Manager 管理，不修改既有生成連結。

## 配套版本與相容性

1.46.0 使用 schema 10，1.43.3 使用 schema 9。遷移後勿讓舊 CLI 或 App 開啟新版資料庫。依[官方發行說明](https://github.com/xingkongliang/skills-manager/releases/tag/v1.46.0)，新版已更換 Apple 開發者帳號，首次存取鑰匙圈時可能需要重新授權。即使只執行 `skills list`，初始化仍可能遷移資料庫。回復時須一併還原相容的 App、CLI、資料庫與 metadata。

先用隔離 HOME、一致性 SQLite 備份和完整技能副本驗證獨立 CLI 與 App 內附 CLI。比對 schema、`integrity_check`、`foreign_key_check`、技能內容、部署紀錄與連結，另核對 App 版本、Developer ID 簽章與 Apple 公證。GUI 互動需獨立驗證。

`--version` 與 `--help` 在初始化前結束。做升級測試時，請使用真正隔離的 HOME 並複製資料；`--skills-root` 會另外建立 external 狀態，不代表它直接使用技能目錄旁的資料庫。

新版 GUI 第一次啟動會發布配套 CLI 到 `~/.skills-manager/bin`。需要遵循官方 `manage-skills` 流程的 agent 應先解析該 bridge，驗證 `.version` 與 binary 完整；若 bridge 不完整應停止，不自行 fallback。現有 PATH 上的獨立 Nix CLI 仍保留，更新時須維持版本相容。

## 預設本機技能庫

私有技能用 Skills Manager 預設本機技能庫管理。使用 CLI 時省略 `--skills-root`，先確認預設庫位置在公開 repo 之外。技能名稱、內容、註冊資料與專案專用指令都留在本機，不寫入公開清單、共用指令、文件或測試。憑證不得放進任何技能庫。

私有技能維持 Agent 專屬入口。公開技能可選用[共用入口](agent-config.md#遷移至共用入口)，只在外部庫註冊 `public-shared`。其他支援 `~/.agents/skills/` 的工具也可能載入這些技能。請使用不同的技能名稱，先用 `skills deploy <名稱> --agent codex --agent pi --dry-run` 核對目標，遇到同名入口時先查明來源，不覆寫。獲准部署後，用 `skills status <名稱>` 核對兩個入口。換機時分開還原預設庫與公開技能，單靠 dotfiles 無法還原私有技能。

## dotfiles 外部技能庫

加入[公開部署清單](../../agent-config/local-skills.txt)前，逐檔審閱技能正文、參考資料、腳本及註冊資料。確認檔名、範例與連結都能公開。清單同時用於部署和[公開技能檢查](../supply-chain-security.md#提交前檢查)。Git 仍可暫存清單外的檔案，提交前要逐檔確認。提交與推送前依 [PII 管理指南](../pii-management.md#提交前)核對，私有識別字依[本機規則](../privacy-design.md#私人識別字與例外)管理。

[部署流程](agent-config.md#檢查套用與回復)固定指定 `--skills-root "$HOME/.dotfiles/agent-config/skills"`。CLI 依技能庫路徑分開保存 `~/.skills-manager/external/` 下的狀態。日常編輯只改技能來源，不需要反覆匯入。不要對這個目錄執行預設庫搬移、整批更新或 Git 備份命令。

新技能首次註冊時，先在隔離 HOME 的空白外部技能庫執行 `skills install --local <來源目錄>`。核對匯入結果後，保留技能目錄、CLI 產生的 `.skills-manager/schema.json` 和 `.skills-manager/skills/<id>.json`。每個技能保留原有 ID。確認來源類型為 local，沒有私人路徑或憑證，再將名稱加入清單。單獨複製技能目錄不會註冊，使用同一路徑作為來源和目的地也會失敗。不要納入資料庫、快取或本機預設組合。

## 技能內容更新界線

更新 CLI 時不要連帶執行 `skills update --all` 或同步。依[供應鏈規則](../supply-chain-security.md)逐項確認上游、revision、本機修改與部署目的地。來源缺失或指回中央副本時，保留未知。CLI 雜湊不涵蓋技能、GUI bridge 或資料庫。

1.43.3 更正 Antigravity 部署路徑，同步前先評估既有部署是否會遷移。

## 建置與選擇性啟用

先備份將修改的檔案、現有命令連結與 profile 狀態；若要驗證資料，先建立一致性 SQLite 備份與 skill 副本，備份放在 repo 外。逐檔審閱並完成經授權的本機 Git 提交後，先通過共用來源預檢，再預覽此獨立套件的建置範圍。預檢要求乾淨工作樹及來源白名單，但不建置或啟用 Home Manager：

```sh
~/.dotfiles/bin/dotfiles preflight && \
nix build 'path:'"$HOME"'/.dotfiles/nix#skills-manager-cli' --dry-run --no-update-lock-file --no-write-lock-file --no-link
```

確認只涵蓋此 CLI 及必要建置相依後，移除 `--dry-run` 並加上 `--print-out-paths` 建置。檢查產物的 SHA-256 與 Developer ID 簽章，勿重簽或移除 quarantine。若受限 sandbox 的驗證同時讓 Apple 系統工具失敗，經核准在正常系統環境重做只讀驗證。

首次將已驗證的 store 產物安裝至獨立 profile：

```sh
nix profile install --profile "$HOME/.local/state/nix/profiles/skills-manager-cli" /nix/store/<verified-cli-output>
```

首次啟用時確認 `~/.local/bin/skills-manager-cli` 不存在，才建立指向該 profile 下 `bin/skills-manager-cli` 的 symlink；若已有命令，先確認原管理來源，不覆寫。這些步驟不執行 `bin/dotfiles activate`，不切換 Home Manager、不更新 `flake.lock`、不建立 Git 遠端同步。

## 回復與更新

首次安裝前兩個位置皆不存在時，可先移除本次建立且目標吻合的命令 symlink，再用 `nix profile remove --profile ~/.local/state/nix/profiles/skills-manager-cli <entry-name>` 移除該 profile 的 CLI 項目。既有安裝更新前須記錄確切 generation；remove／install 可能產生中間空 profile，因此回復到記錄的原 generation，不能盲目只退一代；勿執行 Home Manager rollback 或整批清除 Nix profiles。來源檔另以本機 Git 還原，資料庫與 skills 使用獨立備份處理。

後續更新先檢查官方 release、checksum、簽章及資料庫相容性，經當次授權後才建置與啟用；不自動改版或同步 skills。更新前須正常停止舊 App、建立最後一致性資料備份，保留舊 App、原 Nix generation 和來源差異。不要只降級執行檔；需還原與舊版相容的資料庫。實際備份與逐步回復說明存放於 repo 外，不提交備份或診斷產物。

來源：[官方 v1.46.0 release](https://github.com/xingkongliang/skills-manager/releases/tag/v1.46.0)、[新版資料庫遷移](https://github.com/xingkongliang/skills-manager/blob/v1.46.0/src-tauri/src/core/migrations.rs)、[舊 GUI 版本檢查](https://github.com/xingkongliang/skills-manager/blob/v1.34.2/src-tauri/src/core/migrations.rs)。
