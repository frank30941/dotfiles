# 工具管理 Runbook

不要以 cleanup、autoremove、遞迴 chown、tap trust 或清除 Nix generations 當通用修復。
不執行私人 hooks 測 PATH，不將環境傾印或憑證入庫。

## 日常管理：優化閉環

依下列順序處理變更，分開確認提交、推送與套用權限。

1. **確認分工與範圍。** 先看 `git status` 與 [設計文件](tool-management-design.md)。nix-darwin 宣告 Homebrew 系統工具，mise 固定開發工具版本；不要重複安裝或順便升級。
2. **修改來源與必要的防護。** 只改本次需要的檔案；修正可重複發生的問題時，優先擴充既有檢查並補上正反案例測試。純文件修改不需新增測試或 hook。
3. **檢查並保存版本。** 設定變更執行 `bin/lint` 與相關測試。直接在 `main` 提交；依 repo 規範，提交前逐檔核對差異，以明確檔案清單暫存，不使用 `git add .`。既有 pre-commit hook 自動檢查提交內容，不另設人工核准關卡。Darwin 建置入口要求來源已提交且工作樹乾淨。
4. **依授權推送。** 本機提交與遠端推送分開；取得明確授權後才 `git push`。推送不會啟用設定。
5. **依變更類型套用。** 文件、`.editorconfig`、`.gitattributes` 與 pre-commit 配置不需 Nix activation。Darwin 與 mise 依 [操作指南](tool-management-guide.md) 處理。repo 直接被 shell 或 mise 引用的檔案可能在下次載入時生效，不能以「尚未 activation」判定未生效。
6. **驗證與保留回復方式。** 確認實際使用中的設定符合預期，再記錄結果；備份與診斷 log 留在 repo 外。若有失敗，停止並依本文件回復，不以升級或清理掩蓋問題。

## OpenSSL 3 版本驗證

Homebrew 清單以 `openssl@3` 指定主版本。執行 `/opt/homebrew/opt/openssl@3/bin/openssl version`，核對執行檔和函式庫的版本。清單不鎖定修補版本，其他 Mac 須各自核對。

## Homebrew 失敗

1. `bin/dotfiles-homebrew render` 核對名稱，`check` 查看錯誤。
2. 非零不一定是缺套件，也可能是權限或 tap 限制；唯讀 sandbox 的不可寫錯誤不代表 ownership 壞掉，應走正常核准流程。
3. 確認缺項與來源後才 apply；失敗停止，不加 force、不自動信任 tap。成功後重新 check。

## 工具版本不符

```sh
command -v mise uv uvx pnpm pnpx
mise current
```

區分專案 override、舊 wrapper、pin 與 shell cache。重新開啟 shell，依 [mise 指南](tools/mise-tools.md) 驗證；不手改 `/nix/store` 或生成連結。

## 回復

| 變更 | 處理 |
| --- | --- |
| 僅 Brew 宣告 | 逐檔 diff 還原，再 render/check；不使用 `git reset --hard` |
| 已安裝套件 | 先查依賴與使用者，再另議移除／降版；回復清單不回復版本，舊 bottle 不保證可取得 |
| mise | 依 mise 指南使用實際備份，不回復整個 HOME |
| Yaak 自行編譯 App | 關閉 Yaak，保留故障版本與目前資料，再依 [Yaak 指南](tools/yaak.md) 還原配對的舊 App／資料；Nix rollback 不處理此安裝 |
| 空間不足 | 停止新增安裝／建置，確認可用空間；此入口不清 cache，不繞過其他系統的容量防護 |

## Shell 診斷與驗證限制

