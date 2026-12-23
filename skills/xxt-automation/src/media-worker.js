import { executeMedia } from './single-media.js';
import { message, storage } from './store.js';

function send(result) {
  if (!process.connected) return;
  process.send(result);
  process.disconnect();
}

try {
  const options=JSON.parse(process.argv[2]);
  const db=storage(process.env.XXT_HOME,()=>{});
  db.browserMode=options.browserMode;
  const result=await executeMedia(db,options,data=>send({data}));
  process.exitCode=result.code;
} catch(e) {
  send({error:message(e),code:e.code});
  process.exitCode=1;
}
