# PoE2 終局刷圖助手（第四階段實作計畫）

**對應設計：** `docs/superpowers/specs/2026-12-23-poe2-endgame-helper-design.md`

## 實作任務拆解

### Task 1：設定檔與浮窗前景自動隱藏
- [x] `poe2_helper/config.py`：新增 `overlay_poe_only` 與終局相關預設設定，維持舊版 `config.json` 向下相容。
- [x] `poe2_helper/ui/overlay.py`：新增 `set_auto_hidden`、`is_effectively_visible`、`show_endgame_stats`，並在 `destroy()` 清理排程計時器。
- [x] `poe2_helper/ui/campaign_tab.py`：新增「僅在 PoE2 前景時顯示（切出自動隱藏）」核取方塊、前景輪詢同步、日誌事件轉發與終局浮窗渲染串接。

### Task 2：換界石解析與危險詞綴快篩
- [x] `poe2_helper/item_parser.py`：識別繁中／英文 `換界石` / `Waystones`，解析階級、掉圖、數量、稀有、怪群、復活次數、譫妄％與已汙染狀態，過濾地圖裝置說明文字。
- [x] `data/waystone_mods.json` & `poe2_helper/waystone_checker.py`：建立 14 條繁中／英文禁詞與警戒詞規則庫、評分引擎與 `waystone_settings.json` 原子讀寫。
- [x] `poe2_helper/ui/item_popup.py`：新增 `show_waystone_result` 與紅／黃／綠徽章樣式。
- [x] `poe2_helper/ui/affix_tab.py`：將 `slot_group == "waystone"` 導向換界石檢查器並彈出評分小卡。

### Task 3：日誌擴充、刷圖統計與交易密語提醒
- [x] `poe2_helper/log_watcher.py`：新增 `ZoneEvent.seed`、`WhisperEvent`、`DeathEvent`、`LogPollResult` 與 `poll_events()`，保持 `poll()` 向下相容。
- [x] `poe2_helper/endgame_tracker.py`：實作 `MapSessionTracker`（含同種子傳送門回圖續計、跨日重置、`endgame_stats.json` 持久化）、`TradeWhisperStore`、`QUICK_REPLIES` 與 `play_trade_alert_sound`。
- [x] `poe2_helper/ui/trade_popup.py`：實作右下角點擊穿透交易密語提醒彈窗。

### Task 4：第四分頁「終局刷圖」與主程式整合
- [x] `poe2_helper/ui/endgame_tab.py`：完成刷圖統計表、交易密語列表＋快捷回覆複製、換界石禁詞勾選與測試按鈕。
- [x] `poe2_helper/app.py`：掛載 `EndgameTab` 並串接 `CampaignTab`、`AffixTab` 與設定存檔。

### Task 5：完整單元／整合測試與說明文件更新
- [x] 新增 `tests/test_waystone_checker.py`、`tests/test_endgame_tracker.py`、`tests/test_endgame_ui.py`。
- [x] 擴充 `tests/test_log_watcher.py`、`tests/test_item_parser.py`、`tests/test_config.py`，更新 `tests/test_campaign_ui.py`、`tests/test_affix_ui.py` 的分頁數斷言。
- [x] 執行 `python3 -m unittest discover -s tests -v` 確認全數通過無警告。
- [x] 更新 `readme.txt` 補充第四階段終局刷圖功能使用說明。
