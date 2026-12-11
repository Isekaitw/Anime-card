import { CHARACTERS, RARITY_RATES } from "./data.js";
import { saveGame } from "./storage.js";
const COST=100, TEN_COST=1000, PITY=100;
function randomIndex(max){if(globalThis.crypto?.getRandomValues){const n=new Uint32Array(1);crypto.getRandomValues(n);return Math.floor(n[0]/(2**32)*max);}return Math.floor(Math.random()*max);}
function weightedRarity(){const n=randomIndex(100);let sum=0;for(const item of RARITY_RATES){sum+=item.weight;if(n<sum)return item.rarity;}return "N";}
function chooseCharacter(rarity){const pool=CHARACTERS.filter(c=>c.rarity===rarity);return pool[randomIndex(pool.length)]||CHARACTERS[randomIndex(CHARACTERS.length)];}
export function draw(state,count=1){
  const cost=count===10?TEN_COST:COST;
  if(state.stardust<cost)return {ok:false,error:"星塵不足，先領取每日獎勵吧。"};
  const next={...state,collection:{...state.collection},history:[...state.history]};
  next.stardust-=cost;
  const results=[];
  for(let i=0;i<count;i++){
    let rarity=weightedRarity();
    if(next.pity>=PITY-1)rarity="UR";
    let character=chooseCharacter(rarity);
    next.pity+=1;next.totalDraws+=1;
    if(rarity==="UR")next.pity=0;
    const previous=next.collection[character.id];
    const duplicate=!!previous;
    next.collection[character.id]={count:(previous?.count||0)+1,firstObtainedAt:previous?.firstObtainedAt||new Date().toISOString(),lastObtainedAt:new Date().toISOString()};
    if(duplicate)next.shards+=10;
    const record={id:globalThis.crypto?.randomUUID?.()||String(Date.now())+"-"+i,characterId:character.id,rarity,duplicate,at:new Date().toISOString()};
    next.history.unshift(record);results.push({...record,character});
  }
  next.history=next.history.slice(0,100);
  saveGame(next);
  return {ok:true,state:next,results};
}
