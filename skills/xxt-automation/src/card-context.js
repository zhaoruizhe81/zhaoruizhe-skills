import { AsyncLocalStorage } from 'node:async_hooks';
import { createHash } from 'node:crypto';

const scope=new AsyncLocalStorage();
export const currentCard=()=>scope.getStore();
export const inCard=(card,visit)=>scope.run(card,visit);
export function scopedKey(key,card=currentCard()) {
  if (!card || card.id==='default') return key;
  return createHash('sha256').update(JSON.stringify([card.id,key])).digest('hex');
}