先執行 `bin/dotfiles doctor` 查看版本宣告、指定工具的 metadata、入口與 PATH 遮蔽，結果限制見 [唯讀診斷](tool-management-guide.md#唯讀診斷)。它不測試 hooks、工具執行或連線。

修改受管邏輯後，日常受控測試入口見 [README](../README.md#日常驗證)。這些測試使用假路徑、假命令或攔截 `source`，保護的是受管邏輯，不證明外部 SDK、補全、企業 hooks 或 GUI／MCP 的實際功能。

需要診斷實際 mise／Starship 解析時，可在確認工具執行範圍後，個別執行以下命令。它不載入完整私人 `.zshrc`，但會執行實際 mise 與 Starship，不能當成不執行外部工具的替身測試：

```sh
zsh -fic 'source ~/.dotfiles/shell/mise-interactive.zsh; whence -p go node; starship module golang'
```

互動式 mise 要求解析到 `/opt/homebrew/bin/mise`；被其他可執行檔遮蔽時會停止並提示。不要以移除檢查、清 cache、更新工具或直接載入整份 `.zshrc` 掩蓋原因。`shell/completion.zsh` 管理 `compinit` 與 Google Cloud 補全。先由 `shell/zshrc` 設定並檢查 `fpath`，再從 Homebrew 的 SDK 目錄載入補全一次。

## 終端外觀設定與回復

`~/.config/starship.toml` 連結至 `~/.dotfiles/config/starship/starship.toml`。只管理 TOML 設定；`~/.zsh/starship.zsh`、初始化入口與載入順序不變，不需 Darwin activation。

Starship 的 `command_timeout` 由 TOML 設定。回復樣式時核對 Git 中的前版，遷移前的外部檔案另依私人備份還原。

Ghostty 新機確認目標不存在後，將 `~/.config/ghostty/config.ghostty` 連到 repo 的 `config/ghostty/config.ghostty`。用 `ghostty +validate-config` 驗證；已開啟的 Ghostty 可按 ⌘⇧, 重新載入。回復時只移除仍指向該來源的連結，不覆蓋其他設定，也不用切換 Darwin generation。

## Shell 遷移與回復

Shell 模組可逐檔比對 Git 差異。外部啟動檔與私人環境不受 Git 管理，shell-only 變更不切換 Darwin generation。

### 外部備份索引

變更 `.zshenv`、`.zprofile` 或 `.zshrc` 前，將原檔和索引存放在 repo 外。依來源檔、載入區塊與變更批次記錄備份位置、權限和連結目標。缺少對應備份時先停止，不依檔名猜測。

### 回復指定區塊

1. 確認目標與目前狀態，將目前檔案備份至 repo 外並限制權限。不要把私人內容貼進對話、診斷 log 或 Git。
2. 從對應備份取出原區塊，在目前的 source 位置還原，保留其他修改。只有確認備份之後沒有其他修改，才可還原整份檔案。
3. 若一併回復共用基礎 env，還需在 repo 的 `shell/zshenv` 核對 `EDITOR` 和 `KUBE_EDITOR` 的宣告；`.zshrc` 備份不包含這項變更。
4. 做語法與相關受控驗證，再確認回復結果。需要時逐檔回復 Git 來源；不要先刪除仍被 HOME 啟動檔引用的模組，也不要載入完整私人 `.zshrc` 測試。
5. 私人檔案與備份不自動刪除；保留或清除須另行確認。私人目錄維持 `700`、新分出的檔案與備份維持 `600`。

以上不改工具安裝、不還原整個 HOME、不執行 Nix activation。實際私人與外部模組內容未因入口納管而完成稽核，不應假設備份或 `.zshrc` 已無秘密。

## Yaak 建置或啟動失敗

建置失敗時保留目前 `/Applications/Yaak.app`，從 repo 外的建置紀錄確認失敗階段；不要以改裝 Homebrew cask、更新全域工具或停用 TLS 驗證處理。若下載遇到信任憑證問題，可使用系統信任憑證；仍失敗則先診斷來源與信任鏈。

安裝後若啟動失敗，先停止 Yaak 及其子程序，再依備份中的 `RECOVERY.txt` 處理。新版可能已遷移資料庫，不能只換回舊 App；還原資料前先另存目前資料，避免遺失更新後的修改。簽章檢查通過不等於 macOS 已允許執行；遇到系統或 GUI 拒絕時，不繞過限制。完整流程見 [Yaak 自行編譯](tools/yaak.md)。

## Yaak 環境或 Cookie 狀態異常

先確認目前工作區、具名環境與 Cookie 容器。合併後的共同預設環境刻意留空；選擇環境不會自動選擇同名 Cookie 容器。若請求變數無法解析，先檢查是否選到空白共同預設環境或仍缺少變數的模板，不修改憑證或逕自發送測試請求。

清理後再次出現空的 `Default` Cookie 容器，可能是 Yaak v2026.9.1 開啟無容器工作區時自動建立的結果。工作階段 Cookie 沒有固定到期時間，也不代表登入仍有效；只有確認到期的項目才列入過期清理。操作原則與驗收方式見 [Yaak 資料管理](tools/yaak-data.md)。

核對指紋無法還原資料。若懷疑資料遺失，先停止寫入，確認可用的配對備份及其時間，避免反覆匯入。

## 還原舊 nix-darwin 封存

若有舊封存，依私人索引確認來源與目的地，核對檔案、權限、`.git` 及未提交變更。目的地已存在或為符號連結時停止。取得授權後還原到空缺位置，再比對清單與 Git 狀態。還原檔案不切換管理入口，勿執行 `darwin-rebuild`。

## 新 Mac 的 Darwin 建置與磁碟盤點

磁碟盤點保留最近兩筆彙總，內容只有時間、容量、目錄類別及讀取狀態。排程時間、報告位置、成功查詢與停用方式見 [本機排程查驗與停用](reference/local-schedules.md)。

1. 從已提交的乾淨 checkout 執行[磁碟盤點測試](../README.md#日常驗證)，依指南[求值與建置](tool-management-guide.md#darwin-求值與建置)並[審閱產物](tool-management-guide.md#首次啟用審閱範圍)。
2. 另核對 `user/Library/LaunchAgents/org.nixos.dotfiles-disk-watch.plist`，有舊產物時比較差異。activation 可能更新 HOME 下的同名 plist，若已存在，先備份並記錄 GUI domain 的註冊狀態。
3. 依指南[備份、取得授權並啟用已審閱產物](tool-management-guide.md#備份實際套用與驗收)。登入主使用者後以 `bin/dotfiles doctor` 核對 generation、生成及部署的 plist、GUI 註冊來源與 HOME 載入器。等排程自然執行後，以報告時間確認盤點成功。
4. 依[下節回復](#nix-darwin-第一期回復)。切回沒有盤點宣告的 generation 時，Darwin 會移除它管理的 user plist。原先手動安裝的同名服務須另依第 2 步備份還原已審閱的 plist 與註冊狀態。

## nix-darwin 第一期回復

未執行 activation 時，只須回復本次來源變更，無須系統 rollback 或刪除 Nix store。`bin/dotfiles-homebrew` 仍可用。

已啟用時，先取得回復授權。Darwin generation 只回復該版本宣告的設定，Homebrew 套件版本、App 資料及盤點報告須另行處理。

- **有可用的上一代**時，核對 generation 編號與 store 路徑，將 `previous_generation` 設為該編號，再以管理員權限執行 `darwin-rebuild --switch-generation "$previous_generation"`。
- **沒有可用的上一代**時，依[首次啟用審閱範圍](tool-management-guide.md#首次啟用審閱範圍)和私人備份逐項比對，僅處理確認由此次啟用建立或修改的項目。缺少啟用前紀錄時不要推定原始狀態。

依外部備份回復時，先停止本次建立的 `org.nixos.activate-system` 服務，再核對 profile／連結確實指向本次產物，依紀錄移除本次新建的入口並還原 `synthetic.conf`。新建的 apps／fonts 管理目錄只在確認沒有後續使用者資料時處理。這是回復順序，尚不是已驗證的自動回復程式；不得直接執行 `darwin-uninstaller`、遞迴刪除系統目錄或手改 store。

PAM、舊 builder、hosts 與 SSH 相關條件若和備份時不同，停止並重新審閱。

## Node 安全更新與回復

全域 Node 僅在 `config/mise/development-tools.toml` 宣告。`bin/mise-cli/` 下的 Node、npm、npx 轉交 mise shims，依工作目錄選版。
保留 `NODE_OPTIONS=--use-system-ca`、pnpm 的 npm backend 與既有 PATH 順序，不執行 `corepack enable pnpm`。

更新 Node 時，同步調整 [Corepack 保留清單](../config/mise/retained-cli.toml)的 `current_corepack.node_version` 和 [GitNexus 執行環境](../lib/gitnexus/runtime.py)的 `NODE_VERSION`。手動與排程更新都將該版 Node 放在 `PATH` 首位。更新 GitNexus 時，另核對 `GITNEXUS_VERSION` 與全域 `npm:gitnexus` 宣告。

安裝須使用空白 mise 設定、乾淨環境與明確版本，停用 hooks、預設 npm 套件及原始碼編譯，啟用 Node SHA-256 與簽章驗證；不得裸跑 `mise install` 或批次 upgrade。
安裝前後比對 shims，確認其他工具入口未變。

### 受控驗證

- 從 repo 根目錄執行 `python3 -IB tests/mise/mise-tools.py --repo`，離線比對全域 Node、GitNexus 宣告與更新程式的固定版本，並核對 Corepack 清單記錄的 Node 版本。
- 執行 `.venv/bin/python -IB -m pytest tests/gitnexus/test_local_settings.py -k test_gitnexus_entries_share_checkout_and_lock`，在隔離的 HOME 核對手動與排程入口的 GitNexus 執行檔、完整 `PATH` 與環境變數限制。測試不啟動更新工作，也不驗證 Node 是否已安裝。
- `tests/shell/test_late_shell_path.py` 使用暫存 HOME、乾淨環境與替身 mise／SDK，驗證啟動與後段 PATH、prompt／切換目錄回呼及補全順序。
- 日常工具位置與宣告比較使用 doctor；修改 PATH 後另跑 `tests/shell/shell-path.zsh`，驗證 login 排序、去重與虛擬環境前綴。受控測試使用乾淨環境，doctor 則觀察繼承的 PATH。
- 新 Node 以絕對路徑確認版本、執行簡單 JavaScript，並驗證 `--use-system-ca`；npm／pnpm 版本檢查使用暫存 HOME 與空白設定，不下載套件。
- mise 選版使用暫存專案，停用 hooks、env 與自動安裝，只比對全域及專案指定的 Node 路徑；不讀業務專案。
- 不原樣執行 `tests/mise/mise-shells.py` 作為無 hooks 驗證：它會執行真實 mise activation，部分模式載入 HOME 啟動檔。

專案 override 設定保持原樣，受管 PATH 不再以固定 Node 安裝路徑遮蔽它。呼叫端明確提供的前綴與 `.local/bin` 仍有較高優先順序。
舊 terminal 繼承的 PATH 也可能把舊 Node 當成呼叫端前綴保留。切換後以新環境確認 `node` 路徑，不靠重新 source 完整私人 `.zshrc` 驗證。

### Node 回復步驟

1. 保留後續修改，區分 Node 相容性與單一 CLI 問題。先確認舊版本和備份是否可用。
2. 若確須回復 Node，先審閱固定版本來源與安全風險，再使用隔離設定重新安裝指定版本；不要直接執行全域 install 或 upgrade。
3. 將全域 Node 宣告、`current_corepack.node_version` 和 `NODE_VERSION` 一併改回目標版本。重跑[受控驗證](#受控驗證)中的 `--repo` 與 GitNexus 測試，核對轉接入口及現行文件。CLI 仍由各自的 mise 宣告管理，勿重新建立舊全域 npm 混合目錄。
4. 單一 CLI 有問題時保留其他入口，先核對該工具固定版本、原生依賴與 Node ABI。
5. 從乾淨環境跑 doctor、PATH、mise 選版測試。不需要 Darwin rollback，不修改專案 override，也不執行 `corepack enable pnpm`。若回到舊 Node，安全更新仍未完成。

## 去重副本清理後的回復限制

Git 與 Nix 無法還原已移除的 mise 安裝或 npm 副本。缺少備份時，須另行審閱來源、版本與依賴，取得授權後才能重建。

## mise 指定副本回復

1. 從私人索引核對版本、backend、安裝目錄與備份 manifest。短名與完整名稱的安裝不可互換。確認目標版本不存在、metadata 未有後續變更，只還原指定安裝與經審閱的 backend metadata，依 manifest 驗收。勿覆蓋整個 pnpm、Markdown 或 npm 安裝根目錄。
2. 使用隔離 HOME、明確的全域工具設定與原有 `CARGO_HOME`，避免漏掉 Rust 入口。停用網路、hooks、env 與自動安裝。`MISE_NO_HOOKS=1` 不會停用 vfox 的路徑查詢 hook，須另設 `MISE_DISABLE_TOOLS=yarn` 排除該外掛，不能只靠 `MISE_SAFE=1`。
3. 執行 `mise reshim` 重建 shims，版本別名另由管理器處理，不手改生成連結。核對 Corepack 的 Yarn 入口、原有 shims、實際命令來源與宣告版本，用合成專案驗證精確選版與正反案例。

## mise yq 副本回復

prek 日常安裝見 [yq 的全域來源](tools/mise-tools.md#yq-的全域來源)。如需[回復指定副本](#mise-指定副本回復)，在合成專案指定精確版本，以 `mise which yq` 核對路徑。回到專案外確認 Homebrew 入口與其他工具未變。

## 舊工具版本與 Node 內 CLI 回復

- **整版回復**時，先核對命令來源，尤其是僅由特定版本提供的命令。依[指定副本回復](#mise-指定副本回復)還原對應版本並重建入口。
- **Node 內單一 CLI 回復：** 只還原該套件的完整目錄與內含依賴，不整棵覆蓋 Node 前綴，避免改動其他套件。以對應 Node 與內附 npm 的絕對路徑、明確的 `--prefix`，使用 `npm rebuild --global --ignore-scripts --bin-links --offline --no-audit --no-fund <套件名稱>` 重建入口。使用分開的空白 user/global npm 設定檔與暫存 cache；保留原生元件，不放行重新編譯或安裝腳本。
- **驗收：** 核對還原內容、保留版本與入口，使用合成專案驗證精確選版。一般命令可能退回 Homebrew，私人專案也可能有不同 Node ABI 需求；備份可回復檔案，不代表所有舊流程已驗收。不要以全域 upgrade、cleanup 或修改專案 pin 代替回復。

## Minikube 本機叢集

vfkit 由 Nix 宣告給 Homebrew；Minikube 與 kubectl 由 mise 選版。
叢集使用 `vfkit`、`nat` 和 `containerd`，不依賴 Colima。
下列範例使用獨立 kubeconfig，執行前先確認 profile、context、資源與版本符合目標環境。

```sh
export KUBECONFIG="$HOME/.kube/minikube-local"
minikube start -p minikube --driver=vfkit --network=nat \
  --container-runtime=containerd --kubernetes-version=v1.37.2 \
  --cpus=2 --memory=6144
kubectl --context minikube get nodes -o wide
```

先確認節點 Ready 且容器執行環境為 `containerd://`，再執行本機專案任務。
本機映像用 `minikube image load` 或 registry，不使用 `minikube docker-env`。
不使用時執行 `minikube stop -p minikube`。
