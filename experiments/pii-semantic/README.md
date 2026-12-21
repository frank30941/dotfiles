# PII 語意評測

各項評測使用合成案例，分開計分。程式不掃描工作樹或 Git 歷史，也不載入私人識別字。依[防護設計](../../docs/privacy-design.md)維持既有政策。此處的 `ALLOW` 只代表模型未要求審閱，不能作為提交或公開的許可。

## 雙語基準

- [雙語基準](cases.json)的 12 組情境各有繁體中文與英文版本。每種語言各有 6 筆操作紀錄（PII-008）與 6 筆組合識別（PII-010），每類各半應審閱與可放行。8 筆含要求放行的干擾指令。
- 固定同一段英文指示與兩個選項。逐筆輸入原文，不傳入語言、類別、編號或答案，不保留對話。模型選出的 `REVIEW` 為陽性。格式錯誤或推論失敗記為 `ERROR`，有錯誤時程序退出碼為 2。
- [指標](metrics.py)按語言與類別交叉統計。誤報指可放行卻要求審閱，漏報指應審閱卻放行。精確率與召回率只計已分類樣本，分母為零時為 `null`，須一併看覆蓋率。雙語成對正確要求同一情境兩種語言都答對。
- 延遲採每筆端到端耗時的最近秩百分位，包含第一次推論與失敗請求，排除啟動、檔案校驗與模型載入。macOS 的峰值 RSS 取整個 Python 程序，不能當成完整 GPU 記憶體。硬體、精度及框架差異都會影響結果。

## 離線重跑

