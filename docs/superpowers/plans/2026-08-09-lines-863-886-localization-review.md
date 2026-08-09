# 第 863–886 行漢化校對實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 完整校對翻譯快取第 863–886 行，並讓術語規則、翻譯快取與 Better Questing 成品保持一致。

**Architecture:** `scripts/quest_terminology_zh_tw.py` 保存可重複套用的術語決策，`scripts/quest_zh_tw_cache.json` 保存逐句人工審定譯文，`translation/betterquesting/DefaultQuests.json` 是玩家實際安裝的任務成品。先以小型斷言鎖定三個核心術語，再更新逐句譯文，最後使用現有稽核器比對英文原檔、快取與成品。

**Tech Stack:** Python 3、JSON、Better Questing 2.3.234、Minecraft 1.10.2 格式碼、PowerShell、`rg`

## Global Constraints

- 使用臺灣繁體中文及 Minecraft 慣用譯名。
- 不修改 `original/`、任務 ID、物品 ID、NBT、獎勵、依賴關係或數值設定。
- 保留每個來源字串的 Minecraft `§` 格式碼順序、換行數量及開頭／結尾空白。
- Better Questing JSON 保持 UTF-8 且必須能正常解析。
- 範圍外只同步本次已確認的術語，不擴大為全專案重譯。
- 禁用玩家可見譯文：「心之罐」、「火焰防護內襯」及將 `Dragon Flight` 譯為「龍之飛行」。

---

### Task 1: 鎖定核心術語與可重複校正規則

**Files:**
- Modify: `scripts/quest_terminology_zh_tw.py:247-338,594-970,1460-1545`
- Modify: `scripts/quest_english_terms.md:8-55`

**Interfaces:**
- Consumes: 英文來源字串與既有 `polish_quest_terminology(text: str) -> str`。
- Produces: `Heart Cannister`、`Fire Protection`、`Dragon Flight` 及舊中文誤譯的固定正規化結果，供快取正規化與後續翻譯使用。

- [ ] **Step 1: 執行核心術語斷言，確認目前會失敗**

```powershell
python -c "import sys; sys.path.insert(0, 'scripts'); from quest_terminology_zh_tw import polish_quest_terminology as p; assert p('Heart Cannister') == '心之容器'; assert p('Fire Protection') == '火焰保護'; assert p('Dragon Flight') == '龍族軍團'; assert p('心之罐') == '心之容器'; assert p('龍之飛行') == '龍族軍團'"
```

Expected: `AssertionError`，因為目前分別產生或保留「心之罐」、「火焰防護」與「龍之飛行」。

- [ ] **Step 2: 更新術語取代與舊譯清理規則**

在 `TERM_REPLACEMENTS` 中加入或改成下列精確映射；複數與原文拼錯的雙 `n` 都要涵蓋：

```python
    ("Heart Cannisters", "心之容器"),
    ("Heart Cannister", "心之容器"),
    ("Heart Canisters", "心之容器"),
    ("Heart Canister", "心之容器"),
    ("Fire Protection", "火焰保護"),
    ("Dragon Flight", "龍族軍團"),
```

在 `TEXT_CLEANUPS` 加入舊中文譯名的安全替換：

```python
    ("心之罐", "心之容器"),
    ("火焰防護", "火焰保護"),
    ("龍之飛行", "龍族軍團"),
```

同步修改 `SOURCE_STARTS_CORRECTIONS` 與 `SOURCE_CONTAINS_CORRECTIONS` 中談到 Heart Crystals／Heart Cannisters 的既有中文句子：使用「心之容器」，並把「將 9 個心之水晶合成 1 個罐」改為「將 9 個心之水晶合成 1 個心之容器」。

- [ ] **Step 3: 更新人工術語紀錄**

在 `scripts/quest_english_terms.md` 的「已漢化術語」表加入：

```markdown
| Heart Canister / Heart Cannister | 心之容器 | Scaling Health 物品；任務原文多處將 `Canister` 拼成 `Cannister` |
| Fire Protection | 火焰保護 | Minecraft 附魔；本段法師長袍實際為火焰保護 I |
| Dragon Flight | 龍族軍團 | 故事中的泰坦組織，不按字面譯為「龍之飛行」 |
```

