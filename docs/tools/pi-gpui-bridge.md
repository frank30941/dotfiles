# Pi GPUI Bridge

[通用程式](../../bin/pi_gpui_bridge/bridge.py) 以本機 Unix Socket 連接命令列與 Pi GPUI 的外掛協定。
[部署工具](../../bin/pi_gpui_bridge/deploy.py) 只複製指定檔案，獨立於 Home Manager。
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
.venv/bin/python -IB -m pytest -q tests/test_pi_bridge.py
python3 -IB bin/pi_gpui_bridge/deploy.py
```

核對目標為 `~/Library/Application Support/pi-gpui/plugins/<id>/`。
若有同名外掛，先確認來源和內容。預演顯示異動檔名與計畫雜湊。取得授權後才代入該雜湊。

```sh
python3 -IB bin/pi_gpui_bridge/deploy.py --apply PREVIEW_HASH
python3 -IB bin/pi_gpui_bridge/deploy.py
```

部署前會在私有來源旁的 snapshot 子目錄保存原檔及雜湊。預演後內容改變會拒絕套用。
部署不清除未列入的檔案，不複製 Socket，也不會自動重開應用程式。
確認再次預演顯示 `Up to date`，等待所有工作階段閒置，再正常重開 Pi GPUI。

## 連線與回復

在已安裝的外掛目錄執行 `python3 -IB bridge.py status`。
只列出工作目錄相符的前 32 個編號範圍內的工作階段，重開後編號可能改變。
`new` 開啟工作階段，`test ID` 執行固定測試，`model ID` 切換模型，`ACTION ID MESSAGE` 委派已允許的任務。
執行前確認工作階段閒置。逾時後先確認狀態，不要直接重送。

保留原先的私有來源和檔案清單。回復時在 dotfiles 根目錄使用套用時印出的快照名稱，先預演，再用該次回復計畫的雜湊套用。

```sh
python3 -IB bin/pi_gpui_bridge/deploy.py --rollback SNAPSHOT
python3 -IB bin/pi_gpui_bridge/deploy.py --rollback SNAPSHOT --apply PREVIEW_HASH
```

回復會還原原檔及移除該次新增的檔案。若已安裝檔案或快照不符，先查明原因。重開 Pi GPUI 後才會載入還原版本。
