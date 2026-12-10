import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {once} from 'node:events';
import {Worker} from 'node:worker_threads';

const bytes=path=>{const data=readFileSync(new URL('../models/'+path,import.meta.url));return data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength);};

test('a stale candidate and a later failed import preserve the last committed mesh',{timeout:5000},async()=>{
  const worker=new Worker(new URL('./worker-harness.js',import.meta.url));
  const ask=async data=>{const answer=once(worker,'message');worker.postMessage(data);return (await answer)[0];};
  const view={width:120,height:100,yaw:.68,pitch:.54,zoom:1,panX:0,panY:0,grid:false,wireframe:false};
  try{
    await once(worker,'message');
    assert.equal((await ask({type:'load',buffer:bytes('stl/calibration-block.stl'),generation:1})).type,'loaded');
    worker.postMessage({type:'commit',generation:1});
    const original=await ask({type:'render',generation:1,sequence:1,view});
    assert.equal(original.type,'frame');
    assert.equal((await ask({type:'load',buffer:bytes('stl/flanged-spool.stl'),generation:2})).type,'loaded');
    // The GUI discards this superseded candidate without committing it.
    const invalid=await ask({type:'load',buffer:new TextEncoder().encode('bad input').buffer,generation:3});
    assert.equal(invalid.type,'error');
    const kept=await ask({type:'render',generation:1,sequence:2,view});
    assert.deepEqual(kept.pixels,original.pixels);
    assert.equal((await ask({type:'load',buffer:bytes('stl/flanged-spool.stl'),generation:4})).type,'loaded');
    worker.postMessage({type:'commit',generation:4});
    const replacement=await ask({type:'render',generation:4,sequence:3,view});
    assert.notDeepEqual(replacement.pixels,original.pixels);
  }finally{await worker.terminate();}
});
