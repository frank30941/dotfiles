# Pi GPUI Bridge

[通用程式](../../integrations/pi-gpui-bridge/bridge.py) 以本機 Unix Socket 連接命令列與 Pi GPUI 的外掛協定。
[部署工具](../../integrations/pi-gpui-bridge/deploy.py) 只複製指定檔案，獨立於 Home Manager。
修改來源後須重新預演和套用。新機還需要從私有範圍還原下列來源。

## 私有來源

使用 `~/.config/dotfiles-local-tools/pi-gpui-bridge/`，由目前使用者擁有。
從 `dotfiles-local-tools` 開始的目錄權限為 `0700`，檔案為 `0600`，使用一般檔案，不放憑證。

| 相對路徑 | 內容 |
| --- | --- |
| `files/plugin.json` | Pi GPUI manifest。指定唯一 id、protocol 1、startup、sessions 權限。run 陣列依序放 Python 3.11 以上的絕對路徑、`-I`、`-B`、`bridge.py` |
| `files/settings.json` | `workspace` 絕對路徑、`command` 固定測試指令、`provider`、`model` 字串及 `prompts` 允許的動作名稱陣列 |
| `files/tasks.py` | 受信任的本機程式，實作 `receive(record)` 和非同步 `run(rpc, sid, request, work)`。自行限制任務、核對分支和管理事件訂閱 |
| `extras.json` | 明列要從 files 複製的其他 Python 或 Markdown 檔名，無附加檔案時填 `[]` |

部署時會檢查檔案權限與 Python 語法。請逐一審閱私有來源，尤其是可執行的任務程式與固定指令。
同一 macOS 帳號的程序都能使用這個 Socket。授權外部模型前先確認會送出的資料。

## 預演與套用

在 dotfiles 根目錄操作。先執行離線測試與唯讀預演。

```sh
.venv/bin/python -IB -m pytest -q tests/integrations/test_pi_bridge.py
python3 -IB integrations/pi-gpui-bridge/deploy.py
```

核對目標為 `~/Library/Application Support/pi-gpui/plugins/<id>/`。
若有同名外掛，先確認來源和內容。預演顯示異動檔名與計畫雜湊。取得授權後才代入該雜湊。

```sh
python3 -IB integrations/pi-gpui-bridge/deploy.py --apply PREVIEW_HASH
python3 -IB integrations/pi-gpui-bridge/deploy.py
```

部署前會在私有來源旁的 snapshot 子目錄保存原檔及雜湊。預演後內容改變會拒絕套用。
部署不清除未列入的檔案，不複製 Socket，也不會自動重開應用程式。
確認再次預演顯示 `Up to date`，等待所有工作階段閒置，再正常重開 Pi GPUI。

## 隔離測試

在 repo 根目錄執行 `.venv/bin/python -IB -m pytest tests/integrations/test_pi_bridge.py`。合成 RPC 驗證 `status` 只呼叫 `sessions.get`，回傳指定工作區的編號、狀態、執行及啟用旗標與模型欄位。測試不連線到現有工作階段。

