import * as T from '/three.js'
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z), v=a=>V(...a)
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x)), U=V(0,1,0)
const metal=(c,r=.36,m=.45)=>new T.MeshStandardMaterial({color:c,roughness:r,metalness:m})
const porcelain=metal(0xeceeea,.29,.28), frame=metal(0x263735,.34,.73), steel=metal(0x929d9a,.29,.84), rubber=metal(0x212a2b,.7,.08)
const paint=[metal(0x168e84,.33,.28),metal(0xff7530,.36,.23)]
const add=(group,g,m)=>{let x=new T.Mesh(g,m);group.add(x);return x}
const part=(g,h,r,m,r2=r)=>add(g,new T.CylinderGeometry(r2,r,h,32),m)
function segment(obj,a,b){
 const d=b.clone().sub(a)
 obj.scale.y=d.length()
 obj.position.copy(a).lerp(b,.5)
 obj.quaternion.setFromUnitVectors(U,d.normalize())
}
function casing(g,r,p){
 const shells=[[0,1,r*.61,frame],[.11,.88,r*.685,steel],[.135,.84,r,porcelain,r*.82],[.13,.155,r*1.02,frame],[.16,.19,r,p],[.74,.78,r*.91,frame],[.78,.83,r*.9,p],[.85,.93,r*.71,rubber]]
 const pieces=shells.map(([a,b,r,m,r2])=>[a,b,part(g,1,r,m,r2)])
 return (a,b)=>{for(const [f,h,o] of pieces)segment(o,a.clone().lerp(b,f),a.clone().lerp(b,h))}
}
function hub(g,r,p){
 const group=new T.Group();g.add(group)
 part(group,r*1.65,r,frame)
 for(const s of [-1,1]){
   for(const [at,rr,thick,m] of [[.75,1.02,.22,porcelain],[.9,.77,.12,steel],[.97,.60,.09,p],[1.04,.33,.08,frame],[1.08,.2,.03,steel]]){
    const x=part(group,r*thick,r*rr,m);x.position.y=s*r*at
   }
   for(let j=0;j<6;j++){let a=j*Math.PI/3;part(group,r*.04,r*.06,rubber).position.set(Math.cos(a)*r*.86,s*r*.872,Math.sin(a)*r*.86)}
 }
 return (pos,dir)=>{group.position.copy(pos);group.quaternion.setFromUnitVectors(U,dir)}
}
function robot(g,i,s,floor){
 const p=paint[i],r=s.radius[i],tool=s.tools[i]
 const up=casing(g,.033,p),low=casing(g,.025,p),palm=casing(g,.016,p)
 const root=hub(g,.047,p),elbow=hub(g,.039,p),wrist=hub(g,.023,p),dip=hub(g,.012,p)
 const base=new T.Group();g.add(base)
 for(const [z,rr,h,m] of [[-.067,.055,.068,porcelain],[-.096,.058,.012,frame],[-.052,.056,.008,p],[-.11,.073,.02,frame],[-.127,.078,.015,steel]]){
  const obj=part(base,h,rr,m)
  obj.rotation.x=Math.PI/2;obj.position.z=z
 }
 const post=part(base,1,.047,steel),socket=part(base,.024,.063,frame)
 post.scale.y=.165-.134-floor
 post.rotation.x=socket.rotation.x=Math.PI/2
 post.position.z=-.134-post.scale.y/2
 socket.position.z=floor-.165+.012
 const shank=part(g,1,tool==='mallet'?.003:.005,tool==='mallet'?metal(0xb68953):steel)
 const cap=part(g,1,.007,frame,.006)
 const tip=add(g,i===0&&s.padHalfSpan?new T.CapsuleGeometry(r,s.padHalfSpan*2,10,20):new T.SphereGeometry(r,20,16),tool==='finger'?rubber:tool==='mallet'?metal(0xc39459,.55,.2):p)
 const band=part(g,1,.0074,p)
 const ring=add(g,new T.TorusGeometry(1,.082,8,48),new T.MeshBasicMaterial({color:i?0xff6927:0x118879,transparent:true,opacity:.9,depthTest:false}))
 ring.renderOrder=20
 const bow=tool==='bow'?[part(g,1,.0023,metal(0x633a26)),part(g,1,.0013,metal(0xf4d8a7)),part(g,1,.003,frame),part(g,1,.003,frame),part(g,1,.004,frame)]:null
 const blade=tool==='pick'?add(g,new T.ConeGeometry(.005,.015,8),p):null
 return {ring,update(state,active,scale){
   const pts=state.points[i].map(v)
   const [a,b,c,d]=pts
   const e=v(state.renderTips?.[i]||state.points[i][4])
   const tangent=V(Math.cos(state.q[i][2]),Math.sin(state.q[i][2]),0)
   base.position.copy(a)
   up(a,b);low(b,c);palm(c,d);root(a,tangent);elbow(b,tangent);wrist(c,tangent);dip(d,state.toolRotation?v(state.toolRotation[i].map(row=>row[0])):V(1,0,0))
   const dir=d.clone().sub(e).normalize()
   const t=e.clone().addScaledVector(dir,r)
   tip.position.copy(t)
   segment(shank,d,t)
   segment(cap,d.clone().lerp(t,.14),d.clone().lerp(t,.53))
   segment(band,d.clone().lerp(t,.45),d.clone().lerp(t,.5))
   if(blade){blade.scale.set(.94,1,.28);blade.quaternion.setFromUnitVectors(U,dir.clone().negate());blade.position.copy(e).addScaledVector(dir,.0075)}
   if(bow){
      const roll=state.roll[i],y=V(0,Math.cos(roll),Math.sin(roll)),z=V(0,-Math.sin(roll),Math.cos(roll))
      const a=t.clone().addScaledVector(y,-s.bowLength*.5),b=t.clone().addScaledVector(y,s.bowLength*.5),c=a.clone().addScaledVector(z,.014),d=b.clone().addScaledVector(z,.014)
      segment(bow[0],c,d);segment(bow[1],a,b);segment(bow[2],a,c);segment(bow[3],b,d);segment(bow[4],c,c.clone().lerp(d,.08))
   }
   ring.position.copy(e);ring.scale.setScalar(scale*(active?1:.7));ring.material.opacity=active?.98:.6
 }}
}
function sculpt(src,s){
 const len=new DataView(src).getUint32(0,true)
 const head=JSON.parse(new TextDecoder().decode(new Uint8Array(src,4,len)))
 let off=4+len
 const groups={},obj=new T.Group(),mat=new T.Matrix4()
 const axes=s.axes.flat()
 mat.set(...axes.slice(0,3),0,...axes.slice(3,6),0,...axes.slice(6,9),0,0,0,0,1)
 const transform=mat.multiply(new T.Matrix4().makeTranslation(...s.origin.map(x=>-x)))
 const surfaces=new Map()
 for(const [m,n,f,name] of head.meshes){
   const g=new T.BufferGeometry(),a=new Float32Array(src,off,n*3);off+=n*12
   g.setAttribute('position',new T.BufferAttribute(a,3))
   g.setIndex(new T.BufferAttribute(new Uint32Array(src,off,f*3),1));off+=f*12
   g.applyMatrix4(transform);g.computeVertexNormals()
   const key=m.join()
   if(!surfaces.has(key))surfaces.set(key,new T.MeshStandardMaterial({color:new T.Color(...m.slice(0,3)),roughness:Math.max(.14,m[3]),metalness:m[4],side:T.DoubleSide}))
   if(!groups[name]){groups[name]=new T.Group();obj.add(groups[name])}
   add(groups[name],g,surfaces.get(key))
 }
 const keys=Object.keys(groups).filter(k=>k.startsWith('key')).map(k=>[groups[k],Number(k.slice(3))])
 return {obj,update(state){
   for(const [g,j] of keys){
     const d=state.depths?.[j]||0,zone=s.zones[j]
     if(zone?.pivot){
       const pivot=V(0,...zone.pivot)
       g.rotation.x=Math.asin(clamp(d/zone.arm,-1,1))
       g.position.copy(pivot).sub(pivot.clone().applyQuaternion(g.quaternion))
     }else g.position.set(j>=7?(state.offset||0):0,0,-d)
   }
   for(const [name,part] of Object.entries(state.parts||{})){
     const g=groups[name];if(!g)continue
     const pivot=v(part.pivot||[0,0,0])
     g.scale.copy(v(part.scale||[1,1,1]))
     g.quaternion.setFromAxisAngle(v(part.axis||[0,0,1]).normalize(),part.turn||0)
     g.position.copy(pivot).sub(pivot.clone().multiply(g.scale).applyQuaternion(g.quaternion)).add(v(part.shift||[0,0,0]))
   }
 }}
}
const offscreen=typeof document==='undefined'
function makeScene(canvas,api){
 const width=()=>offscreen?api.width:canvas.clientWidth
 const height=()=>offscreen?api.height:canvas.clientHeight
 const scene=new T.Scene(),cam=new T.PerspectiveCamera(33,1,.004,40)
 cam.up.set(0,0,1)
 const gl=new T.WebGLRenderer({canvas,antialias:true,alpha:true,powerPreference:'high-performance'})
 gl.setPixelRatio(Math.min(1.7,offscreen?api.dpr:devicePixelRatio));gl.toneMapping=T.ACESFilmicToneMapping;gl.toneMappingExposure=1.05
 const key=new T.DirectionalLight(0xfff3df,2.1),rim=new T.DirectionalLight(0xf3faff,2.9)
 key.position.set(-2,-2,4);rim.position.set(2,3,2)
 scene.add(key,rim,new T.HemisphereLight(0xfffaf1,0x94a8aa,1.5))
 const studio=new T.Scene();studio.background=new T.Color(0xa3a7a1)
 for(const [x,y,z,w,h,power] of [[-3,3,1,2,4,3],[1.4,1,-3,4,1,4],[-1,-4,2,5,1,.05],[0,4,0,4,1,3]]){
  const lamp=add(studio,new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({color:new T.Color(power,power,power),side:T.DoubleSide}))
  lamp.position.set(x,y,z);lamp.lookAt(0,0,0)
 }
 const pm=new T.PMREMGenerator(gl);scene.environment=pm.fromScene(studio,.03).texture;pm.dispose()
 let group,inst,robots,s,view='overall',yaw=.65,el=.79,r=1.5,center=V(),drag,pose,which=1,dirty=false,goal
 const ghost=add(scene,new T.TorusGeometry(1,.054,6,24),new T.MeshBasicMaterial({color:0x4d5250,transparent:true,opacity:.63,depthTest:false}));ghost.renderOrder=19
 let lastDraw=0
 function render(){
   dirty=false;lastDraw=performance.now();if(!pose||!robots)return
   const scale=r*Math.tan(Math.PI*cam.fov/360)*19/height()
   inst.update(pose)
   cam.position.set(Math.sin(yaw)*Math.cos(el),-Math.cos(yaw)*Math.cos(el),Math.sin(el)).multiplyScalar(r).add(center);cam.lookAt(center)
   robots.forEach((robot,i)=>{robot.update(pose,i===which,scale);robot.ring.quaternion.copy(cam.quaternion)})
   ghost.visible=!!goal
   if(goal){ghost.position.copy(v(goal.slice(0,3)));ghost.scale.setScalar(scale*1.28);ghost.quaternion.copy(cam.quaternion)}
   gl.render(scene,cam)
 }
 function draw(){if(!dirty){dirty=true;const ms=performance.now()-lastDraw;if(ms>27)requestAnimationFrame(render);else setTimeout(()=>requestAnimationFrame(render),27-ms)}}
 function resize(){gl.setSize(width(),height(),false);cam.aspect=width()/height();cam.updateProjectionMatrix();draw()}
 if(!offscreen)new ResizeObserver(resize).observe(canvas)
 function focus(id){
   if(!s)return
   view=id
   const hand=v(pose.points[which][4])
   yaw=view==='top'?0:view==='close'?.81:.09
   el=view==='top'?1.569:view==='close'?.53:.82
   center=view==='overall'?V((s.home[0][0]+s.home[1][0])*.22,(s.home[0][1]+s.home[1][1])*.5-.096,.092):hand.clone().add(V(0,0,view==='top'?0:.025))
   r=(view==='overall'?Math.max(1.56,s.span*1.24):view==='top'?Math.min(1.55,Math.max(.55,s.span)):.36)*Math.max(1,1.37/cam.aspect)
   api.highlight(view)
   draw()
 }
 function coords(e){
   const box=offscreen?{left:0,top:0,width:width(),height:height()}:canvas.getBoundingClientRect()
   return new T.Vector2((e.clientX-box.left)/box.width*2-1,1-(e.clientY-box.top)/box.height*2)
 }
 function xy(e,z){
   const ray=new T.Raycaster();ray.setFromCamera(coords(e),cam)
   return ray.ray.intersectPlane(new T.Plane(V(0,0,1),-z),V())
 }
 canvas.onpointerdown=e=>{
   if(!robots)return
   const mouse=coords(e)
   const dist=robots.map(o=>{const p=o.ring.position.clone().project(cam);return Math.hypot((p.x-mouse.x)*width(),(p.y-mouse.y)*height())/2})
   const n=dist[0]<dist[1]?0:1
   const mode=e.button===2?'height':dist[n]<26?'hand':e.shiftKey?'pan':'orbit'
   if(mode==='hand')api.pick(n)
   const p=v(pose.points[which][4])
   drag={x:e.clientX,y:e.clientY,mode,yaw,el,p,org:xy(e,p.z),center:center.clone()}
   if(!offscreen)canvas.setPointerCapture(e.pointerId)
 }
 canvas.oncontextmenu=e=>e.preventDefault()
 canvas.onpointermove=e=>{
   if(!drag)return
   const d=drag,dx=e.clientX-d.x,dy=e.clientY-d.y
   if(d.mode==='hand'||d.mode==='pan'){
     const p=xy(e,d.p.z)
     if(p&&d.org){
       const diff=p.sub(d.org)
       if(d.mode==='pan')center=d.center.clone().sub(diff)
       else api.move(d.p.x+diff.x,d.p.y+diff.y,null)
     }
   }else if(d.mode==='height')api.move(null,null,d.p.z-dy*r*.00038)
   else{yaw=d.yaw-dx*.008;el=clamp(d.el+dy*.008,.1,1.569)}
   draw()
 }
 canvas.onlostpointercapture=()=>drag=null
 canvas.onwheel=e=>{if(!offscreen)e.preventDefault();r=clamp(r*Math.exp(e.deltaY*.0016),.072,7);draw()}
 return {resize,focus,load(src,spec,p){
    if(group){
      scene.remove(group)
      group.traverse(x=>x.geometry?.dispose())
      inst.obj.traverse(x=>x.material?.dispose())
    }
    s=spec;pose=p;group=new T.Group();scene.add(group)
    inst=sculpt(src,s);group.add(inst.obj)
    
    const box=new T.Box3().setFromObject(inst.obj)
    const grid=new T.GridHelper(8,100,0x82968b,0x92a799)
    grid.material.transparent=true;grid.material.opacity=.18;grid.rotation.x=Math.PI/2
    grid.position.z=Math.min(-.16,box.min.z-.002);group.add(grid)
    robots=[robot(group,0,s,grid.position.z),robot(group,1,s,grid.position.z)]
    const shade=offscreen?new OffscreenCanvas(128,128):document.createElement('canvas');shade.width=shade.height=128
    const a=shade.getContext('2d'),grad=a.createRadialGradient(64,64,0,64,64,64)
    grad.addColorStop(0,'rgba(29,45,37,.34)');grad.addColorStop(.72,'rgba(20,37,35,.12)');grad.addColorStop(1,'rgba(20,37,35,0)')
    a.fillStyle=grad;a.fillRect(0,0,128,128)
    const size=box.getSize(V()),shadow=add(group,new T.PlaneGeometry(size.x*1.45,size.y*1.4+.16),new T.MeshBasicMaterial({map:new T.CanvasTexture(shade),transparent:true,depthWrite:false}))
    shadow.position.copy(box.getCenter(V()));shadow.position.z=grid.position.z+.0005
    resize();focus('overall')
 },update(p,i,target){pose=p;which=i;goal=target;draw()}}
}

