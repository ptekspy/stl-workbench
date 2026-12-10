import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parseSTL, MAX_BYTES, MAX_TRIANGLES} from '../web/src/stl.js';
import {render} from '../web/src/renderer.js';

const models=new URL('../models/',import.meta.url);
const bytes=path=>{const b=readFileSync(new URL(path,models));return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);};
const manifest=JSON.parse(readFileSync(new URL('manifest.json',models),'utf8'));
const ascii=(vertices='0 0 0|2 0 0|0 2 0')=>new TextEncoder().encode(`solid test\nfacet normal 0 0 1\nouter loop\n${vertices.split('|').map(v=>`vertex ${v}`).join('\n')}\nendloop\nendfacet\nendsolid test\n`).buffer;
function binary(coords=[0,0,0,2,0,0,0,2,0]){
  const buffer=new ArrayBuffer(134),data=new DataView(buffer);
  new Uint8Array(buffer).set(new TextEncoder().encode('solid binary-header'));
  data.setUint32(80,1,true);coords.forEach((v,i)=>data.setFloat32(96+i*4,v,true));return buffer;
}

for(const model of manifest.models.filter(m=>m.format==='STL'))test(`loads ${model.id} with its independently specified dimensions`,()=>{
  const mesh=parseSTL(bytes(model.path));
  assert.equal(mesh.triangles,model.triangles);
  assert.equal(mesh.degenerate,0);
  mesh.size.forEach((size,i)=>assert.ok(Math.abs(size-model.dimensions_mm[i])<1e-4));
});
test('recognises binary STL even when its header starts with solid',()=>{
  const mesh=parseSTL(binary());assert.equal(mesh.encoding,'Binary STL');assert.deepEqual(mesh.size,[2,2,0]);
});
test('accepts signed/exponent ASCII coordinates and multiple solid sections',()=>{
  const text=new TextDecoder().decode(ascii('-1e1 0 0|+2 0 0|0 .25 0'));
  const mesh=parseSTL(new TextEncoder().encode(text+text).buffer);
  assert.equal(mesh.triangles,2);assert.deepEqual(mesh.size,[12,.25,0]);
});
test('rejects empty, truncated, malformed, nonfinite and degenerate geometry',()=>{
  for(const buffer of [new ArrayBuffer(0),binary().slice(0,120),ascii().slice(0,70),ascii('0 0 0|1 1 1|2 2 2'),binary([NaN,0,0,2,0,0,0,2,0]),binary([Infinity,0,0,2,0,0,0,2,0])]){
    assert.throws(()=>parseSTL(buffer));
  }
});
test('enforces byte and triangle limits before allocation of mesh data',()=>{
  assert.throws(()=>parseSTL(new ArrayBuffer(MAX_BYTES+1)),/32 MiB/);
  const count=MAX_TRIANGLES+1,buffer=new ArrayBuffer(84+count*50);
  new DataView(buffer).setUint32(80,count,true);
  assert.throws(()=>parseSTL(buffer),/triangles/);
});
test('CPU rasterizer draws a solid mesh and changes after a camera rotation',()=>{
  const mesh=parseSTL(bytes('stl/arched-bridge.stl'));
  const view={width:160,height:120,yaw:.68,pitch:.54,zoom:1,panX:0,panY:0,grid:false,wireframe:false};
  const first=render(mesh,view),second=render(mesh,{...view,yaw:1.8});
  let colored=0;for(let i=0;i<first.pixels.length;i+=4)if(first.pixels[i]!==241)colored++;
  assert.ok(colored>600);assert.notDeepEqual(first.pixels,second.pixels);
  assert.equal(first.pixels.length,160*120*4);
});
test('depth-buffered surfaces are independent of triangle submission order',()=>{
  const mesh=parseSTL(bytes('stl/flanged-spool.stl'));
  const reversed={...mesh,positions:new Float32Array(mesh.positions.length)};
  for(let i=0;i<mesh.triangles;i++)reversed.positions.set(mesh.positions.subarray(i*9,i*9+9),(mesh.triangles-i-1)*9);
  const view={width:180,height:140,yaw:.75,pitch:.7,zoom:1,panX:0,panY:0,grid:false,wireframe:false};
  const a=render(mesh,view).pixels,b=render(reversed,view).pixels;
  let differences=0;for(let i=0;i<a.length;i+=4)if(a[i]!==b[i]||a[i+1]!==b[i+1]||a[i+2]!==b[i+2])differences++;
  // Shared coplanar triangle edges can have tiny floating-point ties.
  assert.ok(differences<30,`Submission order changed ${differences} pixels`);
});
test('wireframe, grid and extreme pans remain bounded',()=>{
  const mesh=parseSTL(bytes('stl/calibration-block.stl'));
  for(const panX of [0,1e7,-1e7]){
    const frame=render(mesh,{width:120,height:80,yaw:.68,pitch:.54,zoom:30,panX,panY:0,grid:true,wireframe:true});
    assert.equal(frame.pixels.length,120*80*4);
  }
});