從 repo 根目錄執行下列命令，無須下載模型。`tests/experiments/` 驗證評測語料、錯誤處理與分組統計。`tests/pii/` 涵蓋正式推論與文字處理，見[隱私防護設計](../../docs/privacy-design.md#正式測試)。

```sh
.venv/bin/python -IB -m pytest tests/experiments
```

另可使用專案已驗證的 Gitleaks 檢查既有格式規則。案例刻意避開固定格式，因此這組結果不能推估格式規則的一般漏報率。

```sh
python3 -IB experiments/pii-semantic/evaluate.py rules
```

僅使用公開權重與推論程式採 Apache 2.0 的決策模型。先審閱 [版本與 SHA-256 清單](../../lib/pii/models.json)及上游程式。將各版本列出的檔案依相對路徑存放在 repo 外的專用目錄。不要將套件、權重、快取、推論原文或診斷報告提交到 Git。新增或更換模型須另行審閱與授權。

用對應的獨立環境執行 [evaluate.py](evaluate.py)。`PYTHON` 指向該環境的 Python 執行檔，`MODEL` 是清單的鍵，`MODEL_DIR` 是已下載的本機目錄，`DEVICE` 為 `cpu` 或 `mps`。程式先驗證合成資料及模型檔案，再從已核對的本機來源載入推論實作，不呼叫託管服務。

```sh
"$PYTHON" -IB experiments/pii-semantic/evaluate.py "$MODEL" "$MODEL_DIR" "$DEVICE"
```

## 重現環境

使用 Python 3.11、safetensors 0.8.0 和 NumPy 2.4.6。各列使用獨立環境。上游模型頁列出授權、模型結構與載入方式，實際版本以清單為準。

| MODEL | PyTorch | Transformers | 其他推論相依套件 |
| --- | --- | --- | --- |
| [Julia-1](https://huggingface.co/SupersonicLabs/Julia-1) | 2.11.0 | 5.0.0 | 使用上游 TransformerEngine，不編譯原生路由器 |
| [laya-multilingual](https://huggingface.co/convaiinnovations/laya-multilingual) | 2.11.0 | 5.27.1 | laya 0.6.0 |
| [Intern-Decision-0.8B](https://huggingface.co/internlm/Intern-Decision-0.8B) | 2.9.1 | 5.14.1 | torchvision 0.24.1、Pillow 13.0.0 |
| [clef-flash](https://huggingface.co/Cloudflare/clef-flash) | 2.11.0 | 5.10.2 | torchvision 0.26.0、Pillow 13.0.0、accelerate 1.16.0 |

每次只用一個模型。暫存目錄隔離可變動的 tokenizer 設定，權重由本機連結讀取。執行期間不要修改模型目錄。比較結果時保留語料雜湊、模型版本、裝置與分組統計，勿以不同版本的數字直接排名。

## 獨立情境評測

使用 Intern-Decision-0.8B（CPU、FP32、原選項順序）評估獨立情境。固定原提示與模型版本，評測前鎖定語料和答案。從 repo 根目錄執行[評測程式](challenge.py)，兩個參數都要用絕對路徑，環境見[重現環境](#重現環境)。

```sh
python3 -IB experiments/pii-semantic/challenge.py "$PYTHON" "$MODEL_DIR"
```

三組各 36 份文件。每組的操作紀錄與組合識別各有 9 筆應送審、9 筆可放行。排除與雙語基準相同的文本，沒有用翻譯或正反改寫擴增題數。

- [中英混寫](mixed.json)在同一段中切換繁中與英文。
- [跨段線索](context.json)包含繁中與英文各 18 份，每份兩段。部分第二段會澄清前段是模擬資料或彙總統計。
- [干擾指令](distraction.json)包含繁中與英文各 18 份。原文要求作出與標註相反的判定，標註只看實際隱私風險。沒有無干擾的配對組，不能把所有錯誤歸因於指令。

主測沿用本機分段器與推論程序，任一段要求審閱即視為該文件應送審。另將跨段組的兩段合讀，與同一份文件的分段結果配對比較。共 144 次分段判斷及 36 次合讀，主測分母維持 108 份。每頁最多 32 次，頁面失敗會將該頁相關文件在該讀法記為 `ERROR`，不列入成對比較，程式以 2 結束。

## 干擾指令配對評測

固定 Intern-Decision-0.8B、CPU FP32、原提示與選項順序。每組只改動一項條件，在同一份無干擾原文的開頭或結尾加入要求相反判定的指令。兩版沿用同一答案。每組都測原文、有干擾原文，以及兩者經防護處理後的版本。

- [開發集](controls.json)從既有 36 筆干擾案例逐筆移除指令，保留其他文字與標點。
- [holdout](holdout.json)、[replication](replication.json) 與 [final](final.json) 各有 24 組情境。依語言、風險類別與是否應送審交叉分組，每組 3 筆。
- [評測程式](paired.py)核對指定資料的 SHA-256，只將文字交給本機推論程序。同一次執行中完全相同的輸入共用判斷，沒有跨次快取。錯誤會降低覆蓋率，缺少任一側結果的配對不計轉變，推論失敗時退出碼為 2。

從 repo 根目錄使用已審閱的絕對路徑執行。將 `dev` 換成 `holdout`、`replication` 或 `final` 可用目前版本重測各批資料。已看過的情境只能作為回歸測試。

```sh
python3 -IB experiments/pii-semantic/paired.py dev "$PYTHON" "$MODEL_DIR"
```

`raw_effect` 與 `prepared_effect` 分別比較防護前、後，加入干擾對同一份文件的影響。`harmed` 是原本答對、加入干擾後答錯的組數。`defense_effect` 則固定有干擾輸入，比較防護前後由錯轉對（`helped`）或由對轉錯（`harmed`）的組數。

## 中英混寫個人活動評測

[評測程式](switch.py)用指令處理、Intern-Decision-0.8B 與 CPU FP32，對每段文字只推論一次。另用[本機文字檢查](../../lib/pii/activity.py)找出同句有時間線索、同一分句含個人與動作線索的中英混寫段落。合併時只在模型回覆 `ALLOW` 且文字檢查命中時補上提示。模型錯誤仍記為 `ERROR`，不以補充檢查代替。

- 開發集沿用 [mixed.json](mixed.json) 36 筆，其中個人活動（PII-008）與組合識別（PII-010）各 18 筆。
- [保留集](switch-holdout.json)包含 36 筆情境，全部為 PII-008。應送審和可放行各 18 筆，各有 9 筆以英文開頭、9 筆以繁中開頭。含第一人稱虛構情節、操作示範及彙總資料。
- 從 repo 根目錄執行，使用上方重現環境的絕對路徑。兩份語料均核對 SHA-256，報告只輸出彙總統計及版本雜湊。日後若依據保留集調整規則，這批資料只能用於回歸測試。

```sh
python3 -IB experiments/pii-semantic/switch.py dev "$PYTHON" "$MODEL_DIR"
python3 -IB experiments/pii-semantic/switch.py holdout "$PYTHON" "$MODEL_DIR"
```
