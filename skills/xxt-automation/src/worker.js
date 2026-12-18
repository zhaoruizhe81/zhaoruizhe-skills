import { execute, snapshot } from './jobs.js';
import { storage, message, exitCode } from './store.js';

function send(data) {
  if (process.connected) {
    process.send(data);
    process.disconnect();
  }
}

try {
  const ready = task => send({data:snapshot(task)});
  const options = JSON.parse(process.argv[2]);
  const db = storage(undefined,()=>{});
  db.browserMode = options.browserMode;
  const task = await execute(db,options,ready);
  ready(task);
} catch (e) {
  send({code:exitCode(e),error:message(e)});
  process.exitCode = exitCode(e);
}