- [ ] **Step 4: 重新執行核心術語斷言**

```powershell
python -c "import sys; sys.path.insert(0, 'scripts'); from quest_terminology_zh_tw import polish_quest_terminology as p; assert p('Heart Cannister') == '心之容器'; assert p('Fire Protection') == '火焰保護'; assert p('Dragon Flight') == '龍族軍團'; assert p('心之罐') == '心之容器'; assert p('龍之飛行') == '龍族軍團'"
```

Expected: exit code 0，沒有輸出。

- [ ] **Step 5: 檢查 Python 語法並提交術語規則**

```powershell
python -m py_compile scripts\quest_terminology_zh_tw.py
git diff --check
git add scripts/quest_terminology_zh_tw.py scripts/quest_english_terms.md
git commit -m "fix: standardize class quest terminology"
```

Expected: Python 編譯與 `git diff --check` 均成功，提交只包含術語規則與術語紀錄。

---

### Task 2: 校對第 863–886 行並同步任務成品

**Files:**
- Modify: `scripts/quest_zh_tw_cache.json:863-886`
- Modify: `scripts/quest_zh_tw_cache.json` 中相同術語的其他譯文
- Modify: `translation/betterquesting/DefaultQuests.json:47379-48509`
- Modify: `translation/betterquesting/DefaultQuests.json` 中相同術語的其他玩家可見文字
- Verify: `translation/betterquesting/resources/craftofthetitans/DefaultQuests.json`

**Interfaces:**
- Consumes: Task 1 的術語映射，以及 `original/betterquesting/DefaultQuests.json` 的英文 `name`／`desc`。
- Produces: 快取與主要 Better Questing 成品的一對一相同譯文；`audit_quest_translations.py --books` 應回報 0 個 mismatch。

- [ ] **Step 1: 執行禁用舊譯檢查，確認目前會失敗**

```powershell
python -c "from pathlib import Path; paths=[Path('scripts/quest_zh_tw_cache.json'),Path('translation/betterquesting/DefaultQuests.json')]; text='\n'.join(p.read_text(encoding='utf-8') for p in paths); banned=['心之罐','火焰防護內襯','龍之飛行']; found=[term for term in banned if term in text]; assert not found, found"
```

Expected: `AssertionError`，列出三個舊譯。

- [ ] **Step 2: 以人工審定譯文更新快取第 863–886 行**

行 864、866、868、870、873、876、879、881、883、885 的短標題維持不變。其餘目標值逐字改成下列內容：

