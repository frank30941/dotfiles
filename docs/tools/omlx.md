# 本機 LLM：oMLX

nix-darwin 依 Homebrew 清單安裝 [oMLX 的官方 formula](https://github.com/jundot/omlx#homebrew)。不信任整個第三方 tap；Homebrew 若需要信任，只審核這一個 formula。依 [工具管理指南](../tool-management-guide.md) 先建置並比較，再套用，不更新其他套件。

## 日常使用

依可用記憶體選擇模型。模型下載至 `~/.omlx/models/`，不隨 Nix 套用下載。模型、快取、聊天記錄、私有設定與 API 金鑰都不進 Git 或 Nix store。

先將同版本的[官方 macOS App](https://github.com/jundot/omlx/releases/tag/v0.8.6rc2)安裝至 `~/Applications/oMLX.app`，再套用 nix-darwin。登入 macOS 後，LaunchAgent 只開啟 App，由 App 啟停推論服務；不要另外開啟 App 的登入項目或 `brew services`。服務只監聽 `127.0.0.1:8000`，一次處理一個請求，不寫入 SSD 推論快取。

從[本機管理介面](http://localhost:8000/admin/chat)以合成資料試跑，依記憶體壓力調整上下文長度。驗證時不要啟用雲端備援或外部工具。

## 驗收與停止

- `omlx --version` 確認安裝；啟動後確認只監聽 `127.0.0.1:8000`。
- 用一段合成 CI log 驗證模型能指出第一個失敗步驟。開著日常開發工具時另看 macOS 記憶體壓力；成功載入不等於適合常駐。
- 從選單列按 **Stop Server** / **Start Server**。不用退出 App，下次登入仍會自動啟動。若要永久停用登入啟動，移除 Darwin 主機設定的 LaunchAgent 再套用；模型和金鑰會保留。
