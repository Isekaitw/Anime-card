# Anime Gacha — 介面骨架

本 Repository 目前保留 Anime Gacha 的繁體中文前端介面與頁面導覽，並已清空預設角色資料庫。這是一份等待後續接入資料與玩法設計的 UI skeleton，不是可進行抽取的完整遊戲。

## 保留內容

- 響應式繁體中文介面與主題樣式
- 首頁、召喚大廳、收藏庫、角色圖鑑
- 卡片、統計、搜尋、篩選與對話框的版面
- 本機靜態網站與 GitHub Pages 部署設定

## 已移除／停用

- 所有預設角色資料（`src/data.js` 目前為空陣列）
- 隨機抽取、稀有度權重與保底執行程式
- 每日自動匯入角色資料的程式與 GitHub Actions 工作流程
- 目前抽取按鈕僅保留介面位置並停用，不會產生抽取結果

## 本機預覽

使用支援 ES Modules 的本機靜態伺服器：

```bash
python -m http.server 8000
```

瀏覽 http://localhost:8000

## 專案結構

```text
index.html
styles.css
src/
  app.js       # 介面導覽、空資料狀態與頁面渲染
  data.js      # 空角色資料庫，等待日後填入
  storage.js   # 本機介面示範狀態
.github/workflows/
  pages.yml    # GitHub Pages 部署
```

## 後續接入資料

新增角色前，請先確認資料來源條款與角色素材授權。可以在 `src/data.js` 中加入經審核的角色資料；目前不會自動抓取或覆寫這份空資料。

## License

程式碼授權尚未指定。第三方資料與圖片各自依其來源授權。
