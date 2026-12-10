import {parseSTL} from './stl.js';
import {render} from './renderer.js';

let mesh=null, generation=0, candidate=null;
self.onmessage=({data})=>{
  const start=performance.now();
  try {
    if(data.type==='load') {
      const parsed=parseSTL(data.buffer);
      // A stale parse must never replace the last accepted model. The GUI
      // explicitly commits only its newest successful request.
      candidate={mesh:parsed,generation:data.generation};
      const {positions,...stats}=parsed;
      self.postMessage({type:'loaded',stats,generation:data.generation});
    } else if(data.type==='commit' && candidate?.generation===data.generation) {
      mesh=candidate.mesh;generation=candidate.generation;candidate=null;
    } else if(data.type==='render' && mesh && data.generation===generation) {
      const frame=render(mesh,data.view);
      self.postMessage({type:'frame',...frame,generation,sequence:data.sequence,ms:performance.now()-start},[frame.pixels.buffer]);
    }
  } catch(error) {
    self.postMessage({type:'error',message:error.message,generation:data.generation,operation:data.type});
  }
};
