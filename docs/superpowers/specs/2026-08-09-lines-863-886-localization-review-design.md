# 第 863–886 行漢化校對設計

## 目標

校對 `scripts/quest_zh_tw_cache.json` 第 863–886 行的職業介紹與相鄰劇情文字，使譯文符合臺灣繁體中文、Minecraft 慣用譯名及實際任務獎勵內容，同時維持 Better Questing 資料結構與顯示格式。

## 校對範圍

- 逐句校對快取第 863–886 行的譯文，包括術語、語意、語氣及中文流暢度。
- 修正上述譯文對應的 Better Questing 任務成品。
- 相同英文來源或相同術語出現在範圍外時，只做必要的一致性同步，不擴大為全專案重譯。
- 不修改英文原檔、任務 ID、物品 ID、NBT、獎勵、依賴關係或其他遊戲設定。

## 用詞與內容決策

- `Heart Cannister`、`Heart Canister` 及明顯拼字變體統一譯為「心之容器」。
- 法師長袍的獎勵 NBT 使用 Minecraft 附魔 ID 1、等級 1，因此描述為「附有§a火焰保護 I§f附魔」，不使用「火焰防護內襯」。
- 第 867 行雖寫成 `Launch`，實際任務獎勵與另一份職業介紹均為回復法術；玩家可見敘述以實際獎勵為準，改為「回復」。
- `Punch V` 依 Minecraft 慣用譯名寫成「§a衝擊 V§f附魔」。
- `Dragon Flight` 是有階級與成員的故事組織，統一譯為「龍族軍團」，不使用字面誤譯「龍之飛行」。
- `Obsidian Armor`、`Leather Armor`、`Redstone Bow`、`Reinforced Stone`、維度名稱及方塊名稱，沿用專案中已正確且一致的臺灣用語；若句中語法不自然，調整句型而不改變物品指涉。
- 修正「大地生物」等誤譯，以及贅字、直譯語序與不符合臺灣繁體中文的敘事表達。
- 保留角色名、模組名及已記錄為保留英文的專名。

## 同步位置

校正結果需要同步至：

- `scripts/quest_zh_tw_cache.json`
- `scripts/quest_terminology_zh_tw.py`
- `scripts/quest_english_terms.md`（若術語紀錄需要更新）
- `translation/betterquesting/DefaultQuests.json`
- `translation/betterquesting/resources/craftofthetitans/DefaultQuests.json`（僅在存在相同英文來源時更新）

兩份 Better Questing 成品都要檢查；若存在相同英文來源，必須使用相同譯文。目前第 863–886 行的職業任務只存在於主要的 `DefaultQuests.json`。

## 格式與安全條件

- Minecraft `§` 格式碼及順序不得改變。
- 保留英文原文所需的換行數量及開頭／結尾空白。
- JSON 必須保持有效；只修改玩家可見的 `name` 與 `desc` 值。
- 翻譯快取、術語規則及任務成品不得互相矛盾。

## 驗證

實作完成後執行 `python scripts/validate_project.py`。驗收條件如下：

- 專案驗證及打包成功。
- 快取不一致、格式碼錯誤、換行錯誤與 JSON 解析錯誤皆為 0。
- 專案中不再有「心之罐」、「火焰防護內襯」或將 `Dragon Flight` 譯為「龍之飛行」的玩家可見文字。
- 第 863–886 行對應譯文逐句人工複核完成，且不引入新的未記錄英文片段。