// Do not let GL command submission block keyboard events or the audio clock.
if(offscreen){
 let view,canvas
 const api={}
 for(const name of ['move','pick','highlight'])api[name]=(...args)=>postMessage({name,args})
 self.onmessage=({data})=>{
   const {op,args}=data
   if(op==='boot'){
     canvas=args[0];Object.assign(api,args[1])
     view=makeScene(canvas,api)
   }else if(op==='resize'){
     Object.assign(api,args[0]);view.resize()
   }else if(op.startsWith('on'))canvas[op](args[0])
   else view[op](...args)
 }
}
export function makeView(canvas,api){
 api.highlight=id=>document.querySelectorAll('.camera button').forEach(b=>b.classList.toggle('on',b.id===id))
 const box=()=>({width:canvas.clientWidth,height:canvas.clientHeight,dpr:devicePixelRatio})
 if(!canvas.transferControlToOffscreen||!window.Worker||!window.OffscreenCanvas)return makeScene(canvas,api)
 const w=new Worker(import.meta.url,{type:'module',name:'ResonantLab scene'})
 const surface=canvas.transferControlToOffscreen()
 let backup,current,last,broken=false
 w.onerror=()=>{
   if(broken)return
   broken=true;w.terminate()
   const copy=canvas.cloneNode(false);canvas.replaceWith(copy)
   try{
    backup=makeScene(copy,api)
    if(current)backup.load(...current)
    if(last)backup.update(...last)
   }catch(e){console.warn(e);document.getElementById('hint').textContent='三维画面不可用，可从落点图操作'}
 }
 w.onmessage=({data})=>api[data.name](...data.args)
 w.postMessage({op:'boot',args:[surface,box()]},[surface])
 new ResizeObserver(()=>{if(!broken)w.postMessage({op:'resize',args:[box()]})}).observe(canvas)
 for(const op of ['onpointerdown','onpointermove','onlostpointercapture','onwheel']){
  canvas[op]=e=>{
    if(op==='onwheel')e.preventDefault()
    if(op==='onpointerdown')canvas.setPointerCapture(e.pointerId)
    if(op==='onpointermove'&&!canvas.hasPointerCapture(e.pointerId))return
    const b=canvas.getBoundingClientRect()
    w.postMessage({op,args:[{clientX:e.clientX-b.left,clientY:e.clientY-b.top,button:e.button,deltaY:e.deltaY,shiftKey:e.shiftKey}]})
  }
 }
 canvas.oncontextmenu=e=>e.preventDefault()
 const proxy={}
 for(const op of ['load','update','focus'])proxy[op]=(...args)=>{
   if(broken){backup?.[op](...args);return}
   if(op==='load'){current=args;last=null}
   if(op==='update')last=args
   w.postMessage({op,args})
 }
 return proxy
}