```text
863 你走近 Brahemic 時，他異常沉默冷峻，幾乎不願與你交戰，彷彿早已認輸。只有自尊還驅使他勉強應戰；你從他的眼中看出，他會給你此行所求——§6死亡或榮耀§f。當劍刺入他的心臟時，你分辨不出他最後一口氣中帶著的是憤怒，還是悔恨。某種直覺告訴你，是後者……

§a這場冒險原是為了揭開一段充滿欺瞞與背叛的精彩故事，結束後卻莫名讓你感到心力交瘁。你忍不住想：如果 Brahemic 與他的龍族軍團沒有背叛舊日諸神，這個宇宙是否會截然不同？還會有戰爭與飢荒嗎？你還會遠離家人，在這片被神遺棄的陌生土地上四處蒐集資源嗎？  


865 你自幼修習戰鬥技藝，成為故鄉最強大的戰士之一，同輩早已無法成為你的對手。為踏上這趟旅程，你帶來了可靠的黑曜石護甲與武器；體能訓練也讓你額外獲得一個用來強化生命的§6心之容器。

867 你一直是魔法技藝的高材生，現在要用這些本領征服這片新土地。你的法師長袍全套附有§a火焰保護 I§f附魔，能抵禦惱人的火元素，並帶有兩個法術。§6「回復」§f會在短時間內恢復生命；§6「火閃」§f則是初階攻擊法術，適合在近身交戰前先削減敵人的生命值。  

使用法術越頻繁，Magica 能力提升得越快，讓你獲得更多魔力，並能施放更多、更高階的法術。

869 故鄉當局花了 6 週才在喜馬拉雅山找到你，懇求你協助這項任務。過去 18 個月，你一直在那裡追蹤野生雪怪，只為最後一搏，找出地球上足以帶來挑戰的獵物。當局一提到你將面對的強敵，你二話不說便答應了。你帶上皮革迷彩裝備與可靠的§a紅石弓，帶有衝擊 V 附魔§f；只要敵人撐過第一箭，也會被擊飛老遠。你還準備了§6各式陷阱來保護行動基地§f。

871 機器更可靠，誰還需要護甲？你的解難能力與巧思，讓你成為這項任務招募名單上的頭號人選。臨機應變並打造求生工具，正是工程師的強項。在你熟悉的眾多裝置中，§6太陽能砲塔防禦系統§f是最令你自豪的作品。它能以鵝卵石、泥土、黏土及其他「廉價」物品作為彈藥。§f強化石則能協助你及早保護基地，或蓋一座地堡，在血月期間固守其中。

872 在 Craft of the Titans 中，你扮演一名現代開拓者，被派往陌生土地，替飽受戰火蹂躪的故鄉取得資源。這片土地危機四伏，而位居威脅頂點的正是泰坦。這些 Boss 生物統治著多個維度，包括深淵荒原、主世界、地獄與終界。你因為在所屬專業領域具備無人能及的本領，才獲選踏上這趟旅程。  

§6選擇最符合自身專長的職業，就能獲得一套適合該職業的工具。

874 你不接受任何工具、護甲或物資，是個打從心底的純粹主義者。

875 泥土轉接器是冒險初期清理基地用地的絕佳工具。它會鋪出一片 50×50×4 的大型平坦泥土地，並清除其上方 25 格內的一切。使用前務必仔細劃定位置；若清理範圍太靠近想保留的建築，建築也會遭到摧毀。每個泥土轉接器只能使用 4 次，而且無法合成，請謹慎使用。

877 你自幼修習戰鬥技藝，成為故鄉最強大的戰士之一，同輩早已無法成為你的對手。為踏上這趟旅程，你帶來了可靠的黑曜石護甲與武器；體能訓練也讓你額外獲得一個用來強化生命的§6「心之容器」。

878 多個模組整合在一起時，內容難免有所重疊。為了讓同類礦物能跨模組通用，各模組會把它們登錄到稱為「礦物辭典」的共通群組；但這套機制偶爾仍會造成些微差異。§b鍛造辭典可以把物品轉換成同一礦物辭典群組中的其他版本。§f例如，手上有 IC2 銅錠，但配方指定匠魂銅錠時，這本辭典就能替你轉換。按「V」鍵可以切換不需外部供能的強化模式；若按鍵無效，請檢查按鍵設定。  
§a

880 你一直是魔法技藝的高材生，現在要用這些本領征服這片新土地。你的法師長袍全套附有§a火焰保護 I§f附魔，能抵禦惱人的火元素，並帶有兩個法術。§6「回復」§f會在短時間內恢復生命。
§6「火閃」§f則是初階攻擊法術。使用法術越頻繁，Magica 能力提升得越快，讓你獲得更多魔力，並能施放更多、更高階的法術。

882 故鄉當局花了 6 週才在喜馬拉雅山找到你。過去 18 個月，你一直在那裡追蹤野生雪怪，只為最後一搏，找出地球上足以帶來挑戰的獵物。當局一提到你將面對的強敵，你二話不說便答應了。你帶上皮革迷彩裝備、可靠的§a紅石弓§f與皮革護甲；當然，一名獵人又怎麼能少了寵物搭檔？

884 機器更可靠，誰還需要護甲？你的解難能力與巧思，讓你成為這項任務招募名單上的頭號人選。臨機應變並打造求生工具，正是工程師的強項。在你熟悉的眾多裝置中，§6太陽能砲塔防禦系統§f是最令你自豪的作品。它能以鵝卵石、泥土、黏土及其他「廉價」物品作為彈藥。§f強化石則能協助你及早保護基地，或蓋一座地堡，在血月期間固守其中。

886 你沒有帶任何工具，因為你與大自然合而為一。
```

