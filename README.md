# Anime Gacha — 介面骨架

本 Repository 保留 Anime Gacha 的繁體中文前端介面與頁面導覽，角色資料庫從空白開始。這是一份等待資料與後續功能接入的 UI skeleton；隨機抽取功能目前沒有啟用。

## 保留內容

- 響應式繁體中文介面與主題樣式
- 首頁、召喚大廳、收藏庫、角色圖鑑
- 卡片、統計、搜尋、篩選與對話框版面
- GitHub Pages 部署設定

## 每日角色資料更新

- GitHub Actions 每天 UTC 04:17（台灣時間 12:17）執行一次。
- 每次最多新增一筆角色百科資料，不會一次匯入整批資料。
- 資料來源為 Wikidata Query Service；每筆資料會保留 Wikidata 條目連結。
- 若當天查不到新的合適資料，資料庫保持不變，不會重複加入舊角色。
- 也可以到 **Actions → Add one character daily → Run workflow** 手動執行。
- 更新後會在同一個工作流程重新部署 GitHub Pages。
- 這項自動更新只維護角色圖鑑資料，不會啟用抽卡或隨機玩法。

程式位置：
- `scripts/add_one_character.py`：查詢並新增一筆資料。
- `.github/workflows/daily-character.yml`：每日排程及部署。
- `src/data.js`：角色資料庫。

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
