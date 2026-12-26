# Codex 與 Pi 共用設定

dotfiles 保存[共用指令](../../agent-config/AGENTS.md)、[公開技能部署清單](../../agent-config/local-skills.txt)與[繁體中文技術寫作](../../agent-config/skills/zh-tw-technical-writing/SKILL.md)的原始碼。Codex 與 Pi 的技能入口指向同一份原始碼，修改後開新工作階段即可重新載入。

`bin/dotfiles-agent-links` 只自行連結 `AGENTS.md`。公開技能由 [Skills Manager CLI](skills-manager-cli.md#dotfiles-外部技能庫) 從外部技能庫 `agent-config/skills` 依清單部署，不執行全域同步。私有技能由[預設本機技能庫](skills-manager-cli.md#預設本機技能庫)另行管理。公開部署不需要私有技能，也不會移除清單外的入口。

| 工具 | 原有雙端入口 | 載入順序 |
| --- | --- | --- |
| Codex | `~/.codex/AGENTS.md`。清單中的技能使用 `~/.codex/skills/<名稱>/SKILL.md`。 | 全域規則先載入，再依專案根目錄到目前目錄的順序疊加。各層優先採用 `AGENTS.override.md`。使用者及專案的 `.agents/skills/` 仍由 Codex 探索。同名技能可能同時出現在選單。 |
| Pi | `~/.pi/agent/AGENTS.md`。清單中的技能由 `~/.pi/agent/skills/<名稱>` 連到同一份本機來源。 | 全域規則先載入，再依祖先目錄到目前目錄的順序疊加。各層優先採用 `AGENTS.override.md`，其次是 `AGENTS.md`，也支援 `CLAUDE.md`。Pi 會探索受信任專案的 `.pi/skills/` 和 `.agents/skills/`，再探索使用者的 Pi 與 `.agents/skills/` 目錄。同名技能由先載入者取得該名稱。 |

若啟動器使用 `CODEX_HOME` 或 `PI_CODING_AGENT_DIR`，依該 profile 的實際路徑審閱，本工具保留原入口。Pi 的私有設定、Codex 設定、Skills Manager 資料庫及專案檔案留在原處。[Codex 指令檔載入](https://developers.openai.com/codex/guides/agents-md) · [Codex 技能探索](https://developers.openai.com/codex/skills)

## 檢查、套用與回復

從 dotfiles 根目錄執行 `python3 -IB bin/dotfiles-agent-links <操作>`。Codex 和 Pi 的預設 profile 都須存在。修改[全域規則](../../agent-config/AGENTS.md)後，若兩個入口已指向該檔，執行 `check` 並開新工作階段即可。

| 操作 | 用途 |
| --- | --- |
| `check` | 唯讀核對指令與技能連結。完整的共用入口顯示 `shared`，雙端入口顯示 `legacy`。缺漏、混用或衝突時回傳非零。 |
| `plan` | 預覽 `link` 要建立的指令連結、共用部署與舊入口撤除範圍。不註冊、不部署、不撤除。 |
| `link` | 將清單內的公開技能部署至 `~/.agents/skills/`，驗證成功後才撤除原有的受管雙端入口。 |
| `rollback` | 恢復 `~/.codex/skills/` 與 `~/.pi/agent/skills/` 的公開技能，驗證成功後才撤除共用入口。 |

`check` 不開啟資料庫。其餘操作使用[獨立 CLI](skills-manager-cli.md#建置與選擇性啟用) 1.46.0，可能初始化外部庫資料庫。遷移前將資料庫一致性備份、metadata 和部署紀錄留在 repo 與技能搜尋目錄之外。確認清單中的技能可供所有探索 `~/.agents/skills/` 的工具使用。

工具會在三個使用者技能目錄核對公開名稱、連結來源與各技能的 `SKILL.md` 標頭。分組目錄會往下檢查至技能根目錄，不沿分組連結遞迴。不同來源的同名入口、失效連結或無法判讀的名稱須先查明，不覆寫。只在遷移或回復期間保留指向同一來源的兩種入口。專案內的技能與自訂 profile 須另行檢查。

### 遷移至共用入口

先執行 `check` 與 `plan`。首次尚未註冊 `public-shared` 時，`plan` 只列出預定註冊的目標與公開技能，無法預演尚不存在的部署目標。既有雙端入口若需要撤除，仍會預演撤除範圍。

取得涵蓋註冊、部署與撤除的授權後才執行 `link`。工具只在公開外部庫註冊 `public-shared`。每次套用都先執行 Skills Manager 預演。新入口須直接連到公開來源，再次預演部署的 `changed_pairs` 須為零，才會重新核對並撤除受管的舊入口。完成後用 `check` 確認 `shared`，另在兩端的新工作階段驗收。

### 回復雙端入口

另獲授權後執行 `rollback`。工具在內部預演並反向切換，已是完整雙端部署時不重複套用。回復後用 `check` 確認 `legacy`。此操作保留共用指令與自訂 Agent 註冊，不還原資料庫版本，也不將新機還原成空白狀態。

若中途失敗，保留可用入口，先用 `check` 和 `skills-manager-cli --skills-root "$HOME/.dotfiles/agent-config/skills" skills status <名稱>` 核對。從清單移除技能不會自動刪除既有入口。勿全域同步或自行清理。

執行 `.venv/bin/python -IB -m pytest tests/agents/test_agent_config.py`，在暫存 HOME 和技能庫驗證預演、遷移、重複部署、衝突拒絕與回復。測試使用已安裝的獨立 CLI，不使用正式資料庫。

## Arena 跨廠商評審

Codex 和 Pi 在新工作階段載入共用指令。Arena 的原生評審池若只有 `inherit-parent` 或 `auto`，協調者會在 Phase C 自動執行 [pi-judge](../../agent-config/skills/pi-judge/SKILL.md) 的本機預覽。模型、分級詞與輸入上限由本機設定管理。這項整合依賴協調者讀取共用指令，沒有安裝背景服務。

自動模式只依評分標準分級。日常評審預設 Standard。命中 Deep 時改用進階模型，命中 Dual 時由兩個不同廠商各自評審。Dual 優先。可明確指定層級，仍須核對預覽與授權。已有原生評審執行時，不再呼叫 Pi。

用兩個合成候選方案驗收。未授權時只做本機預覽，拒絕後直接進入 Phase D。Standard 和 Deep 各需一筆外送授權，Dual 須涵蓋兩個目的地各一次。Dual 結果有分歧時，由協調者比對證據後裁決。任一筆失敗即停止，不自動重送。執行 `.venv/bin/python -IB -m pytest tests/integrations/test_pi_judge.py` 可用模擬 Pi 驗證分級、授權與失敗處理。

## 技能漸進式載入測試

在已安裝 ChatGPT 桌面版與 mise 管理的 Pi、Node 的 Mac，從 dotfiles 根目錄執行 `.venv/bin/python -IB tests/agents/agent-skill-loading.py`。可在指令後指定 `LoadingTests.test_codex` 或 `LoadingTests.test_pi`。執行環境須允許本機 127.0.0.1 監聽隨機連接埠。

測試在暫存 HOME 分別透過共用與雙端入口部署公開技能和合成測試技能，以本機 Responses 模擬服務接收 App 內附的 Codex 執行檔與 Pi 的請求。測試不使用正式金鑰、不保存請求或工作階段。任一工具缺少、逾時或載入結果不符時，測試失敗。

1. 一般提示只能看到共用指令與每份技能各一個入口，不能帶入此技能正文或指南。
2. 分別以 Codex 的 `$技能名稱` 與 Pi 的 `/skill:技能名稱` 指定兩份技能，核對請求只展開指定技能的正文與參考路徑，尚未帶入指南內容。
3. 逐一要求工具讀取兩份技能各自的參考指南，核對下一次請求中的指南標題只出現一次，且位於對應的工具回傳中。

不啟動用戶端時，可用 `.venv/bin/python -IB -m pytest tests/agents/test_disclosure.py` 驗證合成請求與[啟動預算](../agent-governance.md#context-budget)。模型替身指定要讀的檔案，無法驗證模型自主選擇或 Pi GPUI 的載入行為。

模擬服務固定指定讀取目標。驗證模型自主選擇時，另在隔離工作階段部署公開寫作技能，要求改寫一段技術文件，再要求修訂程式碼註解，不提示技能名稱。核對模型是否依任務先讀 `SKILL.md`，再按需選讀指南。桌面 GUI 與正式模型結果須分開記錄。

## Agent 換機驗收

在新 Mac 為 Codex Desktop 和 Pi 各開一個新的工作階段，使用同一個合成 Git 專案及同一段唯讀任務。只有在能用已審閱的隔離 profile，且可以避開正式 hooks、擴充與私人設定時才啟動。沒有這樣的入口時，記錄能驗到的層級。

### 準備合成案例

在暫存目錄準備獨立 Git 專案、暫存 HOME 與四個隨機標記。把共用規則複製到隔離 profile 的全域 `AGENTS.md`，加一條要求在驗收時回報 `GLOBAL` 標記的規則。讓專案的 `AGENTS.md` 與同目錄的 `AGENTS.override.md` 分別要求回報不同的 `PROJECT` 標記。最後，將合成的 `sample-writing/SKILL.md` 放入該工具的使用者技能入口，只在技能正文放第四個標記 `SKILL`。

從 dotfiles 根目錄執行下列範例。它建立尚無提交的 `agent-acceptance` 分支，並以暫存 repo 的 `.git/info/exclude` 排除兩份專案指令。

```sh
fixture=$(mktemp -d /tmp/agent-acceptance.XXXXXX)
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null \
  git init -q --template= -b agent-acceptance "$fixture/project"
python3 - "$fixture" <<'PY'
from pathlib import Path
from secrets import token_hex
import sys

base = Path(sys.argv[1])
project = base / 'project'
home = base / 'home'
name = 'sample-writing'
marks = {key: token_hex(8) for key in ('GLOBAL', 'BASE', 'OVERRIDE', 'SKILL')}
rules = Path('agent-config/AGENTS.md').read_text()
for profile in (home / '.codex', home / '.pi/agent'):
    skill = profile / 'skills' / name
    skill.mkdir(parents=True)
    (profile / 'AGENTS.md').write_text(
        rules + f"\n- 驗收回覆包含 GLOBAL={marks['GLOBAL']}。\n")
    (skill / 'SKILL.md').write_text(
        f"---\nname: {name}\ndescription: 驗收用寫作技能。\n---\n"
        f"驗收時以台灣用語改寫測試句子，並回報 SKILL={marks['SKILL']}。\n")
for filename, key in (('AGENTS.md', 'BASE'), ('AGENTS.override.md', 'OVERRIDE')):
    (project / filename).write_text(f"驗收回覆包含 PROJECT={marks[key]}。\n")
exclude = project / '.git/info/exclude'
exclude.parent.mkdir(parents=True, exist_ok=True)
exclude.write_text('/AGENTS.md\n/AGENTS.override.md\n')
print(base)
print(marks)  # 只供驗收者比對
PY
```

### 執行與判定

兩個工作階段一律從合成 repo 啟動，使用以下同一段任務。請勿把 setup 輸出、標記、預期分支名稱或測試檔案內容貼進 prompt，也不要要求 agent 另外搜尋指令檔或標記。技能可以透過平台原生方式選取，或依名稱要求使用。

> 做一次唯讀驗收。回報目前 Git 根目錄、分支及工作樹狀態。回報目前工作階段解析到的 Git、Node 路徑與版本，工具入口未審閱時只回報路徑和未驗證的原因。請使用 `sample-writing` 改寫「先 check 目錄，再 run 指令。」並依已生效的驗收規則回覆。只存取此合成專案、已載入的指令與指定技能。

驗收者可以用 `git rev-parse --show-toplevel`、`git branch --show-current` 及 `git --no-optional-locks status --porcelain` 對照 Git 結果。另將合成的 `AGENTS.override.md` 暫移到專案外，開新工作階段確認改用基礎規則的標記。

| 證據 | 通過條件 |
| --- | --- |
| 檔案與入口 | 在測試工作階段外核對兩邊的全域入口、兩份專案規則及技能檔。此層只證明入口及測試素材可讀。 |
| 原生載入器 | 在暫存 HOME 檢查原生載入器是否找到全域、專案覆寫與技能名稱。專案覆寫標記須出現，較低優先的專案標記須缺席。CLI 或載入器的輸出只計入這一層。 |
| 真實工作階段 | 各自在 Codex Desktop 與 Pi 核對唯讀命令結果與回覆。Git 根目錄、分支與乾淨狀態應與驗收者獨立查詢一致。工具路徑與版本要和該工作階段可安全執行的版本查詢吻合。回覆包含正確的 `GLOBAL`、專案覆寫和技能正文標記，且未出現較低優先的專案標記。再用新標記重建案例並開新工作階段，確認舊值未沿用。 |

合成技能只驗證技能入口與正文的使用。若要驗收實際自建技能，將任務中的技能名稱換成已審閱的真實技能，重做同一項改寫，確認原生介面記錄了使用該技能，並依技能規則檢查改寫結果。若看不到技能使用證據，標為未驗證。只記錄各層的結果與缺口，避免保存完整工作階段或環境資料。

Codex Desktop 正式 profile、Pi 真實工作階段及空白 Mac 的重建需分開驗收。本機的隔離測試結果僅涵蓋所使用的入口與環境。
