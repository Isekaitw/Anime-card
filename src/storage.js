import { CHARACTERS } from "./data.js";
const KEY = "anime-gacha-save-v1";
const today = () => new Date().toISOString().slice(0,10);
const fresh = () => ({version:1,stardust:3000,shards:0,pity:0,totalDraws:0,collection:{},history:[],lastDaily:null});
export function loadSave(){try{const raw=localStorage.getItem(KEY);if(!raw)return fresh();const parsed=JSON.parse(raw);return {...fresh(),...parsed,collection:parsed.collection||{},history:parsed.history||[]};}catch{return fresh();}}
export function saveGame(state){localStorage.setItem(KEY,JSON.stringify(state));}
export function resetSave(){localStorage.removeItem(KEY);return fresh();}
export function claimDaily(state){if(state.lastDaily===today())return {ok:false,state};const next={...state,stardust:state.stardust+500,lastDaily:today()};saveGame(next);return {ok:true,state:next};}
export function getOwnedCount(state){return Object.keys(state.collection).filter(id=>(state.collection[id]?.count||0)>0).length;}
export function getCharacterById(id){return CHARACTERS.find(c=>c.id===id);}
