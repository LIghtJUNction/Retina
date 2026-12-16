// All fields and agent dynamics live in the same WGSL module as the native build.
const $ = id => document.getElementById(id);
const film = document.querySelector("canvas");
const mode = $("density");
if (new URL(location.href).searchParams.get("mode") === "full") mode.value = "full";
const mask = $("mask"), start = $("start");
let serial = 0, device, paused = false, wide = false, dose = 1, shock = 0;
let pointer = null;
const controls = [...document.querySelectorAll("nav button")];
const lock = state => controls.forEach(b => b.disabled = state);
lock(true);
const names = [
  ["prepare", "pitch"], ["seed_cells", "n"], ["walk", "n", "pitch"],
  ["matrix", "pitch"], ["bodies", "n"], ["photograph", "pitch"]
];

function brush(e) {
  const r = film.getBoundingClientRect();
  pointer = [(e.clientX-r.left)/r.width-.5,(e.clientY-r.top)/r.width-.5,
             (e.buttons & 2) ? -1 : dose];
}
film.addEventListener("pointerdown", e => {film.setPointerCapture(e.pointerId); brush(e)});
film.addEventListener("pointermove", e => {if (film.hasPointerCapture(e.pointerId)) brush(e)});
for(const t of ["pointerup","pointercancel","lostpointercapture"]) film.addEventListener(t,()=>pointer=null);
film.oncontextmenu = e => e.preventDefault();
window.onblur = () => pointer=null;
function selectDose(d) {
  dose=d; $("feed").setAttribute("aria-pressed",d>0);
  $("repel").setAttribute("aria-pressed",d<0);
}
$("feed").onclick = ()=>selectDose(1);
$("repel").onclick = ()=>selectDose(-1);
$("stir").onclick = ()=>{shock=12; pause(false)};
function pause(value) {paused=value;$("pause").textContent=value?"继续":"暂停"}
$("pause").onclick = ()=>pause(!paused);
$("view").onclick = ()=>{wide=!wide; $("view").textContent=wide?"跟随镜头":"看全景"};
function camera(t) {
  if(wide) return [1280,720,2550];
  const mix=(a,b,u)=>a+(b-a)*u;
  const smooth=(lo,hi)=>{const x=Math.max(0,Math.min(1,(t-lo)/(hi-lo)));return x*x*(3-2*x)};
  const a=smooth(-1,11.5), b=smooth(10,18.9), c=smooth(16.7,29.5), d=smooth(26.8,38.35);
  const s=Math.sin(c*3.14159);
  return [mix(mix(mix(mix(810+t*10.2,887,a),907,b),1175,c)-22*s,1280,d),
          mix(mix(mix(mix(794-t*11.7,683,a),732,b),478,c)+7*s,720,d),
          Math.exp(mix(mix(mix(Math.log(214),Math.log(1160),a),Math.log(455),b),Math.log(2550),d))];
}
function note(head,info) {
  mask.hidden=false;
  $("heading").textContent=head;
  $("help").textContent=info;
}
function fail(id,error) {
  if(id!==serial)return;
  ++serial;lock(true);device?.destroy();device=null;
  console.error(error);
  note("这次没能启动模拟",error.message || "请换用支持 WebGPU 的浏览器，或使用桌面版。");
  start.hidden=false;start.textContent="重新尝试";
  $("status").textContent="可从右上角 GitHub 下载 Rust 桌面版。";
}
async function begin(){
  const id=++serial;
  pause(false);shock=0;wide=false;pointer=null;
  $("view").textContent="看全景";
  const control=$("control").checked,full=mode.value==="full";
  const pitch=full?1:2, n=full?2000000:500000;
  const width=full?1280:768, height=width*9/16;
  const rows=1440/pitch, cols=2560/pitch, area=rows*cols;
  lock(true);start.hidden=true;device?.destroy();device=null;
  $("clock").textContent="0.0 s";
  $("status").textContent=full?"200 万个体 · 完整网格":"50 万个体 · 轻量网格";
  note("正在准备培养皿","读取计算着色器…");
  try{
    const adapter=await navigator.gpu?.requestAdapter({powerPreference:"high-performance"});
    if(!adapter)throw Error("浏览器未提供 WebGPU。请在系统浏览器中打开，或使用桌面版。");
    if(id!==serial)return;
    const gpu=await adapter.requestDevice();
    if(id!==serial){gpu.destroy();return}
    device=gpu;
    gpu.lost.then(v=>fail(id,Error("设备已断开，请切换到 50 万模式后重试。"+v.message)));
    gpu.onuncapturederror=e=>fail(id,e.error);
    const response=await fetch("src/colony.wgsl");
    if(!response.ok)throw Error("未找到计算着色器，请从项目主页打开。");
    const mod=gpu.createShaderModule({code:await response.text()});
    const report=await mod.getCompilationInfo();
    const errors=report.messages.filter(m=>m.type==="error");
    if(errors.length)throw Error(errors.map(m=>m.lineNum+" "+m.message).join("\n").slice(0,300));
    if(id!==serial)return;
    const U=GPUBufferUsage;
    const alloc=(size,usage=U.STORAGE)=>gpu.createBuffer({size,usage});
    const fields=[alloc(area*32),alloc(area*32)];
    const uniform=alloc(64,U.UNIFORM|U.COPY_DST),agents=alloc(n*32),env=alloc(area*16);
    const votes=alloc(area*4),marks=alloc(width*height*8,U.STORAGE|U.COPY_DST);
    const output=alloc(width*height*4,U.STORAGE|U.COPY_SRC),threads=alloc(area*16);
    const bgl=gpu.createBindGroupLayout({entries:Array.from({length:9},(_,binding)=>({
      binding,visibility:GPUShaderStage.COMPUTE,
      buffer:{type:binding===0?"uniform":binding===2?"read-only-storage":"storage"}
    }))});
    const groups=[0,1].map(i=>gpu.createBindGroup({layout:bgl,
      entries:[uniform,agents,fields[i],fields[1-i],env,votes,marks,output,threads]
        .map((buffer,binding)=>({binding,resource:{buffer}}))}));
    const layout=gpu.createPipelineLayout({bindGroupLayouts:[bgl]});
    const pipelines=await Promise.all(names.map(([entryPoint,...params])=>
      gpu.createComputePipelineAsync({layout,compute:{entryPoint,module:mod,
        constants:Object.fromEntries(params.map(k=>[k,k==="n"?n:pitch]))}})));
    if(id!==serial)return;
    film.width=width;film.height=height;
    // Read the exact packed RGBA buffer, including in browsers without a WebGPU swapchain.
    const ctx=film.getContext("2d",{alpha:false});
    const staging=alloc(width*height*4,U.MAP_READ|U.COPY_DST);
    const raw=new ArrayBuffer(64), u=new Uint32Array(raw), f=new Float32Array(raw);
    u.set([0,0x51edb10d,width,height,0,control?2:0]);
    const count=Math.ceil(n/256);
    let phase=0,step=-180,last=0,wasWide=null;
    function tick(){
      const t=step/30, warm=step<0;
      const cam=camera(t);
      u[0]=step+180;f[4]=t;
      f.fill(0,8);
      if(pointer&&!warm)f.set([cam[0]+pointer[0]*cam[2],cam[1]+pointer[1]*cam[2]*9/16,pointer[2],
                              Math.max(11,cam[2]*.052)],8);
      if(wide)f.set(cam,12);
      f[15]=Math.min(1,shock/7);
      gpu.queue.writeBuffer(uniform,0,raw);
      const enc=gpu.createCommandEncoder();
      if(!warm) enc.clearBuffer(marks);
      const pass=enc.beginComputePass();
      function run(k,group,x,y=1){
        pass.setPipeline(pipelines[k]); pass.setBindGroup(0,groups[group]); pass.dispatchWorkgroups(x,y);
      }
      if(step===-180){run(0,1,cols/16,rows/16);run(1,0,count)}
      if(!paused){run(2,phase,count);run(3,phase,cols/16,rows/16);phase=1-phase}
      if(!warm){run(4,phase,count);run(5,phase,width/16,height/16)}
      pass.end();
      if(!warm){
        enc.copyBufferToBuffer(output,0,staging,0,width*height*4);
        $("clock").textContent=t.toFixed(1)+" s";
        wasWide=wide;
      }
      gpu.queue.submit([enc.finish()]);
      if(!paused){step++;shock=Math.max(0,shock-1)}
    }
    while(step<0){
      if(id!==serial)return;
      $("help").textContent="培养中 · "+(180+step)+" / 180";
      for(let i=0;i<4;i++)tick();
      await gpu.queue.onSubmittedWorkDone();
    }
    if(id!==serial)return;
    $("help").textContent="即将显示第一帧…";
    $("status").textContent=(control?"对照组 · ":"")+"按住培养皿可投喂或驱离，扰动会打散组织。";
    async function loop(time){
      if(id!==serial)return;
      try{
        if((!paused||wasWide!==wide)&&time-last>=1000/30-1){
          last=time;
          if(paused)step--;
          tick();
          if(paused)step++;
          await staging.mapAsync(GPUMapMode.READ);
          if(id!==serial)return;
          const pixels=new Uint8ClampedArray(staging.getMappedRange());
          ctx.putImageData(new ImageData(pixels,width,height),0,0);
          staging.unmap();
          if(!mask.hidden){mask.hidden=true;lock(false)}
        }
        if(id===serial)requestAnimationFrame(loop);
      }catch(err){fail(id,err)}
    }
    requestAnimationFrame(loop);
  }catch(err){fail(id,err)}
}
start.onclick=begin;
mode.onchange=$("reset").onclick=$("control").onchange=begin;
