# Anime Gacha — 介面骨架

本 Repository 保留繁體中文角色圖鑑介面與頁面導覽。角色百科資料由 GitHub Actions 定期從 Wikidata 同步；隨機抽取功能目前沒有啟用。

## 角色資料同步

- 每週一 UTC 04:17（台灣時間 12:17）執行一次。
- 第一次成功執行時，分頁匯入符合條件的完整角色資料庫。
- 後續每週只查詢最近一次成功同步後有修改的 Wikidata 角色條目，並以角色 QID 比對資料庫。
- 已存在的角色不會再次加入，也不會覆蓋既有資料；只新增資料庫中沒有的角色。
- 同步時間會記錄在 `src/data.js` 的 `LAST_SYNC`，以便下週接續查詢。
- 如果查詢失敗，或首次匯入沒有取得有效資料，既有資料庫不會被覆蓋。
- 每筆資料保留 Wikidata 條目連結；不自動下載角色圖片或原作美術。
- 新資料提交後會自動重新部署 GitHub Pages。
- 可到 **Actions → Weekly character catalogue sync → Run workflow** 手動執行。

目前收錄範圍是 Wikidata 中有角色類型、且有「出現於作品」關聯，作品分類為動畫（anime）或漫畫（manga）的條目。這不是全網完整資料庫，是否收錄新番角色取決於 Wikidata 是否已建立及更新相應條目。

程式位置：
- `scripts/add_one_character.py`：首次全量匯入，之後每週增量同步。
- `.github/workflows/daily-character.yml`：每週排程及部署。
- `src/data.js`：角色資料庫及上次同步時間。

## 保留的介面

- 首頁、召喚大廳、收藏庫、角色圖鑑
- 卡片、統計、搜尋、篩選與對話框版面
- GitHub Pages 部署設定

角色資料同步只維護圖鑑，不會啟用隨機抽取或付費功能。

## 本機預覽

```bash
python -m http.server 8000
```

瀏覽 http://localhost:8000

## 資料來源與授權

Wikidata 的結構化資料以 CC0 公眾領域貢獻方式提供。角色名稱、作品名稱及描述會保留來源條目連結。角色圖像、商標及原作美術不會自動下載或複製；加入素材前仍須另行確認授權。

- https://www.wikidata.org/wiki/Wikidata:Data_access
- https://www.wikidata.org/wiki/Wikidata:Licensing
- https://query.wikidata.org/

## License

程式碼授權尚未指定。第三方資料與圖片各自依其來源授權。
