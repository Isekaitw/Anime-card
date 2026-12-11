# Anime Gacha — 介面骨架

本 Repository 保留繁體中文角色圖鑑介面與頁面導覽。角色百科資料由每日 GitHub Actions 工作流程從 Wikidata 全量同步；隨機抽取功能目前沒有啟用。

## 每日全量角色資料更新

- 每天 UTC 04:17（台灣時間 12:17）執行一次。
- 第一次執行會抓取符合條件的全部角色資料；之後每天也會重新查詢並完整替換本機角色資料庫，以納入 Wikidata 新增或修正的資料。
- 範圍是 Wikidata 中有角色類型、且有「出現於作品」關聯，作品分類為動畫（anime）或漫畫（manga）的條目；不是全網所有動漫角色，資料完整度取決於 Wikidata 的收錄情況。
- 使用分頁查詢，逐頁抓取；只有全部頁面成功且結果非空時才替換資料庫。若查詢失敗或結果為空，保留上一版資料。
- 每筆資料保留 Wikidata 條目連結；不自動下載角色圖片或原作美術。
- 更新後自動重新部署 GitHub Pages。
- 可到 **Actions → Refresh full character catalogue daily → Run workflow** 手動執行。

程式位置：
- `scripts/add_one_character.py`：分頁全量查詢並重建角色資料。
- `.github/workflows/daily-character.yml`：每日排程及部署。
- `src/data.js`：自動產生的角色資料庫。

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
