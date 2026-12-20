# Yaak 自行編譯與更新

Yaak 從原始碼自行編譯。dotfiles 保留版本範例與操作約定，不提供自動安裝入口。nix-darwin 與 Home Manager activation 不會更新 Yaak。

Insomnia 遷移、工作區整併、環境命名與 Cookie 維護見 [Yaak 資料管理](yaak-data.md)。建置、回復與資料遷移紀錄分開保存在 repo 外。

## 來源與管理邊界

上游 v2026.9.1 的 [release 說明](https://github.com/mountain-loop/yaak/releases/tag/v2026.9.1) 區分官方二進位檔的商業授權條款與 MIT 原始碼：原始碼可自行編譯供個人或商業使用。此流程使用該 tag 的原始碼，保留 [MIT 授權聲明](https://github.com/mountain-loop/yaak/blob/v2026.9.1/LICENSE)。未來更新仍須重新檢查新版本的授權與建置設定。

- 每次選定正式版 tag，再記錄完整 commit；不把 `main` 或移動中的 `latest` 當作已安裝版本。
- 沿用 mise 提供的編譯工具與專案 override，不為 Yaak 改全域 Node、mise 宣告或 Nix inputs。
- 使用上游預設桌面功能，不套用含 `license`／`updater` 的 `tauri.release.conf.json`，也不使用會載入該檔的 `client:bundle`。這是上游提供的建置選擇，不修改或繞過授權檢查。
- 原始碼、node_modules、Cargo 產物及建置紀錄留在 repo 外，不匯入 Nix store。Yaak 工作區、環境變數、認證與備份不加入 Git。

## 建置範例

以下版本用於說明可核對的來源與產物。實際版本、編譯工具與雜湊記在 repo 外。

| 項目 | 值 |
| --- | --- |
| 上游 | `https://github.com/mountain-loop/yaak.git` |
| 正式版 tag | `v2026.9.1` |
| Commit | `479a2af6c3b6b7465479421220ca8e3dc95741ea` |
| 安裝位置 | `/Applications/Yaak.app` |
| Bundle ID／版本 | `app.yaak.desktop`／`2026.9.1` |
| 主程式／架構 | `yaak-app-client`／`arm64` |
| Cargo features | `default`、`wry`；未啟用 `license`、`updater` |
| App 內附執行檔 | Node 24.22.2、protoc 33.1 |
| 簽章 | 本機 ad-hoc 簽章；不是 Apple 開發者簽章或公證 |

## 建置流程

先查看上游正式版 release，讀取該版本的 `AGENTS.md`、`DEVELOPMENT.md`、package scripts、Tauri 設定與下載腳本。建立全新的來源目錄，不在有未提交變更的 checkout 上執行 pull、reset 或覆蓋。確認 tag 對應的完整 commit 後，記錄 Git 狀態、工具版本及建置參數。

執行前確認 shell 模式與 `node`、`npm`、`rustc`、`cargo`、`wasm-pack` 的實際路徑，不依賴私人 `.zshrc`。核對指定版本的 `packageManager`、lock 與編譯工具需求，不為建置修改全域 npm。

在獨立 checkout 的根目錄執行下列 v2026.9.1 範例。其他版本須重新審閱。

```sh
NODE_USE_SYSTEM_CA=1 npm ci
NODE_USE_SYSTEM_CA=1 CARGO_BUILD_JOBS=4 npm run client:build -- \
  --config '{"version":"2026.9.1","bundle":{"active":true,"targets":["app"],"macOS":{"minimumSystemVersion":"13.0"}}}' \
  --bundles app --no-sign --ci -- --locked
```

也可將相同 JSON 存在 repo 外的 `build-config.json`，以檔案路徑傳給 `--config`。版本覆寫避免產物沿用原始碼中的 `0.0.0`，不必修改上游版本檔。

`client:build` 會執行 bootstrap，建置前端、外掛與 WebAssembly，並準備內附 Node／protoc。內附版本與 SHA-256 由該 tag 的下載腳本指定；雜湊不符須停止，不能改寫預期值放行。App 內附 Node 不影響全域 Node。

`npm ci` 使用 npm lock，`--locked` 傳給桌面 Cargo 建置；bootstrap 中的其他子程序仍須另行審閱。固定 tag 與工具版本有助於重建，但不代表整個流程離線或產物可逐位元重現。保留實際建置紀錄及產物雜湊，不自行更新 lock 來解決錯誤。

產物應位於 `target/release/bundle/macos/Yaak.app`。把原始碼的 `LICENSE` 複製至產物 `Contents/Resources/LICENSE-Yaak.txt`，再對本機產物建立 ad-hoc 簽章：

```sh
cp LICENSE target/release/bundle/macos/Yaak.app/Contents/Resources/LICENSE-Yaak.txt
codesign --force --deep --sign - target/release/bundle/macos/Yaak.app
codesign --verify --deep --strict target/release/bundle/macos/Yaak.app
```

簽章後不要再修改產物。核對 `Info.plist` 的版本、Bundle ID、主程式架構、Cargo fingerprint 中的實際 features，以及內附 Node／protoc 版本。記錄主程式 SHA-256，供安裝後比對。這些檢查不等同 Apple 公證或完整 GUI 功能驗證。

## 更新與安裝

1. 在 repo 外建立僅本人可存取的備份目錄，記錄來源、建置設定、工具版本、雜湊及回復步驟。
2. 正常關閉 Yaak，確認主程式與內附子程序均已退出。未退出時停止安裝，不複製正在寫入中的資料庫作為一致性備份。
3. 備份下列存在的路徑，保留目錄結構與權限；只備份，不檢視工作區或認證內容：

   - `~/Library/Application Support/app.yaak.desktop`
   - `~/Library/Preferences/app.yaak.desktop.plist`
   - `~/Library/WebKit/app.yaak.desktop`
   - `~/Library/Caches/app.yaak.desktop`

4. 將新版複製到 `/Applications` 下獨立的暫存 App 路徑，核對簽章與主程式雜湊。將舊 App 移至備份，再將新版改名為 `/Applications/Yaak.app`；若替換失敗，恢復舊 App 的原路徑，不刪除備份。
5. 啟動新版，確認執行程序、版本、簽章與產物雜湊，再比對原 checkout、mise、Node 與 Nix inputs。若需要驗證工作區或 API 行為，另行明確執行；不能將程序仍在執行視為所有功能均正常。

這是操作流程，不是本 repo 提供的自動更新腳本。HOME／Applications 寫入使用正常權限核准流程；若系統或 GUI 拒絕，不以關閉安全設定或移除保護標記繞過。

## 回復

新版啟動可能遷移資料庫，因此回復單位是配對的 **App 與使用者資料**，不是只換回可執行檔。

1. 關閉 Yaak 及子程序，先另存目前 App 與目前資料，避免遺失升級後的新修改。
2. 將備份的舊 App 還原至 `/Applications/Yaak.app`，核對備份中的版本與雜湊。
3. 新版若已啟動，先移開目前的相關資料，再還原同一次備份的對應 Library 路徑；不要把兩版資料合併覆蓋。重新啟動舊版前確認還原完成。
4. 啟動並驗證舊版。回復舊資料會回到備份時間點；升級後資料另留副本供後續處理。Nix／Home Manager rollback 不會回復此 App 或資料。

建議在私人備份目錄保留下列項目。

- `backup/Yaak.app`：替換前的 App 副本。
- `backup/replaced-Yaak.app`：安裝時移出的原 App。
- `backup/user-data/`：按上述 Library 相對路徑保存的資料。
- `RECOVERY.txt`、`source.json`、`build-tools.json`、`build-config.json`、`artifact.json`、`RESULT.txt`：回復與建置／驗證依據。