JSON 中的實際換行以 `\n` 表示；不得把上述展示用的空行誤當成額外換行。

- [ ] **Step 3: 同步主要 Better Questing 成品**

在 `translation/betterquesting/DefaultQuests.json` 中，依英文原檔的相同 `desc` 路徑套用 Step 2 的目標值。職業介紹有兩組近似但不同的來源字串；不得只修改第一組。確認任務 ID 837–850 的 `name`、`desc` 以外資料完全不變。

另外同步範圍外的相同術語：

```text
心之罐 → 心之容器
將 9 個心之水晶合成 1 個罐 → 將 9 個心之水晶合成 1 個心之容器
火焰防護 → 火焰保護
龍之飛行 → 龍族軍團
```

只替換玩家可見的翻譯值，不修改英文 `original/`。

確認資源副本沒有這批來源字串，因此不需要修改：

```powershell
rg -n "Heart Cannister|Dragon Flight|Fire Protection" original\betterquesting\resources\craftofthetitans\DefaultQuests.json translation\betterquesting\resources\craftofthetitans\DefaultQuests.json
```

Expected: 沒有結果。

- [ ] **Step 4: 檢查快取與成品是否一致**

```powershell
python scripts\audit_quest_translations.py --books
```

Expected:

```text
book_cache_mismatches=0
book_uncached_english=0
```

- [ ] **Step 5: 重新執行禁用舊譯與格式斷言**

```powershell
python -c "from pathlib import Path; paths=[Path('scripts/quest_zh_tw_cache.json'),Path('translation/betterquesting/DefaultQuests.json')]; text='\n'.join(p.read_text(encoding='utf-8') for p in paths); banned=['心之罐','火焰防護內襯','龍之飛行']; found=[term for term in banned if term in text]; assert not found, found"
python scripts\audit_quest_translations.py --format
python scripts\audit_quest_translations.py --newline
```

Expected: 禁用詞斷言成功，`format_mismatches=0`，`newline_mismatches=0`。

- [ ] **Step 6: 提交校對成品**

```powershell
git diff --check
git add scripts/quest_zh_tw_cache.json translation/betterquesting/DefaultQuests.json
git commit -m "fix: proofread class quest localization"
```

Expected: 提交只包含快取與主要 Better Questing 成品的玩家可見譯文。

---

### Task 3: 完整驗證與人工複核

**Files:**
- Verify: `scripts/quest_terminology_zh_tw.py`
- Verify: `scripts/quest_english_terms.md`
- Verify: `scripts/quest_zh_tw_cache.json`
- Verify: `translation/betterquesting/DefaultQuests.json`
- Verify: `dist/craft-of-the-titans-1.30-zh-tw.zip`

**Interfaces:**
- Consumes: Task 1 與 Task 2 的完整變更。
- Produces: 通過所有稽核的可安裝 ZIP、SHA-256，以及可供人工審閱的聚焦差異。

- [ ] **Step 1: 執行完整專案驗證與打包**

```powershell
python scripts\validate_project.py
```

Expected: 三輪任務稽核均為 0 個錯誤，所有翻譯 JSON 可解析，Enchiridion 編碼與結構檢查通過，最後顯示 `Validation passed`。

- [ ] **Step 2: 複核沒有非文字資料變更**

```powershell
git diff HEAD~2 --stat
git diff HEAD~2 -- original
git diff HEAD~2 -- scripts/quest_terminology_zh_tw.py scripts/quest_english_terms.md scripts/quest_zh_tw_cache.json translation/betterquesting/DefaultQuests.json
```

Expected: `original/` 無差異；其餘差異只包含已確認的術語規則、術語紀錄、快取目標值及 `name`／`desc` 玩家可見文字。

- [ ] **Step 3: 最終搜尋與狀態檢查**

```powershell
rg -n "心之罐|火焰防護內襯|龍之飛行" scripts translation
git status --short
```

Expected: `rg` 沒有結果；工作樹只可能包含 `validate_project.py` 重新建立的 `dist/` 成品，且不得有未提交的來源檔變更。
