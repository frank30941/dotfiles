# 來源與設計取捨

來源整理日期：2026-09-20。以下記錄採用的概念與調整理由，供維護時查閱；不是寫作時的額外工作清單。授權查核結論與重用條件見[第三方授權聲明](third-party-notices.md)。

## 技術寫作來源

### 1. Andrew Etter 演講：Modern Technical Writing（Sarah Maddox 筆記）

參考 [Sarah Maddox 於 2016 年記錄的演講筆記](https://ffeathers.wordpress.com/2016/11/19/modern-technical-writing/)。這是她參加 Andrew Etter 演講後留下的第一手紀錄，本 skill 的採用範圍限於筆記中明確記載的內容。

採用理解題材與讀者、使用輕量標記，以及持續維護文件的方向，分別用於讀者定位、素材查核、Markdown 預設及避免重複維護內容。演講涉及工具與出版流程的建議，不擴張成建置文件網站或發布文章的要求；其他指南的句法建議也不歸給這場演講。

### 2. 阮一峰：中文技術文檔的寫作規範

讀取了[文本](https://github.com/ruanyf/document-style-guide/blob/master/docs/text.md)、[段落](https://github.com/ruanyf/document-style-guide/blob/master/docs/paragraph.md)、[標題](https://github.com/ruanyf/document-style-guide/blob/master/docs/title.md)、[數值](https://github.com/ruanyf/document-style-guide/blob/master/docs/number.md)與[標點](https://github.com/ruanyf/document-style-guide/blob/master/docs/marks.md)。

採用清楚的指代、段落中心、標題層級、混排一致性與數值語意。句長、行數及標題深度改為編輯判斷，不沿用硬性上限；引號與詞彙改採台灣慣例。

### 3. yuluo-yx：chinese-document-writing

讀取了 [SKILL.md](https://github.com/yuluo-yx/skills/blob/main/chinese-document-writing/SKILL.md) 與 [style-rules.md](https://github.com/yuluo-yx/skills/blob/main/chinese-document-writing/references/style-rules.md)。

採用先辨認文體、讀者任務與前置條件的方式，以及把規則放在可按需查閱的參考文件。其風格規則整理自阮一峰，不視為另一份獨立佐證。

未沿用簡體中文預設、固定文章模板及多份重複清單。對「材料不完整仍交付正式文件」的要求，改為交付有依據的部分並明示缺口，避免催生虛構細節。

### 4. danyuchn：ISO 24495 skill 的中文技巧

讀取了 [chinese-techniques.md](https://github.com/danyuchn/iso-24495-skill/blob/master/references/chinese-techniques.md)。

採用讀者導向、容易查找、清楚理解與能夠運用的評估方向，以及去除公文腔、條件先行、明確指代、保留真實不確定性的手法。

這份中文技巧是該專案的實作解讀，不是 ISO 標準原文。原文也明示數字門檻是自訂警戒線。針對技術讀者，術語與英文依熟悉度保留；不要求每個英文詞附解釋，也不要求所有文章都以操作指示收尾。

### 5. kirinlin：tw-writing

讀取了[專案介紹](https://github.com/kirinlin/tw-writing)與 [SKILL.md](https://github.com/kirinlin/tw-writing/blob/main/SKILL.md)。

採用台灣用語、同形異義詞、混排、原始識別字及規範強度的區分，並以技術與語意正確優先。只保留容易造成實際誤解的用詞例子。

未移植完整 29 節、六輪固定編修或外部檢查工具依賴；它們對每篇文章的收益不同。也不把「可能」「部分」等詞機械列為禁用詞。

### 6. ArdaYILDIZ-DEV：professional-english-writer

讀取了 [SKILL.md](https://github.com/ArdaYILDIZ-DEV/pi-skills-public/blob/main/professional-english-writer/SKILL.md)、[professional-register.md](https://github.com/ArdaYILDIZ-DEV/pi-skills-public/blob/main/professional-english-writer/references/professional-register.md) 與 [calibration-examples.md](https://github.com/ArdaYILDIZ-DEV/pi-skills-public/blob/main/professional-english-writer/examples/calibration-examples.md)。

採用依情境修正的方式：明確呈現動作者與動作，以已知行為取代空泛評價，刪除裝飾性對比與重複結語，並保留已經自然清楚的句子。具體化不能創造原文沒有的原因、機制或成果；保留術語精確性，也不把詞彙與句型當成判定 AI 作者的證據。

另借鏡依溝通場合選擇語氣，以及指涉清楚時共用主詞或使用代名詞的做法。原來源主要面向職場溝通；本 skill 將其延伸為中文技術解說與 API 規格的文體區分，補上本地撰寫的上傳流程對照範例，不移植或翻譯上游範例，也不把所有技術文件改成聊天口吻。

針對本 skill 的中文情境，另將使用者指出的名詞堆疊與生硬縮寫整理成具體表達範例。這是本地延伸，不宣稱英文來源直接規範 Redis 或中文譯詞。未移植英文縮約形式、土耳其語翻譯規則、職場訊息模板或每次強制讀取多份參考的流程。

### 7. leter：zh-tech-writing

讀取了 [README](https://github.com/leter/zh-tech-writing)、[SKILL.md](https://github.com/leter/zh-tech-writing/blob/HEAD/skills/zh-tech-writing/SKILL.md)、[typography.md](https://github.com/leter/zh-tech-writing/blob/HEAD/skills/zh-tech-writing/references/typography.md) 與 [manual-structure.md](https://github.com/leter/zh-tech-writing/blob/HEAD/skills/zh-tech-writing/references/manual-structure.md)。

採用具體的表達模式清單、依「原句、建議改寫、理由」交付審校意見，以及以段落保留因果與轉折關係的方向。其句子、段落與排版規則也整理自阮一峰，不視為另一份獨立佐證。

本 skill 將「AI 腔清單」整理為按需載入的[判斷清單](style-patterns.md)，補上修改條件、保留條件與完整範例。清單用來找出需要判斷的位置，不以全文沒有命中作為完成標準，也不拿來判定作者身分。未沿用固定字數、行數、標點配額、強制清除句型、autocorrect 自動修正流程或產品手冊目錄模板。

## Skill 設計依據

- [OpenAI：GPT-6 Astra Model Guidance](https://developers.openai.com/api/docs/guides/latest-model)：指引須與任務範圍一致，避免含糊或衝突的要求造成無謂停頓；明示需要的文風，以相稱的驗證完成工作。
- [Eric Provencher：Rethinking skills and prompts for GPT-6 Astra](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra)：描述精準而簡短；依情境揭露細節；用決策條件取代過度細密的行程表；說清何時完成。

對應設計：描述限於文章、設計文件與程式碼註解的寫作或編修任務；核心檔保留寫作取捨；格式與註解細節按需讀取；來源文件只供維護。省略固定章節數、字數門檻、強制多輪檢查、寫作前的例行問卷與不必要的工具依賴。完成條件是滿足讀者需要、語意保留且缺口可見。
