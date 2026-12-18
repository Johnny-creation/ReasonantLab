import {makeView} from './arm_scene.js'
const $=id=>document.getElementById(id), A=JSON.parse($('setup').textContent), clamp=(x,a,b)=>Math.min(b,Math.max(a,x))
const list=A.items.filter(x=>x.live), names={finger:'触指',pick:'拨片',mallet:'击槌',bow:'弓'}
const family=k=>k.family<4?'拨弦':k.family<6?'拉弦':k.family<8?'键盘':k.family<13?'击弦与定音乐器':k.family<18?'打击乐':'机械供气'
const groups=['键盘','拨弦','拉弦','击弦与定音乐器','打击乐','机械供气']
for(const name of groups){
 const items=list.filter(q=>family(q)===name),g=document.createElement('optgroup')
 g.label=name+' · '+items.length
 for(const row of items)g.append(new Option(row.name,row.kind))
 $('picker').append(g)
}
const toolnames=['横移','进深','肩旋','肩抬','肘屈','腕俯仰','腕偏转','末节屈伸']
const units=['X 横移','Y 进深','Z 高度','末节角']
const pedalsFor={grand_piano:['弱音','保音','延音'],upright_piano:['弱音','练习','延音'],vibraphone:['封口','转子','制音'],hi_hat:['闭镲']}
let row,kind,s,info,cmd,pose,owner,side=1,saved,gen=0,pause=true,view,loaded=false,listen=false,keys=new Set(),pedals,pressing
let records=[],seq=0,cm=0,zoom=1,center=[0,0],drag=null,ctrl=[],streak=0,shown=[0,0],heldForce=[0,0],at=-1,lastStrike='',tuned='',audio,gain,when=0,underruns=0,computed=0,count=0
let map=$('map'),wave=$('scope'),mask,changed=true
const keyName=()=> 'rl-arms/pose2/'+kind
const delay=ms=>new Promise(r=>setTimeout(r,ms))
const say=t=>{$('poseNote').textContent=t}
const failedToLoad=msg=>{$('loading').textContent=msg;$('loading').hidden=false}
const fail=e=>{console.error(e);pause=true;loaded=false;failedToLoad('会话中断，请点重置 · '+e.message);$('pause').textContent='已停止'}
function radians(n){return n*Math.PI/180}
function label(n,d=1){return Math.abs(n)<.00001?'0':n.toFixed(d)}
const post=async(path,data)=>{
 const res=await fetch('/arm/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Session':A.token},body:JSON.stringify(data)})
 if(!res.ok)throw Error(res.status===409?'请重新加载工位':res.status===422?'求解器数值越界':'请求失败 '+res.status)
 return res
}
function standard(){return s.home.map(h=>({mode:'xyz',values:[...h,0]}))}
function readPose(){
 try{
  const v=JSON.parse(localStorage.getItem(keyName()))
  if(Array.isArray(v)&&v.length===2&&v.every(c=>['xyz','joint'].includes(c.mode)&&c.values.length===(c.mode==='xyz'?4:8)&&c.values.every(Number.isFinite)))return v
 }catch{}
 return null
}
const getTip=i=>pose.points[i][4], getActual=i=>cmd[i].mode==='joint'?pose.q[i]:[...getTip(i),pose.roll[i]]
function switchMode(mode){
 if(cmd[side].mode===mode)return
 if(pressing?.i===side){pressing=null;$('press').classList.remove('held')}
 cmd[side]={mode,values:mode==='joint'?[...pose.q[side]]:[...getTip(side),pose.roll[side]]}
 controls();changed=true
}
function home(standardOnly=false){
 if(!loaded)return
 if(standardOnly){saved=null;try{localStorage.removeItem(keyName())}catch{}}
 release();pressing=null
 cmd=saved?structuredClone(saved):standard()
 say(saved?'正在返回个人起始位':'标准位 · '+tuned)
 center=[...s.home[side]];controls();changed=true
}
function choose(i){
 if(!loaded)return
 side=i
 center=[...getTip(i)]
 controls();changed=true
}
function change(ix,value){
 const a=cmd[side].values
 a[ix]=clamp(value,...bounds(ix))
 changed=true
}
function setXYZ(x,y,z){
 if(!loaded)return
 switchMode('xyz')
 if(x!==null)change(0,x)
 if(y!==null)change(1,y)
 if(z!==null){pressing=null;change(2,z)}
 updateInputs()
}
function bounds(n){
 if(cmd[side].mode==='joint')return info.limits[n]
 const max=Math.max(.24,s.span*.59,...s.home.map(a=>Math.abs(a[0])+.05))
 return [[-max,max],[-.8,.8],[-.08,.24],[-1.26,1.26]][n]
}
function controls(){
 const joints=cmd[side].mode==='joint',labels=joints?toolnames:units
 document.documentElement.style.setProperty('--active',side?'#d4672d':'#138478')
 $('leftArm').classList.toggle('on',!side);$('rightArm').classList.toggle('on',!!side)
 $('xyz').classList.toggle('on',!joints);$('joint').classList.toggle('on',joints)
 $('tool').textContent=(side?'右手 · ':'左手 · ')+names[s.tools[side]]
 $('label').textContent='目标值  ·  mm / °';$('press').disabled=joints
 $('axis').replaceChildren()
 ctrl=labels.map((name,i)=>{
   const f=i<(joints?2:3)?1000:180/Math.PI
   const row=document.createElement('div');row.className='axis'
   const [min,max]=bounds(i).map(x=>x*f)
   const text=Object.assign(document.createElement('label'),{htmlFor:'a'+i,textContent:name})
   const a=Object.assign(document.createElement('input'),{type:'range',min,max,step:.1,id:'a'+i})
   const b=Object.assign(document.createElement('input'),{type:'number',min,max,step:.1,id:'n'+i})
   b.setAttribute('aria-label',name+'设定值')
   a.oninput=()=>{if(!joints&&i===2)pressing=null;change(i,+a.value/f);updateInputs()}
   b.onchange=()=>{if(!joints&&i===2)pressing=null;change(i,+b.value/f);b.value=label(cmd[side].values[i]*f);updateInputs()}
   b.onkeydown=e=>{if(e.key==='Enter')b.blur()}
   const v=document.createElement('span')
   row.append(text,a,b,v);$('axis').append(row)
   return {a,b,v,f}
 })
 updateInputs()
}
function updateInputs(){
 const actual=getActual(side)
 ctrl.forEach(({a,b,v,f},i)=>{
  const val=label(cmd[side].values[i]*f)
  if(b!==document.activeElement&&b.value!==val)b.value=val
  if(Math.abs(a.value-val)>.049)a.value=val
  const dyn=label(actual[i]*f);if(v.textContent!==dyn)v.textContent=dyn
 })
}
function setPedals(){
 pedals=[0,0,0];$('pedals').replaceChildren()
 ;(pedalsFor[kind]||[]).forEach((name,i)=>{
  const l=document.createElement('label');l.textContent=name
  const a=Object.assign(document.createElement('input'),{type:'range',min:0,max:100,value:0})
  a.oninput=()=>{pedals[i]=+a.value/100}
  l.append(a);$('pedals').append(l)
 })
}
function down(){
 if(!loaded||pressing?.held||pause)return
 switchMode('xyz')
 pressing={i:side,held:true,back:cmd[side].values[2]}
 $('press').classList.add('held')
}
function release(){
 if(pressing)pressing.held=false
 keys.clear();$('press').classList.remove('held')
}
function advance(){
 const dist=+$('speed').value*.00002*(keys.has('ShiftLeft')||keys.has('ShiftRight')?.1:1)
 const bin=(a,b)=>+keys.has('Key'+a)-keys.has('Key'+b)
 const inc=[bin('D','A'),bin('W','S'),bin('Q','E')]
 if(inc.some(x=>x)&&cmd[side].mode==='xyz'){
  inc.forEach((d,i)=>{if(d)change(i,cmd[side].values[i]+dist*d)})
 }
 if(pressing){
  const a=cmd[pressing.i].values
  const goal=pressing.held?Math.min(pressing.back,s.preset.z*.001):pressing.back
  a[2]+=clamp(goal-a[2],-dist,dist)
  if(!pressing.held&&Math.abs(a[2]-goal)<1.e-7)pressing=null
  changed=true
 }
}
function pressAction(e){
 if(!loaded||$('helpbox').open||e.altKey||e.metaKey||e.ctrlKey||e.target.type==='number')return
 if(!['KeyW','KeyS','KeyA','KeyD','KeyQ','KeyE','KeyL','KeyR','Space','ShiftLeft','ShiftRight'].includes(e.code))return
 e.preventDefault()
 if(e.type==='keyup'){
   keys.delete(e.code)
   if(e.code==='Space'){if(pressing)pressing.held=false;$('press').classList.remove('held')}
   return
 }
 if(e.repeat)return
 keys.add(e.code)
 if(e.code==='KeyL'||e.code==='KeyR')choose(e.code==='KeyR'?1:0)
 if(e.code==='Space'&&cmd[side].mode!=='joint')down()
}
window.addEventListener('keydown',pressAction)
window.addEventListener('keyup',pressAction)
window.addEventListener('blur',release)
$('press').onpointerdown=e=>{e.preventDefault();$('press').setPointerCapture(e.pointerId);down()}
$('press').onlostpointercapture=release
$('leftArm').onclick=()=>choose(0);$('rightArm').onclick=()=>choose(1)
$('xyz').onclick=()=>switchMode('xyz');$('joint').onclick=()=>switchMode('joint')
$('factory').onclick=()=>home(true);$('moveHome').onclick=()=>home()
$('save').onclick=()=>{
 if(!loaded)return
 if(pose.collision||pressing)return say('请先松开下压操作并解除双臂碰撞')
 try{localStorage.setItem(keyName(),JSON.stringify(cmd));saved=structuredClone(cmd);say('个人起始位已保存在当前浏览器')}catch{say('当前浏览器不允许保存')}
}
$('speed').oninput=()=>{$('v').textContent=$('speed').value+' mm/s'}
$('help').onclick=()=>{release();$('helpbox').showModal()}
$('exit').onclick=()=>$('helpbox').close()
for(const id of ['overall','top','close'])$(id).onclick=()=>view?.focus(id)
$('pause').onclick=()=>{if(!loaded)return;pause=!pause;release();$('pause').textContent=pause?'继续':'暂停';when=0}
$('reset').onclick=()=>load(kind)
$('picker').onchange=()=>{location.hash=$('picker').value;$('picker').blur()}
window.onhashchange=()=>load(location.hash.slice(1))
function resizeCan(el){
 const w=el.clientWidth,h=el.clientHeight
 const d=Math.min(devicePixelRatio,2)
 if(el.width!==Math.round(w*d)||el.height!==Math.round(h*d)){el.width=w*d;el.height=h*d}
 const g=el.getContext('2d');g.setTransform(d,0,0,d,0,0)
 return [g,w,h]
}
function drawMap(){
 if(!loaded)return
 const [g,w,h]=resizeCan(map)
 const near=getTip(side)
 const width=clamp(cm/zoom,.025,3)
 const k=w/width
 if(!drag&&(Math.abs(near[0]-center[0])*k>w*.45||Math.abs(near[1]-center[1])*k>h*.43))center=[...near]
 const X=x=>w/2+(x-center[0])*k,Y=y=>h/2-(y-center[1])*k
 mask=[k,w,h]
 g.fillStyle='#f0f3ef';g.fillRect(0,0,w,h)
 g.lineWidth=1;g.strokeStyle='#dfe6df';g.beginPath()
 for(let n=-50;n<=50;n++){
   const x=w/2+n*16,y=h/2+n*16
   if(x>=0&&x<=w){g.moveTo(x,0);g.lineTo(x,h)}
   if(y>=0&&y<=h){g.moveTo(0,y);g.lineTo(w,y)}
 }
 g.stroke()
 const dot=(x,y,r,c)=>{g.fillStyle=c;g.beginPath();g.arc(x,y,r,0,Math.PI*2);g.fill()}
 let selected='',best=Infinity
 g.font='11px Menlo,monospace';g.textAlign='center';g.textBaseline='middle'
 const pressed=pose.down||pose.active||[]
 for(const [i,z] of s.zones.entries()){
   const x=z.x+(kind==='accordion'&&i>6?(pose.offset||0):0)
   let col=pressed.includes(i)?'#ed8f5a':'#8c9c92',dx=near[0]-x,dy=near[1]-z.y
   const w1=z.w*k,h1=z.h*k
   if(z.a&&z.b){
    const a=z.a,b=z.b
    g.beginPath();g.moveTo(X(a[0]),Y(a[1]));g.lineTo(X(b[0]),Y(b[1]))
    g.lineWidth=pressed.includes(i)?3:1.5;g.strokeStyle=col;g.stroke()
    const t=clamp(((near[0]-a[0])*(b[0]-a[0])+(near[1]-a[1])*(b[1]-a[1]))/((b[0]-a[0])**2+(b[1]-a[1])**2||1),0,1)
    dx=near[0]-a[0]-t*(b[0]-a[0]);dy=near[1]-a[1]-t*(b[1]-a[1])
   }else{
    const dark=z.z>.009&&z.pivot
    g.beginPath()
    if(z.w===z.h&&s.zones.length===1)g.arc(X(x),Y(z.y),w1/2,0,Math.PI*2)
    else g.roundRect(X(x)-w1/2,Y(z.y)-h1/2,Math.max(.7,w1-1),h1,Math.min(4,w1*.15))
    g.fillStyle=pressed.includes(i)?'#ffcda9':dark?'#3d4e49':'#fbfcfa';g.fill()
    g.lineWidth=1;g.strokeStyle=col;g.stroke()
    if(w1>24&&h1>16){g.fillStyle=dark?'white':'#59675f';g.fillText(z.label,X(x),Math.max(10,Math.min(h-10,Y(z.y)+h1*.32)),w1-3)}
    dx=Math.max(0,Math.abs(dx)-z.w/2);dy=Math.max(0,Math.abs(dy)-z.h/2)
   }
   const d=Math.hypot(dx,dy)
   if(d<best){best=d;selected=z.label}
 }
 for(let i=0;i<2;i++){
   const pos=getTip(i),x=X(pos[0]),y=Y(pos[1])
   const color=i?'#d86022':'#158276'
   if(cmd[i].mode==='xyz'){const a=cmd[i].values;dot(X(a[0]),Y(a[1]),3,'#20322d')}
   dot(x,y,i===side?9:7,'white');dot(x,y,i===side?6.5:5,color)
 }
 $('target').textContent=best>.014?'区域外':('邻近 '+selected)
 $('span').textContent='视宽 '+Math.round(width*1000)+' mm'
}
function aim(e){
 if(!loaded||!mask)return
 const b=map.getBoundingClientRect(),[k,w,h]=mask
 setXYZ(center[0]+(e.clientX-b.x-w/2)/k,center[1]-(e.clientY-b.y-h/2)/k,null)
 drawMap()
}
map.onpointerdown=e=>{map.setPointerCapture(e.pointerId);drag=true;aim(e)}
map.onpointermove=e=>{if(drag)aim(e)}
map.onlostpointercapture=()=>{drag=null}
map.ondblclick=()=>{center=[...getTip(side)];drawMap()}
function magnify(d){center=[...getTip(side)];zoom=clamp(zoom*d,.05,9);drawMap()}
$('in').onclick=()=>magnify(1.55);$('out').onclick=()=>magnify(1/1.55)
map.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.0015))}