執行 `node --test tests/integrations/pi_gui_*_test.mjs` 驗證合成 MCP 通訊、載入順序與失敗案例。這組測試可在 CI 執行，不需要 GUI、模型或私人設定。[技能載入測試](agent-config.md#技能漸進式載入測試)另驗證 Pi CLI 和 Codex。

## 真實 GUI 驗收

[測試入口](../../tests/integrations/pi_gui.mjs)在 Apple silicon Mac 使用 [Pi GPUI 0.2.36](https://github.com/bytesbay/pi-gpui/releases/tag/v0.2.36)、mise 的 Pi 1.10.0、Node 24.24.0 和 Homebrew Python。需要桌面工作階段、`sandbox-exec` 與本機回送連線權限。測試會開啟兩次獨立視窗，請勿在測試視窗輸入資料。無法隔離時停止，保留 `unknown`。

從 repo 根目錄執行。以下範例把已安裝的同版 App 複製到新建的暫存目錄。若使用官方發行檔，先核對該版 arm64 zip 的 SHA-256，再解壓至獨立暫存目錄。測試只接受 `/private/tmp/` 下的完整 App，會驗證簽章、發行者、識別碼、執行檔 SHA-256 和版本。更新版本須先重新審閱啟動、外掛和更新行為。

```sh
(
  set -e
  node tests/integrations/pi_gui.mjs --guard
  release=$(mktemp -d /private/tmp/pi-release-XXXXXX)
  app="$release/Pi GPUI.app"
  ditto "/Applications/Pi GPUI.app" "$app"
  node tests/integrations/pi_gui.mjs "$app" deferred
  node tests/integrations/pi_gui.mjs "$app" direct
)
```

每次執行都建立獨立的 HOME、工作區、Pi 設定、外掛和 MCP 服務。測試結束時關閉該次程序群組並移除測試設定，保留呼叫端提供的 App。若只要測試隔離邊界，單獨執行 `node tests/integrations/pi_gui.mjs --guard`。

- [沙箱規則](../../tests/integrations/pi_gui.sb)限制寫入測試目錄與 `/dev/null`，阻擋讀取原 HOME 的檔案內容，僅放行指定 Pi 與 Node 安裝目錄。網路只放行本機模型連接埠。[啟動前檢查](../../tests/integrations/pi_gui_guard.mjs)驗證指定連線可用，另一個回送埠與範圍外的合成檔案均受阻。
- [測試外掛](../../tests/integrations/pi_gui_plugin.mjs)依[工作階段協定](https://github.com/bytesbay/pi-gpui/blob/v0.2.36/docs/PLUGINS.md#sessions)建立新工作階段，只操作回傳的編號和指定工作區。收到 `agent_settled` 才送下一個提示。測試不連線到已部署的 Bridge。
- [模型請求檢查](../../tests/integrations/pi_gui_checks.mjs)比對兩份完整指令、實際 Pi 擴充傳入的合成摘要、技能與工具結果。模型替身指定讀取步驟，只輸出計數、大小和合成事件。這項測試涵蓋 GUI 到模型的資料流，無法判斷模型自主選擇、視覺呈現或正式服務的保存行為。

### 判讀結果

| 資料首次出現的請求序號 | `deferred` | `direct` |
| --- | ---: | ---: |
| 共用與專案指令、五欄摘要、技能入口 | 1 | 1 |
| 指定技能正文 | 2 | 2 |
| 對應讀取結果中的指南 | 3 | 3 |
| MCP 的 `find` 與 `read` 定義 | 4 | 1 |
| 搜尋結果中的偏好 URI | 5 | 4 |
| 明確讀取後的合成偏好 | 6 | 5 |

`deferred` 透過 `tool_search` 延後宣告工具。兩種模式都允許背景初始化及列出目錄，實際時間可能不同。只有 `find` 能觸發合成搜尋，`read` 才回傳偏好。若連線本身也需要授權，先停用該服務，不能只靠 `deferred`。

[Context Budget](../agent-governance.md#context-budget)計入公開指令、摘要預留與合成技能標頭。測試另列完整 HTTP 請求本文的位元組數，包含工具結構與協定欄位。工具很少時，`tool_search` 本身可能比直接宣告工具更大。兩項數字皆無法換算實際 token 用量。

## 連線與回復

在已安裝的外掛目錄執行 `python3 -IB bridge.py status`。
只列出工作目錄相符的前 32 個編號範圍內的工作階段，重開後編號可能改變。
`new` 開啟工作階段，`test ID` 執行固定測試，`model ID` 切換模型，`ACTION ID MESSAGE` 委派已允許的任務。
執行前確認工作階段閒置。逾時後先確認狀態，不要直接重送。

保留原先的私有來源和檔案清單。回復時在 dotfiles 根目錄使用套用時印出的快照名稱，先預演，再用該次回復計畫的雜湊套用。

```sh
python3 -IB integrations/pi-gpui-bridge/deploy.py --rollback SNAPSHOT
python3 -IB integrations/pi-gpui-bridge/deploy.py --rollback SNAPSHOT --apply PREVIEW_HASH
```

回復會還原原檔及移除該次新增的檔案。若已安裝檔案或快照不符，先查明原因。重開 Pi GPUI 後才會載入還原版本。
