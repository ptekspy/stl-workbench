// Run the unchanged browser worker through Node's worker transport for tests.
import {parentPort} from 'node:worker_threads';
globalThis.self={postMessage:(message,transfer)=>parentPort.postMessage(message,transfer)};
await import('../web/src/worker.js');
parentPort.on('message',data=>self.onmessage({data}));
parentPort.postMessage({type:'ready'});
