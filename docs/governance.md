# 跨 Repo 治理基準

從下表選擇需要的範圍。每份 YAML 都可獨立執行，不需要 dotfiles 的 shell、mise、Agent 或 Git hook。已用 alint 0.24.0 驗證。

| 範圍 | 適用情境 | 檢查內容 |
| --- | --- | --- |
| [Core](../governance/alint/core.yml) | 以 Markdown 維護文件 | 根目錄須有非空白的 `README.md`，核對 README 與 `docs/**/*.md` 的本機連結和標題錨點 |
| [Agent](../governance/alint/agent.yml) | 使用專案指令 | 根目錄須有非空白的 `AGENTS.md`，核對連結和錨點，少於 10 行警告，超過 300 行提示。無指定語言、標題或 Agent 品牌 |
| [Supply Chain](../governance/alint/supply-chain.yml) | 有授權聲明或 GitHub Actions | 已存在的 `LICENSE`、`THIRD_PARTY_NOTICES.md` 不得空白。核對聲明中的連結與錨點，外部 GitHub Action 必須固定完整 commit SHA。無上述檔案也可啟用 |
| [Project 範例](../governance/examples/project.yml) | 有專案自己的必要檔案、工具或驗證要求 | 範例要求根目錄有 `GUIDE.md`。依專案需求改寫或省略 |

[dotfiles 的 Project](../governance/alint/project.yml) 另檢查[目錄與檔案命名](tools/alint.md#目錄與檔案命名)、授權檔、工具入口、Agent 章節、Hook、mise 設定與特定第三方來源。這些值只適用本 repo，其他專案從小型範例開始。供應鏈基準只檢查宣告，仍須另外核對來源、內容雜湊及授權條款。

## 最小採用方式

在目標 repo 根目錄建立 `policies/`，只複製選用且已審閱的規則檔。例如只需要 Core 時，將 `core.yml` 放進該目錄，先用下列命令試跑，不必變更既有設定。

```sh
alint check --untrusted --config policies/core.yml
```

若要一起使用 Core 和 Agent，在根目錄的 `.alint.yml` 加入下列設定。已有設定時保留既有的 `rules` 與 `extends`，逐項檢查規則 ID 有無重複。

```yaml
version: 1
extends:
  - ./policies/core.yml
  - ./policies/agent.yml
```

需要 Supply Chain 或 Project 時，再複製對應檔案，並在同一清單加入 `./policies/supply-chain.yml` 或 `./policies/project.yml`。引用路徑相對於寫下 `extends` 的設定檔，規則內的檔案路徑則從受檢 repo 根目錄算起。新增專案規則時使用獨立 ID，避免同名覆寫共用限制。

```sh
alint check --untrusted --config .alint.yml
```

將根設定和選用的檔案一起審閱。CI 可在乾淨的 checkout 執行同一命令。只採用規則時，不需複製 dotfiles 的 workflow 或驗證腳本。

## 更新、驗證與回復

- 各 repo 保留本機副本，記錄採用的來源版本。更新前比對差異，尤其是新增的必要檔案、規則等級與 ID。沒有自動同步。
- 先在合成目錄驗證有效案例，再刻意移除必要檔案或破壞引用，確認對應規則會拒絕。修改規則後跑完整檢查，避免只看變更檔案。
- 若更新造成誤判，還原先前審閱過的設定和相應規則檔，重新執行完整檢查。要退出單一範圍，移除對應引用並核對其他規則是否仍生效。
- 在 dotfiles 維護基準時，先跑 `zsh -f tests/governance/alint-baseline.zsh` 驗證四個範圍的 15 種非空組合，再依[本機驗收方式](tools/alint.md#驗收與遷移)確認 dotfiles 專屬規則。合成測試只使用 Project 範例，原有專案測試使用 dotfiles 的實際設定。
