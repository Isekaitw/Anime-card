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
- Supabase PostgreSQL 初始 schema

## 本機執行

使用支援 ES Modules 的本機靜態伺服器，例如：

```bash
python -m http.server 8000
```

瀏覽 http://localhost:8000

也可以部署到 GitHub Pages（Settings → Pages → Deploy from a branch → main / root）。

## 專案結構

```text
index.html
styles.css
src/
  app.js
  data.js
  gacha.js
  storage.js
supabase/
  schema.sql
```

## 資料來源策略

目前角色是原創示範資料，不代表已匯入任何第三方動漫資料庫。

後續匯入資料前，逐一檢查來源的 API 條款、批次存取限制、保存期限、再發布條件及圖片授權。Wikidata 結構化資料可作為開放資料來源，但每個欄位與外部媒體仍應獨立核對。

- Wikidata 資料存取：https://www.wikidata.org/wiki/Wikidata:Data_access
- Wikidata 授權：https://www.wikidata.org/wiki/Wikidata:Licensing
- Jikan 文件：https://docs.api.jikan.moe/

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
