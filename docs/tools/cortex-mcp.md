# Cortex MCP

`bin/cortex-mcp` 以 stdio 啟動外部 Cortex MCP server，並設定停用寫入與端點隔離工具的環境變數。以 `CORTEX_MCP_SERVER_DIR` 指向已審閱的安裝目錄。未指定時讀取[本機工具設定](../setup/macos-migration.md#本機工具設定)中的 `cortex-mcp-server.path`。確認該目錄含 `.venv/bin/python`、`src/main.py` 與可讀的 `.env`。

API key 留在既有的 repo 外機密設定中，不放入 dotfiles、Codex 設定或 Nix store。啟動器不安裝或更新 Cortex server 及 Python 依賴；它們沿用既有的管理方式。Homebrew OpenSSL 的信任憑證存在且 `SSL_CERT_FILE` 未指定時，啟動器使用該憑證，保留 TLS 驗證。

## 來源與權限邊界

dotfiles 尚未記錄這份 server 的上游 revision、依賴鎖定檔與對應雜湊；不能據啟動器存在就宣稱可重現安裝。後續依[供應鏈來源盤點](../supply-chain-security.md)補齊非機密 metadata，再決定更新方式，不猜測版本或把外部 server 匯入 Nix store。

啟動器直接執行指定目錄中的程式；關閉寫入與端點隔離工具的環境變數由 server 實作遵守，不是對任意程式碼的權限隔離。server 及其依賴若遭替換，仍可能接觸本來可讀的認證。變更 `CORTEX_MCP_SERVER_DIR` 前須先確認來源；盤點時不啟動 server，也不讀 `.env` 或呼叫遠端工具。API key 的最小權限須由服務端權限另外確認。

## Codex 入口

若需註冊，先確認用戶端能取得上述目錄，再設定僅供本機使用的 `MCP_NAME`。取得授權後執行以下命令。

```sh
codex mcp add "${MCP_NAME:?}" -- ~/.dotfiles/bin/cortex-mcp
```

在私人終端用 `codex mcp list` 確認註冊，勿分享完整輸出。另開工作階段驗證載入，服務端各項權限須分別確認。移除註冊用 `codex mcp remove "${MCP_NAME:?}"`，保留啟動器、外部 server 和認證。無須 Home Manager activation。
