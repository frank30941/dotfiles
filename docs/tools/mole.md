# Mole 磁碟盤點

Mole 是 macOS 系統工具，由 nix-darwin 的 Homebrew 清單宣告。只安裝 CLI，不安裝 App、Agent skill 或外掛。

- 比較相鄰兩次的容量與目錄大小。依機器容量設定警戒值，先找出成長來源。
- 經授權後可用 `mo analyze --json ~/Downloads` 盤點，檢查 `scan_status`。保留快取、索引、資料卷、快照與垃圾桶，勿依最後使用時間直接判定可刪除。
- 清理須逐項確認。先處理可重抓且已不用的安裝檔或模型；本機資料卷、公司文件及進行中的專案不列入。不要排程 `mo clean`、`mo purge` 或 `mo installer`，它們會永久刪除；`mo clean` 預設還會清空垃圾桶。

[官方安全說明](https://github.com/tw93/Mole/blob/main/README.md#safety)

## 排程與回報

依[排程指南](../reference/local-schedules.md)唯讀核對註冊與報告。報告僅保留最近兩次彙總，權限應為 `0600`。睡眠期間錯過的工作可能在喚醒後補跑。

取得試跑授權後才執行 `launchctl kickstart gui/$(id -u)/org.nixos.dotfiles-disk-watch`，再確認報告時間與狀態。若要從來源永久停用，移除對應模組後依 Darwin 流程建置、比較與啟用。