function setVolume(){
 if(gain)gain.gain.setValueAtTime(listen?row.gain*Number($('volume').value)*.01:0,audio.currentTime)
}
$('volume').oninput=setVolume
$('listen').onclick=async()=>{
 try{
  if(!audio){
   audio=new AudioContext({latencyHint:'interactive',sampleRate:48000})
   gain=audio.createGain();gain.connect(audio.destination)
  }
  await audio.resume()
  listen=!listen
  when=0;setVolume()
  $('listen').textContent=listen?'关闭监听':'开启监听'
  $('listen').classList.toggle('on',listen)
  $('listen').blur()
 }catch(e){say('音频设备不可用 · '+e.message)}
}
function sound(samples){
 if(!listen||!audio||audio.state!=='running')return
 const b=audio.createBuffer(1,samples.length,48000)
 b.getChannelData(0).set(samples)
 const src=audio.createBufferSource()
 src.buffer=b;src.connect(gain)
 if(!when||when<audio.currentTime){
   if(when)underruns++
   when=audio.currentTime+.088
 }
 src.start(when);when+=samples.length/48000
}
function displayWave(){
 const [g,w,h]=resizeCan(wave)
 g.fillStyle='#edf4f0';g.fillRect(0,0,w,h)
 g.strokeStyle='#d4e4db';g.beginPath()
 for(let i=0;i<w;i+=28){g.moveTo(i,0);g.lineTo(i,h)}
 g.moveTo(0,h/2);g.lineTo(w,h/2);g.stroke()
 const rows=records.slice(-18),highest=Math.max(.00001,...rows.map(x=>x.meta.peak))
 g.strokeStyle='#197b60';g.lineWidth=1.15;g.beginPath()
 const step=Math.ceil(18*960/w),shift=(18-rows.length)*960
 for(let j=0;j<rows.length;j++){
   const a=rows[j].pcm
   for(let i=0;i<a.length;i+=step){
     let mn=0,mx=0
     for(let n=i;n<Math.min(i+step,a.length);n++){mn=Math.min(mn,a[n]);mx=Math.max(mx,a[n])}
     const x=(shift+j*960+i)/(18*960)*w
     g.moveTo(x,h*.5-.47*h*mx/highest);g.lineTo(x,h*.5-.47*h*mn/highest)
   }
 }
 g.stroke()
}
// Frequency readout is diagnostic only. Use the raw radiated signal, including when muted.
function spectrum(){
 const size=8192,real=new Float64Array(size),imag=new Float64Array(size)
 const lines=records.slice(-9)
 let energy=0
 for(let j=0;j<lines.length;j++)for(let k=0;k<960;k++){
   const i=size-(lines.length-j)*960+k
   if(i<0)continue
   real[i]=lines[j].pcm[k]*(.5-.5*Math.cos(2*Math.PI*i/size));energy+=real[i]*real[i]
 }
 if(energy<1.e-10){$('freq').textContent='—';$('freq').title='';return}
 let j=0
 for(let i=1;i<size;i++){
  let bit=size>>1
  while(j&bit){j^=bit;bit>>=1}
  j|=bit
  if(i<j){const q=real[j];real[j]=real[i];real[i]=q}
 }
 for(let n=2;n<=size;n*=2){
  const ca=Math.cos(2*Math.PI/n),sa=-Math.sin(2*Math.PI/n)
  for(let i=0;i<size;i+=n){
   let a=1,b=0
   for(let k=i;k<i+n/2;k++){
    const t=k+n/2,r=real[t]*a-imag[t]*b,z=real[t]*b+imag[t]*a
    real[t]=real[k]-r;imag[t]=imag[k]-z;real[k]+=r;imag[k]+=z
    const c=a*ca-b*sa;b=a*sa+b*ca;a=c
   }
  }
 }
 let peak=4
 for(let i=0;i<=size/2;i++){
  real[i]=Math.log(Math.hypot(real[i],imag[i])+1.e-14)
  if(i>=4&&real[i]>real[peak])peak=i
 }
 const a=real[peak-1],b=real[peak],c=real[peak+1]||b
 const off=clamp((a-c)/(2*(a+c-2*b)||1),-.5,.5)
 $('freq').textContent=((peak+off)*48000/size).toFixed(1)+' Hz'
 if(['grand_piano','upright_piano','clavichord','harpsichord'].includes(kind)){
   // Compare salient low lines to the strongest partial. Do not use the key label.
   const lines=[]
   for(let n=5;n<=peak;n++){
     if(real[n]<b-2.3||real[n]<real[n-1]||real[n]<real[n+1])continue
     const x=real[n-1],y=real[n],z=real[n+1]
     const f=n+clamp(.5*(x-z)/(x-2*y+z||1),-.5,.5)
     const ratio=(peak+off)/f
     if(Math.abs(ratio-Math.round(ratio))<.045&&ratio<6.1)lines.push(f*48000/size)
   }
   if(lines.length){
     const note=Math.round(69+12*Math.log2(lines[0]/440))
     const name=['C','C♯','D','D♯','E','F','F♯','G','G♯','A','A♯','B'][note%12]+(Math.floor(note/12)-1)
     $('freq').title='单音低频谱线约 '+lines[0].toFixed(1)+' Hz'
     $('freq').textContent+=' · '+name
   }
 }
}
function meters(m){
 const hit=m.hit,energy=m.peak>1.e-6
 for(let i=0;i<2;i++){
   if(m.force[i]>shown[i]||seq>=heldForce[i]){
     shown[i]=m.force[i];heldForce[i]=seq+15
     $('f'+i).textContent=label(shown[i],2)+' N'
   }
 }
 if(seq===1||m.collision||m.blocked.some(Boolean)||hit||seq>=at+9){
   const state=m.collision?'双臂碰撞':m.blocked.some(Boolean)?'关节限位':hit?(energy?'接触 · 有声':'接触 · 弱或无声'):(energy?'余振':'未接触')
   $('status').textContent=state
   $('status').className='flag '+(m.collision||m.blocked.some(Boolean)||hit&&!energy?'warn':energy?'on':'')
   if(hit)at=seq
 }
 if(m.hit||m.strike){
   if(m.strike||!lastStrike||(!m.strike&&seq>Number(lastStrike)+75)){
    $('event').textContent=(seq*.02).toFixed(2)+' s　'+m.detail
    lastStrike=m.strike?seq:''
   }
 }
 if(m.collision)$('event').textContent='两条机械臂的连杆接触，建议先分开双臂'
 if(seq%3===0){displayWave();$('clock').textContent=(seq*.02).toFixed(2)+' s'}
 if(seq%7===0)spectrum()
 computed+=m.ms;count++
 if(seq%25===0){
   $('perf').textContent='48 kHz　·　'+(computed/count).toFixed(1)+' / 20 ms'+(underruns?'　·　欠载 '+underruns:'')
   computed=0;count=0
 }
}
function refresh(){
 if(!loaded)return
 view?.update(pose,side,cmd[side].mode==='xyz'?cmd[side].values:null)
 updateInputs();drawMap()
}
async function loop(ticket){
 // At most one 20 ms target ahead of the current solve. Queueing the next
 // request lets the native solver work during browser draw and audio setup.
 const pending=[]
 let nextSeq=0,due=performance.now(),lastPaint=0
 function issue(){
   advance()
   const action=structuredClone({cmd,pedals})
   const packet=post('step',{owner,kind,...action,seq:nextSeq++})
     .then(r=>r.arrayBuffer()).catch(error=>({error}))
   pending.push({action,packet})
 }
 while(ticket===gen){
   const stop=pause||document.hidden
   if(stop&&!pending.length){await delay(60);due=performance.now();when=0;continue}
   if(!stop)while(pending.length<2)issue()
   const {packet,action}=pending.shift()
   const buf=await packet
   if(ticket!==gen)return
   if(buf.error)throw buf.error
   const n=new DataView(buf).getUint32(0,true)
   const m=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,4,n)))
   const pcm=new Float32Array(buf,n+4)
   if(m.seq!==seq+1||pcm.length!==info.frames)throw Error('时钟不同步')
   if(!document.hidden)sound(pcm)
   seq=m.seq
   records.push({meta:m,action,pcm})
   if(records.length>3000)records.shift()
   const motion=!!m.parts&&Object.keys(m.parts).length>0
   const dynamic=changed||m.hit!==pose.hit||(m.hit&&motion)||m.collision||m.q.some((a,i)=>a.some((q,j)=>Math.abs(q-pose.q[i][j])>.0000005))
   pose=m
   if(dynamic)streak=9
   const now=performance.now()
   if((streak>0||changed)&&now-lastPaint>27){refresh();streak--;changed=false;lastPaint=now}
   meters(m)
   due+=20
   let slack=due-performance.now()
   if(slack< -20){due=performance.now();slack=0}
   if(listen&&when&&audio.state==='running'){
      const queued=1000*(when-audio.currentTime)
      if(queued<70)slack=0
      if(queued>95)slack=Math.max(slack,queued-95)
   }
   if(slack>.6&&!pause)await delay(slack)
 }
}
async function load(k){
 const ticket=++gen;pause=true;loaded=false;release();pressing=null
 if(gain)gain.gain.value=0
 when=0
 const init=list.find(a=>a.kind===k)
 row=init||list.find(a=>a.kind==='grand_piano')
 kind=row.kind;history.replaceState(null,'','#'+kind)
 $('legacy').href='/#'+(init?kind:(A.items.some(a=>a.kind===k)?k:kind))
 $('picker').value=kind
 $('title').textContent=row.name;$('family').textContent=family(row)+'　/　双臂 '+list.length+' 件'
 $('chain').textContent=row.chain
 failedToLoad('载入 '+row.name+' …')
 try{
   const [conf,source]=await Promise.all([
    post('open',{kind}).then(r=>r.json()),fetch('/arm-model/'+kind).then(r=>{if(!r.ok)throw Error('无模型');return r.arrayBuffer()})])
   if(ticket!==gen)return
   info=conf;owner=info.owner;s=info.spec;pose=info.pose;seq=0;side=1;records=[];center=[...s.home[1]];zoom=1;streak=5
   saved=readPose();cmd=saved?structuredClone(saved):standard()
   cm=s.bowAxis?.15:s.tools.includes('pick')?.125:clamp(s.span*.47,.14,.46)
   if(kind==='grand_piano'||kind==='upright_piano')cm=.36
   if(!view){
     try{view=makeView($('stage'),{pick:choose,move:setXYZ})}
     catch(e){console.warn(e);$('hint').textContent='WebGL 不可用，请在落点图上操作'}
   }
   if(view)view.load(source,s,pose)
   tuned=s.tuning||'按击面或握柄定位'
   $('ruler').textContent=kind==='grand_piano'||kind==='upright_piano'?'中央 Do　C4　／　低八度　C3':''
   $('guide').replaceChildren()
   const tip=document.createElement('strong');tip.textContent=s.preset.tip+' '
   $('guide').append(tip,s.guide)
   $('speed').value=s.preset.speed;$('speed').oninput()
   $('loading').hidden=true
   say(!init&&k?'此乐器需吹气，请从原试奏室进入':saved?'已载入个人起始位':'标准位 · '+tuned)
   at=-1;shown=[0,0];heldForce=[0,0];lastStrike='';computed=count=underruns=0
   $('event').textContent='等候第一次接触';$('pause').textContent='暂停';$('freq').textContent='—';$('perf').textContent='48 kHz'
   setPedals();controls();setVolume()
   pause=false;loaded=true;changed=true;refresh();displayWave()
   await loop(ticket)
 }catch(e){if(ticket===gen)fail(e)}
}
function download(data,ext){
 const a=document.createElement('a');a.href=URL.createObjectURL(data);a.download=kind+'-'+seq+'.'+ext;a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),10000)
}
$('wav').onclick=()=>{
 if(!records.length)return
 const raw=records.map(x=>x.pcm),bytes=raw.length*960*4
 const head=new ArrayBuffer(44),v=new DataView(head)
 function t(i,a){for(let j=0;j<a.length;j++)v.setUint8(i+j,a.charCodeAt(j))}
 t(0,'RIFF');v.setUint32(4,36+bytes,true);t(8,'WAVEfmt ');v.setUint32(16,16,true)
 v.setUint16(20,3,true);v.setUint16(22,1,true);v.setUint32(24,48000,true);v.setUint32(28,192000,true);v.setUint16(32,4,true);v.setUint16(34,32,true)
 t(36,'data');v.setUint32(40,bytes,true)
 download(new Blob([head,...raw],{type:'audio/wav'}),'wav')
}
$('log').onclick=()=>{
 if(!records.length)return
 const data={kind,spec:s,clock_hz:2400,sample_rate:48000,startsAtReset:records[0].meta.seq===1,block_s:.02,records:records.map(({action,meta})=>({action,meta}))}
 download(new Blob([JSON.stringify(data)],{type:'application/json'}),'json')
}
new ResizeObserver(()=>{if(loaded){drawMap();displayWave()}}).observe(map)
load(location.hash.slice(1))
