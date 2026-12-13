# PoE2 過濾器自動更新與職業高亮（第一階段設計）

**日期：** 2026-12-13  
**狀態：** 已核准  
**專案位置：** `E:\antigravity\scratch\poe2-helper\`

## 目標與背景

- 解決 Path of Exile 2 遊戲改版後舊過濾器因基底名稱變動而報錯失效的問題。
- 依照遊玩職業、拓荒／終局進度與流派方向（首要情境：暗影刺客拓荒摸索期），自動產出最適合的過濾器並輸出為單一固定檔名 `PoE2_Auto_Active.filter`，讓使用者在遊戲內只需選一次檔案，後續更新或切換流派只要按「重新載入」。
- 作為統一 Windows 桌面工具的第一個分頁，預留結構供後續第二階段（跑章自動小抄）與第三階段（個人流派詞綴快篩）擴充。

## 不做的事（Non-goals）

- 不讀寫遊戲記憶體、不注入、不自動操作遊戲介面點擊重新載入。
- 不覆寫 NeverSink 原本對傳奇（Unique）、高階未鑑定裝備（`UnidentifiedItemTier >= 2`）、通貨、技能寶石或任務物品的規則。
- 不硬編碼容易隨改版失效的個別基底名稱（BaseType），高亮層僅使用 PoE2 1.0 通用物品類別（`Class`）與防禦屬性條件。
- 本階段不含爌肉中文 `.mp3` 音效對應。

## 方案比較與選擇

- **方案 A（已選定）**：NeverSink 官方 GitHub 最新版作為底層 ＋ 頂部通用分類職業高亮層 ＋ 單一固定輸出檔。優點是改版同步最快（目前已驗證支援 `1.0.0a` 七種嚴格度）、不綁舊基底、切換流派極快；取捨為沿用 NeverSink 預設配色與內建音效。
- **方案 B（不選）**：多來源網址下載總管。雖能保留社群作者過濾器，但作者未更新時仍會失效，且無法針對流派細部高亮。
- **方案 C（不選）**：針對現有舊爌肉檔自動修補失效基底與開關 16F/17F。只能硬救舊檔，無法自動取得改版新增物品與新職業基底。

## 技術與環境限制

- Windows 桌面程式，使用本機已安裝的 Python 3.12 與標準函式庫（`tkinter`, `urllib`, `json`, `pathlib`, `threading`, `unittest`），零第三方套件安裝需求。
- 資料來源：`NeverSinkDev/NeverSink-Filter-for-PoE2`（GitHub Releases API 檢查版本，遇限流時退回直接讀取 raw `.filter` 標頭或使用本機快取）。
- 預設輸出路徑：`C:\Users\Yuan\Documents\My Games\Path of Exile 2\PoE2_Auto_Active.filter`（若使用者環境不同可手動指定）。
- 高亮規則僅允許使用已驗證存在於 NeverSink `1.0.0a` 的關鍵字：`Class`, `Rarity`, `UnidentifiedItemTier`, `AreaLevel`, `BaseEvasion`, `BaseEnergyShield`, `BaseArmour`, `SetBorderColor`, `SetFontSize`, `PlayEffect`, `MinimapIcon`。

## 決定事項與留給實作的部分

- **使用者已定**：專案放 `E:\antigravity\scratch\poe2-helper\`；採用方案 A；分三階段（1 過濾器 → 2 跑章小抄 → 3 詞綴快篩）整合於同一工具。
- **實作預設**：
  - 預設職業為「暗影刺客 (Shadow)」、嚴格度 `0-SOFT`、武器方向「拓荒摸索（匕首 + 陷阱）」、勾選「閃避／護盾防具高亮（`AreaLevel <= 65`）」與「拓荒跑速鞋提示」。
  - 內建其餘主要職業預設（遊俠、女巫、僧侶、戰士、傭兵、女術士）與「不額外高亮（純 NeverSink）」選項。
  - 設定存於專案目錄下 `config.json`，NeverSink 底層檔快取於 `cache/`，寫入目標 `.filter` 使用暫存檔原子替換（`os.replace`）。
  - 提供雙擊啟動腳本 `start.bat`。
