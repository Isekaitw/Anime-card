# Anime Gacha

免費動漫角色收藏抽卡遊戲。此 Repository 已由原本的 Sweet Potato 投擲遊戲轉為 Anime Gacha 原型。

## 目前功能

- 響應式繁體中文介面
- 首頁、召喚大廳、收藏庫、角色圖鑑
- 單抽與十連抽
- UR / SSR / SR / R / N 稀有度與公開機率
- 100 抽 UR 保底
- 重複角色轉換收藏碎片
- 每日登入獎勵
- 搜尋、稀有度篩選、收藏排序
- 使用 localStorage 保存本機示範進度
- GitHub Pages 自動部署
- GitHub Actions 每日自動更新角色文字資料

## 本機執行

使用支援 ES Modules 的本機靜態伺服器，例如：

```bash
python -m http.server 8000
```

瀏覽 http://localhost:8000

## 自動更新角色資料

資料匯入程式位於 `scripts/update_characters.py`，使用 Wikidata Query Service 讀取角色名稱、作品名稱與可用的簡介，產生 `src/data.js`。

- GitHub Actions 每天 UTC 04:17 自動執行一次。
- 也可以在 GitHub 專案的 **Actions → Refresh anime character data → Run workflow** 手動執行。
- 只有資料有變更時才會提交到 `main`；Pages 工作流程會接著重新部署。
- 若來源暫時無法使用或有效資料不足，匯入程式會失敗並保留現有資料，不會用空資料覆蓋卡池。
- 目前只匯入文字欄位，不下載角色圖片；卡面使用遊戲自行繪製的 CSS 漸層。
- 稀有度是遊戲內依資料排序產生的分類，不代表原作設定或任何官方排名。

### 資料來源與使用條件

本專案使用 Wikidata 的結構化資料。Wikidata 的結構化資料採 CC0 公眾領域貢獻方式提供；每筆角色資料會保留 Wikidata 條目連結。外部圖片、標誌、角色設計及原作內容不會因為資料列在 Wikidata 就自動取得重製授權，加入素材前仍須逐項確認權利。

- Wikidata 資料存取：https://www.wikidata.org/wiki/Wikidata:Data_access
- Wikidata 授權：https://www.wikidata.org/wiki/Wikidata:Licensing
- Wikidata Query Service：https://query.wikidata.org/

Jikan 公開 API 已於 2026-10-01 停止服務，因此本專案的自動匯入不依賴 Jikan。

## 專案結構

```text
index.html
styles.css
src/
  app.js
  data.js                 # 自動產生的角色資料
  gacha.js
  storage.js
scripts/
  update_characters.py    # Wikidata 匯入程式
.github/workflows/
  pages.yml               # GitHub Pages 部署
  refresh-data.yml        # 每日資料更新
supabase/
  schema.sql
```

## 重要：原型與正式上線的差異

本版本是可玩的前端原型。點數、抽卡結果與保底目前存在玩家瀏覽器的 localStorage，使用者可以自行修改，因此**不可作為正式多人遊戲的安全抽卡後端**。

正式上線前必須：
1. 建立 Supabase 專案並執行 `supabase/schema.sql`。
2. 加入 Supabase Auth。
3. 將抽卡、每日獎勵、點數扣除、保底及收藏寫入改為伺服器端交易。
4. 加上 RLS、速率限制、請求冪等性及稽核紀錄。
5. 只有通過來源條款與素材授權檢查的角色/圖片才能進入正式卡池。

## License

程式碼授權尚未指定。第三方資料與圖片各自依其來源授權。
