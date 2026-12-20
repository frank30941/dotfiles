# 本機排程查驗與停用

## 磁碟盤點

1. 查 [Darwin 模組](../../nix/modules/darwin/disk-watch.nix) 的 `StartCalendarInterval`，依目標機器的時區判讀。這項工作只寫入彙總報告，不清理磁碟。
2. 用 `bin/dotfiles doctor` 核對宣告與 GUI 註冊。需要最近退出狀態時，在登入使用者的工作階段執行 `launchctl print gui/$(id -u)/org.nixos.dotfiles-disk-watch`，勿公開完整輸出。
3. 查 `~/Library/Application Support/dotfiles/disk-watch/report.json` 最後一筆的 `started_utc` 和各項狀態。確認時間符合預期，部分結果或過期報告不能當作本期成功。

取得停用授權後，對同一服務目標執行 `launchctl disable`，已註冊時再用 `launchctl bootout` 卸載。Darwin 重新啟用後再次核對。建置、移交與回復見 [Runbook](../tool-management-runbook.md#新-mac-的-darwin-建置與磁碟盤點)。

## 外部排程

若另有報告判讀或索引工作，在各自的排程管理介面核對觸發條件、時區、執行端與最近成功紀錄。比對來源報告時間或索引結果，避免誤用舊資料。停用時只關閉對應觸發器，另行確認執行端狀態。唯讀查驗不試跑、不重啟工作。
