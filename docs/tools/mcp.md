# MCP 管理總覽

dotfiles 集中記錄 MCP 的非機密來源、版本依據與已審閱啟動入口。各應用程式仍負責自己的註冊、啟用狀態、工具權限及認證；本文件不會同步或套用設定。

## 入口與責任

- [Cortex 啟動器](../../bin/cortex-mcp) 提供 stdio 入口。外部 server 的 revision、依賴鎖定與產物雜湊需另行核對。註冊及權限限制見 [Cortex 指南](cortex-mcp.md)。
- [Pi 1.10.0](https://docs.pi.dev/latest/mcp) 內建 MCP，不需要另外安裝套件。OpenViking 使用下方唯讀橋接，在使用者的 `~/.pi/agent/mcp.json` 註冊。
- [OpenViking 唯讀橋接](../../integrations/openviking-mcp-readonly/bridge.mjs) 的第三方來源見[授權說明](../../THIRD_PARTY_NOTICES.md)。用戶端註冊與服務端權限須分開驗證。

新增入口時只記錄公開來源、版本依據與管理責任。未知版本保留未知，勿從入口推測本機安裝或連線狀態。

## 版本與啟動入口

版本保留單一維護來源：mise 管理的工具引用既有宣告，其餘引用對應工具文件，避免重複維護版本數字。來源版本、實際安裝版本與可重現安裝是不同證據；固定直接套件版本不代表已鎖定完整依賴。

沿用既有 `bin/cortex-mcp` 的路徑、工作目錄、參數、環境變數與 TLS 行為。它不負責安裝或更新 server；關閉寫入與端點隔離工具也不等於限制程序的作業系統權限，詳細邊界見 [Cortex 指南](cortex-mcp.md#來源與權限邊界)。

安裝與更新依[供應鏈規則](../supply-chain-security.md)逐項審閱，保留回復所需版本與外部備份。整合使用各用戶端的原生設定，不另加設定生成器或常駐程序。

## 新機還原 Pi 的 OpenViking

1. 裝好 mise 管理的 Pi 和 Node，依本機設定完成 OpenViking 認證。不要把憑證複製到 dotfiles。
2. 參照 [唯讀註冊範本](../../agent-config/pi-openviking.mcp.example.json)。尚無 `~/.pi/agent/mcp.json` 時可用範本建立。已有時，只把 `openviking_readonly` 補進 `mcpServers`。同名項目已存在就先比對，不覆寫。
3. 範本使用 Pi 原生 JSON，須手動套用。`deferred` 會延後宣告工具，Pi 仍可能在背景連線。確認連線範圍後再依下方步驟驗證。

## 留在 repo 外的設定

- 各應用程式的實際 MCP 註冊、啟用狀態、工具權限、私人參數與專案覆寫。
- API key、Token、OAuth 登入狀態、私人 endpoint、租戶識別與認證檔案。
- 外部 server checkout、虛擬環境、套件目錄、cache、log 與私人備份。

Skills Manager 繼續管理技能內容與部署；其安裝維護見 [Skills Manager 指南](skills-manager-cli.md)。這份 MCP 索引不接管技能，也不把應用程式或 plugin 提供的連線自動轉成自行管理的本機 server。

## 驗證與回復

先確認所有已啟用的 MCP 伺服器都獲准連線，因為 `pi mcp list` 會逐一連線。執行後核對 `openviking_readonly` 顯示 `connected`，且該項只列出 `find`、`read`。列出工具不需要查詢知識內容。已開啟的 Pi 工作階段可用 `/reload` 載入新設定。停用時只修改 Pi 的該筆註冊，不影響 Codex。

文件整理只檢查連結、版本引用與入口原始碼的一致性，不執行啟動器、MCP 列舉命令、登入或連線測試，不讀取私人設定及秘密。這類靜態檢查不能證明 MCP 已啟用、認證有效或工具可用。

只有文件變更時，回復相關文件即可，不需要 Home Manager／Darwin activation 或修改應用程式設定。後續若調整啟動器或註冊方式，須另行記錄具體變更、受控驗證與回復步驟；不以重新載入私人 shell 或啟動 server 代替靜態驗證。
