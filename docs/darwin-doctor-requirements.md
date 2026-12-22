# Darwin 驗證需求

四個階段各自提供不同的驗收證據。工作樹有變更時，可先執行 [Doctor](tool-management-guide.md#唯讀診斷) 與 [lint](../bin/lint)。依[求值與建置流程](tool-management-guide.md#darwin-求值與建置)準備 inputs，再執行 eval 與 build。未執行的階段應記為未驗證。建置成功仍須另行授權才能啟用。

以下保留原有 30 個 EARS 編號。引用關係改以輸入變動後的可觀察結果驗收，允許等效的 Nix 寫法。測試不限定函式、變數名稱、直接引用或中間傳遞方式，也無法證明任意輸入都等效。

## Doctor 檢查檔案與目前環境

路徑相對於 [nix/](../nix/)。必要檔案包括 `flake.nix`、`flake.lock`、`hosts/darwin.nix`、`homebrew-manifest.nix`、`modules/darwin/homebrew.nix`、`modules/darwin/disk-watch.nix` 與 `modules/darwin/disk-watch.pl`。建置白名單另含其他輸出所需的來源。`account.json` 只在暫存目錄產生。

[隔離測試](../tests/test_doctor.py)逐項核對檔名、狀態、原因、額外診斷及整體結束碼。實機診斷另比對目前 generation、已部署的 plist 與目前非 root 使用者的 GUI 註冊。執行者須使用自己的 HOME。Doctor 不推斷求值後的主使用者，也不執行盤點。

| 編號 | EARS 需求 | 驗收條件 |
| --- | --- | --- |
| DAR-001 | Doctor 應唯讀檢查來源。 | 前後檔案內容與連結目標不變。 |
| DAR-002 | Doctor 應可離線執行。 | 封鎖網路仍可完成。 |
| DAR-003 | 來源檢查應只使用標準函式庫的檔案操作。 | 禁止外部程序，放入語法錯誤的 Nix 仍可通過檔案檢查。 |
| DAR-004 | 當診斷結束時，CLI 應依整體結果回傳狀態。 | 中斷為 2，有 FAIL 為 1，其餘為 0，含 WARN 或 UNKNOWN。 |
| DAR-005 | 當所有必要檔案符合要求時，來源檢查應回報 PASS。 | 未產生帳號檔的完整副本只出現一筆來源 PASS。 |
| DAR-101 | Doctor 應逐一檢查必要檔案。 | 逐檔移除，各自指出正確路徑。 |
| DAR-102 | Doctor 應確認檔案可讀、為一般檔案且路徑未經符號連結。 | 檢查檔案與父目錄，拒絕轉向有效副本的連結。 |
| DAR-105 | 當檢查 collector 時，Doctor 應拒絕空白內容，eval 應驗證服務實際使用該檔。 | 空白檔為 FAIL。替換暫存副本後，指定服務的參數須同步改變。 |
| DAR-106 | 當來源檢查通過時，Doctor 應標明範圍。 | 訊息指出僅確認檔案，未執行 Nix 求值。 |
| DAR-205 | 如果無法確認檔案狀態，Doctor 應只對受影響項目回報 UNKNOWN。 | 模擬單檔讀取異常，其他正常檔案不產生錯誤。 |
| DAR-301 | 如果缺少必要檔案，Doctor 應回報 FAIL。 | 刪除 collector，整體回傳 1。 |
| DAR-302 | 如果檔案類型或路徑不符，Doctor 應回報 FAIL。 | 使用目錄、檔案連結或父目錄連結取代來源，均回傳 1。 |
| DAR-307 | 如果讀取失敗，Doctor 應指出檔案及原因類別。 | 權限不足為 UNKNOWN，不輸出私人路徑或檔案內容。 |
| DAR-403 | 如果同時有 UNKNOWN 與 FAIL，Doctor 應保留兩者。 | 無權讀取 flake 且缺少 collector，列出兩項並回傳 1。 |
| DAR-404 | 如果一項檢查失敗，Doctor 應繼續其他獨立診斷。 | 對調缺失與讀取失敗的順序，仍列出兩項及後續範圍說明。 |

## lint 檢查語法

`bin/lint` 對每份 Nix 來源執行 `nix-instantiate --parse`。任一檔案解析失敗時，lint 應回傳非零。以隔離副本移除閉合括號可驗收失敗路徑。語法通過後仍須由 eval 驗證結果。

| 編號 | EARS 需求 | 驗收條件 |
| --- | --- | --- |
| DAR-201 | 當只改變不影響語意的空白或註解時，lint 應接受合法語法，eval 應維持結果。 | 在屬性點號兩側插入空白或註解，比對目標設定。 |
| DAR-202 | 當加入合法分組括號時，lint 應接受語法，eval 應維持結果。 | 括住模組運算式後，帳號及服務參數不變。 |
| DAR-310 | 如果宣告衝突，lint 應拒絕解析階段可辨識的錯誤，eval 應拒絕求值時才發生的衝突。 | 重複定義不可合併的值或讓動態鍵與既有鍵衝突，至少一階段回傳非零。 |

## eval 驗證設定與輸入依賴

[求值測試](../tests/nix/darwin.py)在暫存副本離線求值 `darwinConfigurations.local.config`，比對選定欄位。求值錯誤或斷言失敗均須回傳非零。缺少快取等環境問題須另行說明，不能據此斷言來源有錯。下表中的反例可在隔離副本驗收，不要求 Doctor 判讀。

| 編號 | EARS 需求 | 驗收條件 |
| --- | --- | --- |
| DAR-103 | 當切換帳號輸入時，eval 應確認目標設定採用該帳號。 | 本機及合成帳號的主使用者、oMLX 路徑與啟動條件各自相符。 |
| DAR-104 | 當載入主機及其模組時，eval 應確認 Homebrew、disk-watch 與主使用者設定生效。 | 比對 Brewfile、服務與帳號，並在三份模組副本加入不同標記，確認三者都生效。 |
| DAR-203 | 當加入無關的函式或局部繫結時，eval 應維持必要設定。 | 加入未使用的巢狀 let，主使用者不變。 |
| DAR-204 | 當調換服務宣告順序時，eval 應維持目標服務設定。 | 其他服務置於目標前後，指定服務的參數相同。 |
| DAR-303 | 如果必要設定缺失，eval 應失敗。 | 移除目標服務或停用 Homebrew，求值或斷言失敗。 |
| DAR-305 | 如果必要值只在註解或字串出現，eval 應拒絕缺少該值的結果。 | 將必要服務改為註解並保留範例字串，仍須失敗。 |
| DAR-306 | 如果值只存在無關作用域，eval 應拒絕缺少必要設定的結果。 | 將主使用者移入未使用的區域繫結，帳號驗證失敗。 |
| DAR-308 | 當局部繫結改變必要值時，eval 應以實際結果判定。 | 等效別名通過，固定錯誤帳號失敗。 |
| DAR-309 | 當設定使用動態表達式時，eval 應檢查所選分支。 | 條件式選用正確 collector 通過，選用錯誤內容失敗。 |
| DAR-401 | 當存在多個服務時，eval 應只驗收指定服務。 | 比對 dotfiles-disk-watch 的 Label、完整 ProgramArguments、排程與背景執行設定。 |
| DAR-402 | 如果只有其他服務使用正確 collector，eval 應失敗。 | 保留其他服務，讓目標服務改用固定內容，替換 collector 後比對失敗。 |

## build 驗證產物

| 編號 | EARS 需求 | 驗收條件 |
| --- | --- | --- |
| DAR-304 | 如果引用錯誤造成設定或產物不符，eval 或 build 應拒絕驗收。 | 錯誤路徑造成求值或建置失敗，內容不符時由斷言或產物比對攔截。 |

依[建置與比較步驟](tool-management-guide.md#darwin-求值與建置)核對乾淨工作樹與來源白名單，再建置 `darwinConfigurations.local.system`。記錄輸出路徑，檢查 `activate`、`etc`、Homebrew 內容與生成的 LaunchAgent plist。比對服務標籤、參數、排程與 collector，記錄和既有 generation 的差異。沒有既有 generation 時，以預期設定驗收。建置與比對期間不得啟用或執行排程。
