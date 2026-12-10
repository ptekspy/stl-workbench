const BG = [241, 243, 240];
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

export function cameraBasis(yaw, pitch) {
  const sy=Math.sin(yaw), cy=Math.cos(yaw), sp=Math.sin(pitch), cp=Math.cos(pitch);
  return {right:[cy,-sy,0], up:[-sy*sp,-cy*sp,cp], toward:[sy*cp,cy*cp,sp]};
}

export function niceStep(value) {
  const power=10**Math.floor(Math.log10(Math.max(value, 1e-12)));
  const mantissa=value/power;
  return (mantissa<=1?1:mantissa<=2?2:mantissa<=5?5:10)*power;
}

export function render(mesh, view) {
  const width=Math.max(1, Math.round(view.width)), height=Math.max(1, Math.round(view.height));
  const image=new Uint8ClampedArray(width*height*4), depth=new Float32Array(width*height);
  depth.fill(-Infinity);
  for(let i=0;i<image.length;i+=4) { image[i]=BG[0]; image[i+1]=BG[1]; image[i+2]=BG[2]; image[i+3]=255; }
  const basis=cameraBasis(view.yaw, view.pitch);
  const span=Math.max(...mesh.size, 1e-6);
  const scale=Math.min(width,height)*.69/span * view.zoom;
  const cx=width/2+view.panX, cy=height/2+view.panY;
  const project=(x,y,z)=>[cx+(x*basis.right[0]+y*basis.right[1])*scale,
    cy-(x*basis.up[0]+y*basis.up[1]+z*basis.up[2])*scale,
    x*basis.toward[0]+y*basis.toward[1]+z*basis.toward[2]];
  const put=(x,y,z,rgb,bias=0)=>{
    x=Math.round(x);y=Math.round(y);
    if(x<0||y<0||x>=width||y>=height)return;
    const index=y*width+x;
    if(z+bias<depth[index])return;
    depth[index]=z;
    image.set([...rgb,255],index*4);
  };
  const line=(a,b,rgb,bias=0)=>{
    // Clip the line to the screen before stepping, even when deeply zoomed in.
    let low=0, high=1;
    const dx=b[0]-a[0],dy=b[1]-a[1],dz=b[2]-a[2];
    for(const [p,q] of [[-dx,a[0]],[dx,width-1-a[0]],[-dy,a[1]],[dy,height-1-a[1]]]) {
      if(p===0) { if(q<0)return; continue; }
      const t=q/p;
      if(p<0) low=Math.max(low,t); else high=Math.min(high,t);
      if(low>high)return;
    }
    const steps=Math.max(1,Math.ceil(Math.max(Math.abs(dx),Math.abs(dy))*(high-low)));
    for(let n=0;n<=steps;n++) { const t=low+(high-low)*n/steps;put(a[0]+dx*t,a[1]+dy*t,a[2]+dz*t,rgb,bias); }
  };
  if(view.grid) {
    const step=niceStep(span/6), extent=Math.max(step*8, span*1.2), bottom=-mesh.size[2]/2-span*.002;
    for(let k=-8;k<=8;k++) {
      const offset=k*step;
      line(project(-extent,offset,bottom),project(extent,offset,bottom), k===0?[208,165,158]:[219,225,219]);
      line(project(offset,-extent,bottom),project(offset,extent,bottom), k===0?[150,184,166]:[219,225,219]);
    }
  }
  const p=mesh.positions, center=mesh.center;
  const color=view.color || [211,112,77];
  let drawn=0;
  for(let i=0;i<p.length;i+=9) {
    const vertices=[];
    for(let j=0;j<9;j+=3) vertices.push([p[i+j]-center[0],p[i+j+1]-center[1],p[i+j+2]-center[2]]);
    const [a,b,c]=vertices.map(v=>project(...v));
    let area=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
    if(Math.abs(area)<1e-8)continue;
    const loX=Math.max(0,Math.floor(Math.min(a[0],b[0],c[0]))), hiX=Math.min(width-1,Math.ceil(Math.max(a[0],b[0],c[0])));
    const loY=Math.max(0,Math.floor(Math.min(a[1],b[1],c[1]))), hiY=Math.min(height-1,Math.ceil(Math.max(a[1],b[1],c[1])));
    if(loX>hiX||loY>hiY)continue;
    const u=vertices[1].map((v,k)=>v-vertices[0][k]),v=vertices[2].map((v,k)=>v-vertices[0][k]);
    let n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
    const length=Math.hypot(...n); if(!length)continue;
    n=n.map(x=>x/length);
    if(n.reduce((s,x,k)=>s+x*basis.toward[k],0)<0)n=n.map(x=>-x);
    const light=clamp(.60+.40*(n[0]*-.25+n[1]*-.45+n[2]*.86),.27,1);
    const rgb=color.map(x=>Math.round(x*light));
    const inverse=1/area;
    // Barycentric coordinates have constant increments across each scanline.
    const dx0=(b[1]-c[1])*inverse,dy0=(c[0]-b[0])*inverse;
    const dx1=(c[1]-a[1])*inverse,dy1=(a[0]-c[0])*inverse;
    let row0=((b[0]-(loX+.5))*(c[1]-(loY+.5))-(b[1]-(loY+.5))*(c[0]-(loX+.5)))*inverse;
    let row1=((c[0]-(loX+.5))*(a[1]-(loY+.5))-(c[1]-(loY+.5))*(a[0]-(loX+.5)))*inverse;
    for(let y=loY;y<=hiY;y++) {
      let w0=row0,w1=row1;
      for(let x=loX;x<=hiX;x++,w0+=dx0,w1+=dx1) {
        const w2=1-w0-w1;
        if(w0< -1e-6||w1< -1e-6||w2< -1e-6)continue;
        const z=w0*a[2]+w1*b[2]+w2*c[2],index=y*width+x;
        if(z<depth[index])continue;
        depth[index]=z;
        const pixel=index*4; image[pixel]=rgb[0];image[pixel+1]=rgb[1];image[pixel+2]=rgb[2];
      }
      row0+=dy0;row1+=dy1;
    }
    if(view.wireframe) { line(a,b,[78,64,52],span*.0008);line(b,c,[78,64,52],span*.0008);line(c,a,[78,64,52],span*.0008); }
    drawn++;
  }
  return {pixels:image,width,height,drawn,scale};
}
