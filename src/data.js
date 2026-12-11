// Original placeholder characters for the playable prototype.
// Replace/import only records whose data and artwork are permitted for reuse.
export const CHARACTERS = [
  {id:"AG-0001",name:"星野澪",roman:"Mio Hoshino",anime:"星海紀行",rarity:"UR",symbol:"✦",element:"星光",bio:"來自星海觀測站的見習導航員，相信每一道微光都能指引回家的方向。",bg:"linear-gradient(145deg,#554b78,#282c48)"},
  {id:"AG-0002",name:"月白凜",roman:"Rin Tsukishiro",anime:"月影書簡",rarity:"SSR",symbol:"☾",element:"月影",bio:"守護古老圖書館的沉靜管理者，擅長從遺失的文字中尋找線索。",bg:"linear-gradient(145deg,#536487,#252d48)"},
  {id:"AG-0003",name:"朝霧千夏",roman:"Chinatsu Asagiri",anime:"晴空日誌",rarity:"SSR",symbol:"❀",element:"風",bio:"總是帶著相機四處旅行的攝影社社員，收藏著各地的天空。",bg:"linear-gradient(145deg,#bd8a8a,#563f5d)"},
  {id:"AG-0004",name:"白石奏",roman:"Kanade Shiraishi",anime:"音之彼方",rarity:"SR",symbol:"♫",element:"音律",bio:"以旋律記錄日常的街頭音樂家，正在尋找能與自己合奏的夥伴。",bg:"linear-gradient(145deg,#8b6b9f,#34304d)"},
  {id:"AG-0005",name:"霧島悠",roman:"Yuu Kirishima",anime:"青嵐學園",rarity:"SR",symbol:"♢",element:"水",bio:"游泳社的自由型選手，喜歡清晨無人的泳池與安靜的海岸。",bg:"linear-gradient(145deg,#4d8e9b,#273b55)"},
  {id:"AG-0006",name:"橘小春",roman:"Koharu Tachibana",anime:"晴空日誌",rarity:"SR",symbol:"☀",element:"光",bio:"甜點研究社的點心職人，認為分享美味是最簡單的魔法。",bg:"linear-gradient(145deg,#c58d62,#68475a)"},
  {id:"AG-0007",name:"黑羽朔",roman:"Saku Kurobane",anime:"夜行檔案",rarity:"R",symbol:"♠",element:"暗影",bio:"夜間電台的神祕主持人，總能收到來自陌生聽眾的奇妙故事。",bg:"linear-gradient(145deg,#52506d,#252536)"},
  {id:"AG-0008",name:"藤原芽衣",roman:"Mei Fujiwara",anime:"青嵐學園",rarity:"R",symbol:"✿",element:"木",bio:"園藝社的細心成員，正在校園角落打造一座小小的花園。",bg:"linear-gradient(145deg,#668d70,#2d4c49)"},
  {id:"AG-0009",name:"遠山陸",roman:"Riku Toyama",anime:"音之彼方",rarity:"R",symbol:"➶",element:"風",bio:"熱愛遠足與地圖的社團新生，夢想走遍每一條山間小徑。",bg:"linear-gradient(145deg,#6d8e9b,#34445d)"},
  {id:"AG-0010",name:"小鳥遊鈴",roman:"Suzu Takanashi",anime:"月影書簡",rarity:"N",symbol:"⌁",element:"星塵",bio:"古書店的打工店員，擅長整理書架，也喜歡替書本寫小標籤。",bg:"linear-gradient(145deg,#947e9e,#46415a)"},
  {id:"AG-0011",name:"秋月大和",roman:"Yamato Akizuki",anime:"夜行檔案",rarity:"N",symbol:"⚑",element:"火",bio:"熱心的校園廣播志工，總能在活動開始前準備好所有器材。",bg:"linear-gradient(145deg,#aa795e,#584151)"},
  {id:"AG-0012",name:"結城紬",roman:"Tsumugi Yuuki",anime:"星海紀行",rarity:"N",symbol:"◇",element:"光",bio:"星象社的新社員，正在學習辨認夜空中的第一個星座。",bg:"linear-gradient(145deg,#777eaa,#343b5d)"}
];
export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};
export const RARITY_RATES = [{rarity:"UR",weight:2},{rarity:"SSR",weight:10},{rarity:"SR",weight:18},{rarity:"R",weight:30},{rarity:"N",weight:40}];