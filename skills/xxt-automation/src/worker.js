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
  const task = await execute(storage(undefined,()=>{}),JSON.parse(process.argv[2]),ready);
  ready(task);
} catch (e) {
  send({code:exitCode(e),error:message(e)});
  process.exitCode = exitCode(e);
}
