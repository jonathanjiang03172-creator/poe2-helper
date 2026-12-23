# PoE2 終局刷圖助手（第四階段設計）

**日期：** 2026-12-23  
**狀態：** 已核准  
**專案位置：** `E:\antigravity\scratch\poe2-helper\`

## 目標與背景

- 延續前三個階段「零第三方依賴、純 Python/Tkinter/Win32、唯讀 `Client.txt` 與剪貼簿、嚴守 GGG 服務條款」的設計原則，將工具從拓荒延伸至終局刷圖（Endgame）。
- 解決終局刷圖最核心的四個痛點：
  1. **切出遊戲自動隱藏浮窗**：切到瀏覽器查攻略或回 Discord 時，角落浮窗自動隱藏；切回 PoE2 或按 `F8` 解鎖拖曳時自動顯示。
  2. **換界石（Waystone）危險詞綴快篩**：在遊戲對換界石按 `Ctrl+C`，直接由現有游標小卡顯示「⛔ 危險（含禁詞）／⚠ 注意／✓ 安全可刷」、掉圖／數量／稀有／怪群／復活次數／譫妄％ 與命中禁詞明細。
  3. **刷圖計時器與效率統計**：復用現有 `Client.txt` 監聽器追蹤 `Map*` / `Hideout*` 進出與死亡事件，統計本場耗時、今日已刷張數、平均耗時、藏身處停留佔比與死亡次數，並於進入終局區域時自動把角落浮窗切換為「刷圖計時模式」。
  4. **交易密語提醒與快捷回覆**：監聽 `Client.txt` 的 `@From` / `@來自` 交易密語，收到時播放 Windows 提示音並彈出點擊穿透提醒卡（顯示買家、物品、開價、倉庫頁座標），於分頁提供一鍵複製 `@買家 快捷回覆` 到剪貼簿（不自動送出按鍵，完全合規）。

## 方案與取捨

- **共用 `ClientLogWatcher`（已選定）**：由 `CampaignTab` 統一輪詢 `Client.txt`（透過 `poll_events()` 一次回傳區域切換、密語與死亡事件），並轉發給 `EndgameTab`，避免重複讀檔或檔案位移不同步；初次掃描 (`is_initial_scan=True`) 只更新目前區域，不對歷史紀錄重播交易音效或重複累計死亡。
- **同種子傳送門回圖不重複計數**：擷取 `Generating level N area "..." with seed S` 的 `seed`，若從地圖回藏身處整理裝備再傳回同一張圖（相同 `area_id` 與 `seed`），接續同一場計時而非誤算兩張圖。
- **換界石整合進現有 `Ctrl+C` 小卡**：使用者無須記新熱鍵，對裝備按 `Ctrl+C` 跑流派詞綴評分，對換界石按 `Ctrl+C` 自動走危險詞綴快篩。

## 核心規格

1. **設定與浮窗自動隱藏 (`config.py`, `ui/overlay.py`, `ui/campaign_tab.py`)**：新增 `overlay_poe_only`、`endgame_overlay_enabled`、`waystone_check_enabled`、`trade_alert_enabled`、`trade_alert_sound`、`trade_popup_seconds`。`CampaignOverlay` 區分使用者開關 (`F7`) 與前景自動隱藏狀態，解鎖拖曳 (`F8`) 時永遠可見。
2. **換界石解析與禁詞引擎 (`item_parser.py`, `data/waystone_mods.json`, `waystone_checker.py`, `ui/item_popup.py`)**：支援繁中／英文換界石屬性（階級、掉圖機率、數量、稀有度、怪群、復活次數、譫妄％、已汙染）與 14 條常見危險／警戒詞綴規則，自訂勾選存於 `waystone_settings.json`。
3. **日誌解析與終局統計 (`log_watcher.py`, `endgame_tracker.py`, `ui/trade_popup.py`)**：擴充 `ZoneEvent.seed`、`WhisperEvent`（自動解析繁中／英文交易密語與倉庫頁座標）、`DeathEvent`；`MapSessionTracker` 每日紀錄存於 `endgame_stats.json` 並支援跨日自動歸零。
4. **第四分頁「終局刷圖」(`ui/endgame_tab.py`, `app.py`)**：整合刷圖統計與近期紀錄、交易密語列表與快捷回覆複製列、換界石危險詞綴勾選與剪貼簿測試。
