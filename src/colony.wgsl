// RETINA / culture M2000. All distances are in culture cells, y grows down.
// The microscope pass has no access path to the nutrient construction code.
struct Params {
    tick:u32, seed:u32, w:u32, h:u32,
    t:f32, study:u32, pad0:u32, pad1:u32,
    brush:vec4f, viewer:vec4f,
}
struct Cell {
    position:vec2f, velocity:vec2f,
    fuel:f32, recall:f32, turn:f32, receptor:f32,
}
struct Agar {
    // Two volatile secretions, available food, slow fibre mass
    juice:vec4f,
    // Gray-Scott U/V, iron uptake in matrix, recent local traffic
    life:vec4f,
}
struct Mark { carbon:atomic<u32>, iron:atomic<u32> }
@group(0) @binding(0) var<uniform> clock:Params;
@group(0) @binding(1) var<storage,read_write> cells:array<Cell>;
@group(0) @binding(2) var<storage,read> wet:array<Agar>;
@group(0) @binding(3) var<storage,read_write> dst:array<Agar>;
@group(0) @binding(4) var<storage,read_write> medium:array<vec4f>;
@group(0) @binding(5) var<storage,read_write> votes:array<atomic<u32>>;
@group(0) @binding(6) var<storage,read_write> marks:array<Mark>;
@group(0) @binding(7) var<storage,read_write> film:array<u32>;
@group(0) @binding(8) var<storage,read_write> fibril:array<vec2f>;
fn lace(k:u32)->vec2f {return fibril[k*2u+(clock.tick&1u)];}
fn newer(k:u32)->vec2f {return fibril[k*2u+1u-(clock.tick&1u)];}
fn explorer(id:u32)->bool{return ((id>>12u)&255u)<65u;}
const size=vec2f(2560.0,1440.0);
const mid=vec2f(1280.0,720.0);
const xmax=vec2i(2559,1439);
// Browser preview may use a 2x coarser grid and 500k cells. Default = film.
override n:u32=2000000u;
override pitch:u32=1u;
const pi=3.14159265;
fn hash(a:u32)->u32 {
    var x=a; x^=x>>16u; x*=0x7feb352du; x^=x>>15u; x*=0x846ca68bu; x^=x>>16u;
    return x;
}
fn rnd(x:u32)->f32 {return f32(hash(x)>>8u)*(1.0/16777216.0);}
fn key(p:vec2i)->u32 {return u32(p.x)*0x64a13727u+u32(p.y)*0x9e3779b9u+clock.seed;}
fn noise(p:vec2f)->f32 {
    let i=vec2i(floor(p)); let f=fract(p); let u=f*f*(3.-2.*f);
    let k=key(i);
    return mix(mix(rnd(k),rnd(k+0x64a13727u),u.x),mix(rnd(k+0x9e3779b9u),rnd(k+0x02d8b0e0u),u.x),u.y);
}
fn fbm(p:vec2f)->f32 {
    return 0.54*noise(p)+0.27*noise(p*2.19+31.7)+0.13*noise(p*4.45-12.4)+0.06*noise(p*9.3);
}
fn bell(x:f32)->f32 {return exp(-x*x);}
fn sat(x:f32)->f32 {return clamp(x,0.,1.);}
fn sq(x:f32)->f32 {return x*x;}
fn ix(i:vec2i)->u32 {let j=vec2u(clamp(i,vec2i(0),xmax)); return j.x/pitch+(2560u/pitch)*(j.y/pitch);}
fn rotor(t:f32)->vec2f {return vec2f(cos(t),sin(t));}
fn turn(d:vec2f,a:f32)->vec2f {let z=rotor(a);return vec2f(d.x*z.x-d.y*z.y,d.y*z.x+d.x*z.y);}
fn hand(p:vec2f)->f32 {
    if(abs(clock.brush.z)<0.01){return 0.;}
    let d=(p-clock.brush.xy)/max(1.,clock.brush.w);
    return clock.brush.z*exp(-dot(d,d));
}
fn shock()->f32 {
    return max(clock.viewer.w,smoothstep(39.,39.15,clock.t)*(1.-smoothstep(40.5,42.,clock.t)));
}
// A set of curved capillary nutrient sources, an annular feeding zone and
// a high-affinity central well. Built once. No texture, path assignment or target.
fn reservoir(p:vec2f)->vec4f {
    let a=fbm(p*.0054+7.);
    let b=fbm(p*.016-4.);
    let c=fbm(p*.0028-17.);
    let d=fbm(p*.0081+32.);
    let micro=noise(p*.080);
    let warp=vec2f(a-.5,d-.5)*98.+vec2f(b-.5,micro-.5)*10.;
    let pool=fbm((p+warp*5.)*vec2f(.003,.0041));
    let stria=bell((pool-.49)*11.);
    let old=sat(0.005+0.73*smoothstep(.34,.72,c+.60*(a-.5))+.35*stria+.16*(b-.5));
    var z=p-mid+warp*.87;
    z.y+=z.x*.050;
    let x=z.x/1030.;
    let roof=pow(max(0.,1.-x*x),1.26);
    let base=pow(max(0.,1.-x*x),1.03);
    let top=-374.*roof*(1.-x*.16)+23.*sin(x*4.6);
    let low=313.*base*(1.+x*.18)+21.*sin(x*4.6);
    let side=max(0.,abs(z.x)-1030.);
    let dt=length(vec2f(side,z.y-top));
    let db=length(vec2f(side,z.y-low));
    let fold=length(vec2f(side,z.y-top+120.*roof+22.));
    let rim=length(vec2f(side,z.y-low-91.*base-12.));
    let near=1.-smoothstep(1.,1.12,abs(x));
    let in_eye=smoothstep(-16.,29.,min(z.y-top,low-z.y))*near;
    let iris=z-vec2f(16.,-40.);
    let r=length(iris);
    let theta=atan2(iris.y,iris.x);
    let spoke=vec2f(cos(theta+.032*sin(r*.034)+.036*sin(r*.015+theta*5.)),sin(theta+.054*sin(r*.022)));
    let ray=noise(spoke*57.+r*.004);
    let coarse=noise(spoke*14.-r*.005);
    let radial=sat(.15+.85*ray+.74*(coarse-.52));
    let rings=smoothstep(152.,193.,r)*(1.-smoothstep(307.,354.,r));
    let pupil=1.-smoothstep(126.,165.,r);
    let rimI=bell((r-342.)/18.);
    let frill=bell((r-162.-24.*(coarse-.5))/13.);
    let irisFood=(.39+.59*radial)*rings+.80*rimI+.66*frill+1.34*pupil;
    let aperture=(1.-smoothstep(21.,49.,length((iris+vec2f(52.,65.))*vec2f(.91,1.17))))+
                 (1.-smoothstep(6.,17.,length(iris+vec2f(94.,37.))));
    let vein=smoothstep(.60,.76,a+.5*(c-.5)+.15*(micro-.5));
    let food= max(irisFood*in_eye,near*(1.04*bell(dt/(27.+29.*a))+
             .71*bell(db/(12.+20.*d))+
             (.22+.52*a)*bell(fold/21.)+.38*bell(rim/18.)+ .21*bell(dt/135.)));
    let gradient=min(min(dt,db),max(0.,r-320.)+max(0.,z.y-low)+max(0.,top-z.y));
    let light=-gradient*.00215+near*(.23*bell(dt/64.)+.155*bell(db/40.)+
              .091*bell(fold/35.)+.024*bell(rim/30.))+
              in_eye*(.35*rimI+.15*frill+.44*pupil+.28*rings*radial+.10*(1.-r/340.))-.81*aperture;
    let second=sat(.01+food*(1.+.54*(b-.5)+.31*(c-.5))-.99*aperture+
                 .18*vein+.128*in_eye+.086*stria);
    return vec4f(old,second,0.86*old+1.11*c+.24*d,light+.45*(a-.5)+.145*(b-.5));
}
@compute @workgroup_size(16,16)
fn prepare(@builtin(global_invocation_id) gid:vec3u) {
    let p=(vec2f(gid.xy)+.5)*f32(pitch); let k=ix(vec2i(p));
    let m=reservoir(p);medium[k]=m;
    fibril[k*2u]=vec2f(0.);fibril[k*2u+1u]=vec2f(0.);
    let inoc=select(0.,.43,noise(p*.078)>.819);
    dst[k]=Agar(vec4f(0.,0.,m.x,0.),vec4f(1.-inoc,inoc,0.,0.));
}
@compute @workgroup_size(256)
fn seed_cells(@builtin(global_invocation_id) gid:vec3u) {
    let i=gid.x;if (i>=n){return;}
    let k=hash(i+clock.seed);
    let p=vec2f(rnd(k+1u),rnd(k+2u))*(size-4.)+2.;
    let v=rotor(rnd(k+3u)*6.2831853);
    cells[i]=Cell(p,v,rnd(k+4u)*.7+.2,0.,0.,rnd(k+5u));
}
fn phase(p:vec2f)->f32 {
    if(clock.study==2u) {return 0.;}
    let start=12.85+p.x*.00435+sin(.007*p.y)*.48;
    return smoothstep(start,start+1.98,clock.t);
}
fn sense(p:vec2f,scout:bool,iron:bool,change:f32,energy:f32,urge:f32)->f32 {
    let k=ix(vec2i(p));let g=wet[k]; let f=medium[k];
    let a=select(g.juice.x,g.juice.y,iron);
    let b=select(g.juice.y,g.juice.x,iron);
    let path=a/(.17+a)-.31*b/(.29+b);
    let photo=mix(f.z,f.w,change);
    let food=g.juice.z;
    let crowded=max(0.,g.life.w-3.4);
    if(scout){
        let filament=lace(k);
        return .43*filament.x/(.34+filament.x)+.11*filament.y+
            .58*photo+.53*food+.26*g.life.y+.05*g.juice.w-
            .022*min(crowded,10.)+.89*hand(p);
    }
    let strength=mix(1.,.46,change*(1.-food));
    return (1.-urge)*strength*(path+.105*g.juice.w)+
        (.33+.45*(1.-energy))*food+
        mix(.72,1.65,change)*photo+.09*g.life.y-.066*min(crowded,7.)
        +hand(p)*1.54;
}
fn flow(p:vec2f)->vec2f {
    // Solenoidal shear waves in the medium, sampled by both life and deposits.
    let q=p*.012; let time=clock.t*2.84;
    return vec2f(3.56*sin(q.y*1.52+time*.5)+1.75*cos(q.y*3.7-time),
        2.56*sin(q.x*1.65-time*.46)+1.27*cos(q.x*4.1+time*.61))
        +vec2f(1.,-1.)*1.72*sin((q.x+q.y)*.86+time*.68)
        +vec2f(.87,1.)*1.67*sin((q.x-q.y*.87)*2.61-time*.5)
        +vec2f(1.,.68)*.76*cos((q.x*.68-q.y)*6.3-time*1.7);
}
@compute @workgroup_size(256)
fn walk(@builtin(global_invocation_id) gid:vec3u) {
    let i=gid.x;if(i>=n){return;}
    var agent=cells[i]; let p=agent.position;let k=ix(vec2i(p));
    let g=wet[k];let r=agent.receptor;
    let id=hash(i*0x45d9f3bu+clock.seed);
    let rand=hash(id+clock.tick*0x9e3779b9u);
    let iron=(id&255u)<46u;let scout=explorer(id);
    let v=normalize(agent.velocity);
    let change=phase(p); let collapse=shock();
    let energy=agent.fuel;
    let meal=g.juice.z/(1.+.036*g.life.w);
    let memory=agent.recall;
    let famine=sat((memory-meal)*3.5);
    let urge=sat(famine*.77+collapse+.39*change*(1.-energy)+2.45*change*(1.-change));
    let span=select(mix(4.7,22.,r*r)+4.*change*(1.-energy)+4.*famine,mix(5.,27.,r),scout);
    let theta=select(mix(.76,.37,r),.37,scout);
    let heading=p+v*span;
    let left=p+turn(v,-theta)*span;
    let right=p+turn(v,theta)*span;
    let f=sense(heading,scout,iron,change,energy,urge);
    let l=sense(left,scout,iron,change,energy,urge);
    let h=sense(right,scout,iron,change,energy,urge);
    let jitter=rnd(rand)-.5;
    var intent=select(-1.,1.,l<h);
    if(f>=max(l,h)) {intent=0.;}
    if(f<min(l,h) && change<.5){intent=sign(jitter);}
    let spin=mix(agent.turn,intent,.77);
    let angle=select(spin*(.49-.29*r+.15*change)+jitter*(.17+.18*(1.-energy)+.12*famine+.72*collapse),
                     .38*spin+.17*jitter+collapse*jitter,scout);
    let speed=select(.70+.55*r+.22*energy+change*1.31*(1.-energy)+.66*famine+3.*change*(1.-change),1.07+.63*r,scout)*(.94+.12*rnd(rand+1u));
    var velocity=turn(v,angle)*speed;
    var pos=p+velocity;
    if(collapse>.0){pos+=collapse*(flow(p)+rotor(rnd(rand+3u)*6.2831853)*(1.22+4.4*r));}
    if(pos.x<1. || pos.x>=size.x-1.){velocity.x=-velocity.x;}
    if(pos.y<1. || pos.y>=size.y-1.){velocity.y=-velocity.y;}
    pos=clamp(pos,vec2f(1.),size-1.1);
    let fuel=sat(energy+.044*(meal-energy)-.0013*speed+.0016);
    cells[i]=Cell(pos,velocity,fuel,mix(memory,meal,.034),spin,r);
    atomicAdd(&votes[ix(vec2i(pos))],select(select(1u,1024u,iron),1048576u,scout));
}

// One explicit reaction/diffusion step plus secretion and remodelling.
@compute @workgroup_size(16,16)
fn matrix(@builtin(global_invocation_id) gid:vec3u) {
    let i=vec2i(gid.xy)*i32(pitch);let p=vec2f(i)+.5*f32(pitch);let k=ix(i);
    let collapse=shock();
    let m=medium[k]; let change=phase(p);
    let fresh=sat(mix(m.x,m.y,change)+hand(p));
    var j=i;
    if(collapse>0.){ j=clamp(vec2i(round(vec2f(i)-flow(p)*collapse)),vec2i(0),xmax); }
    let g=wet[ix(j)];let a=wet[ix(j+vec2i(0,i32(pitch)))];let b=wet[ix(j-vec2i(0,i32(pitch)))];
    let c=wet[ix(j+vec2i(i32(pitch),0))];let d=wet[ix(j-vec2i(i32(pitch),0))];
    let lap=(a.juice+b.juice+c.juice+d.juice)-4.*g.juice;
    let ll=(a.life+b.life+c.life+d.life)-4.*g.life;
    let packed=atomicExchange(&votes[k],0u);
    let traffic=vec2f(f32(packed&1023u),f32((packed>>10u)&1023u));
    let tips=f32(packed>>20u);
    let total=traffic.x+traffic.y+.58*tips;
    let web=lace(ix(j));
    let neighbours=lace(ix(j+vec2i(0,i32(pitch))))+lace(ix(j-vec2i(0,i32(pitch))))+lace(ix(j+vec2i(i32(pitch),0)))+lace(ix(j-vec2i(i32(pitch),0)));
    let thread=clamp((web.x+.064*(neighbours.x-4.*web.x))*(.844-.086*collapse)+tips*(.065+.46*fresh),0.,24.);
    let aged=sat(web.y*(.988-.05*collapse)+.007*(neighbours.y-4.*web.y)+(.004+.032*fresh)*smoothstep(.13,1.28,thread)*(1.-web.y));
    fibril[2u*k+1u-(clock.tick&1u)]=vec2f(thread,aged);
    let food=sat(g.juice.z+.095*lap.z+.115*(fresh-g.juice.z)-.043*g.juice.z*min(total,16.));
    let famine=sat(1.-fresh*3.);
    let evaporation=.083+.102*famine+.276*collapse+.49*change*(1.-change);
    let pher=min(vec2f(32.),(g.juice.xy+.087*lap.xy)*(1.-evaporation)+
            traffic*(.039+.23*food)*(1.-.85*collapse));
    let u=g.life.x;let v=g.life.y;let f=.028+.014*food;let kill=.059+.005*(1.-food);
    let uvv=u*v*v;
    let uu=sat(u+.17*ll.x-uvv+f*(1.-u));
    let vv=sat(v+.079*ll.y+uvv-(f+kill)*v+.0037*min(1.,pher.x+pher.y)*food);
    let mass=g.juice.w;
    let sustain=smoothstep(.065,.7,fresh);
    let resorb=.012+.023*(1.-sustain)+.092*collapse+.085*change*(1.-change);
    let growth=(.013+.034*food)*sustain*(.23*min(1.,total)+.59*smoothstep(.55,5.,pher.x+pher.y)+.39*vv);
    let tissue=sat(mass+.014*lap.w+growth*(1.-mass)-resorb*mass);
    let stain=sat(g.life.z+.026*ll.z+.038*(pher.y/(.7+pher.x+pher.y)-g.life.z));
    let count=mix(g.life.w,total,.18);
    dst[k]=Agar(vec4f(pher,food,tissue),vec4f(uu,vv,stain,count));
}
// Observation only, no optical parameter enters the solver.
fn camera()->vec3f {
    if(clock.viewer.z>0.){return clock.viewer.xyz;}
    let t=clock.t;
    let a=smoothstep(-1.,11.5,t); let b=smoothstep(10.,18.9,t);
    let c=smoothstep(16.7,29.5,t);let d=smoothstep(26.8,38.35,t);
    let z=exp(mix(mix(mix(log(214.),log(1160.),a),log(455.),b),log(2550.),d));
    let p0=vec2f(810.+t*10.2,794.-t*11.7);
    let p1=mix(mix(p0,vec2f(887.,683.),a),vec2f(907.,732.),b);
    let p2=mix(p1,vec2f(1175.,478.),c)+vec2f(-22.,7.)*sin(c*3.14159);
    if(clock.study==1u && t<27.){
        return vec3f(select(vec2f(1160.,449.),vec2f(1624.,633.),t>18.),select(629.,379.,t>18.));
    }
    return vec3f(mix(p2,mid,d),z);
}
fn center()->vec2f{return .5*vec2f(f32(clock.w),f32(clock.h));}
fn drop(x:vec2i,iron:bool,value:f32) {
    if(any(x<vec2i(0))||x.x>=i32(clock.w)||x.y>=i32(clock.h)){return;}
    let k=u32(x.y)*clock.w+u32(x.x);
    let count=u32(value+.5);
    if(iron){atomicAdd(&marks[k].iron,count);}else{atomicAdd(&marks[k].carbon,count);}
}
@compute @workgroup_size(256)
fn bodies(@builtin(global_invocation_id) gid:vec3u) {
    let i=gid.x;if(i>=n){return;}
    let agent=cells[i];let cam=camera();let scale=f32(clock.w)/cam.z;
    let p=(agent.position-cam.xy)*scale+center()-.5;
    if(any(p<vec2f(-6.))||any(p>2.*center()+6.)){return;}
    let id=hash(i*0x45d9f3bu+clock.seed);
    let iron=(id&255u)<46u;let scout=explorer(id);
    let e=agent.fuel; let r=agent.receptor;
    let strength=select((.12+e*1.78)*(.50+.79*r),(.11+.7*e),scout);
    let body=normalize(agent.velocity);
    let radius=clamp(scale*(select(.159+.117*r,.104,scout)),.46,2.9);
    let h=clamp(.39*scale,0.,4.0);
    let point=1.-smoothstep(1.20,2.12,scale);
    if(point>0.){
        let j=vec2i(floor(p));let q=fract(p);
        let gain=strength*166.*scale*point;
        drop(j,iron,gain*(1.-q.x)*(1.-q.y)); drop(j+vec2i(1,0),iron,gain*q.x*(1.-q.y));
        drop(j+vec2i(0,1),iron,gain*(1.-q.x)*q.y);drop(j+vec2i(1),iron,gain*q.x*q.y);
    }
    if(point<1.){
        let w=i32(ceil(radius*1.5+h));
        for(var y= -w;y<=w;y++){for(var x= -w;x<=w;x++){
            let j=vec2i(round(p))+vec2i(x,y);let dd=vec2f(j)-p;
            let dotp=dot(dd,body);let q=dd-body*clamp(dotp,-h,h*.64);
            let d2=dot(q,q)/sq(radius);
            if(d2<3.4){drop(j,iron,192.*strength*(1.-point)*exp(-1.58*d2)*(.76+.24*dotp/max(1.,h)));}
        }}
    }
}
fn material(k:u32)->vec4f {
    let f=wet[k];let s=f.juice.xy;let web=newer(k);
    return vec4f(s.x,s.y,f.juice.w,.068*web.x+.55*web.y+.054*f.life.y);
}
fn samplePlate(p:vec2f)->vec4f {
    let q=p/f32(pitch)-.5;let step=i32(pitch);
    let j=vec2i(floor(q))*step;let a=fract(q);
    return mix(mix(material(ix(j)),material(ix(j+vec2i(step,0))),a.x),
             mix(material(ix(j+vec2i(0,step))),material(ix(j+vec2i(step,step))),a.x),a.y);
}
fn height(v:vec4f)->f32 {return .31*log(1.+v.x+v.y)+v.z+.42*v.w;}
fn stainAt(p:vec2f)->f32 {return wet[ix(vec2i(p))].life.z;}
fn bubble(position:vec2f,spacing:f32,scale:f32,chance:f32)->f32{
    let pos=position+vec2f(1.7,1.)*clock.t+1.7*rotor(clock.t*.92);
    let k=key(vec2i(floor(pos/spacing)));
    if(rnd(k)<chance){return 0.;}
    let r=spacing*(.032+.137*sq(rnd(k+27u)));
    let dx=(fract(pos/spacing)-(.3+.4*vec2f(rnd(k+1u),rnd(k+2u))))*spacing;
    let len=length(dx);let c=len-r;
    let fade=smoothstep(.55,3.3,r*scale);
    let f=.56/scale+.13*r;
    let slope=dot(dx,vec2f(.79,.61))/max(len,.01);
    return fade*(bell(c/f)*(-.115+.102*slope)+.075*bell((c+1.2*f)/f)-.035*bell(c/(r*.84))+
        .20*bell((len-r*.64)/f)*pow(max(0.,slope),9.));
}
fn specimen(p:vec2f)->vec2f {
    let i=vec2i(clamp(p,vec2f(0.),center()*2.-1.));
    let k=u32(i.y)*clock.w+u32(i.x);
    return vec2f(f32(atomicLoad(&marks[k].carbon)),f32(atomicLoad(&marks[k].iron)))/192.;
}
@compute @workgroup_size(16,16)
fn photograph(@builtin(global_invocation_id) gid:vec3u) {
    if(gid.x>=clock.w||gid.y>=clock.h){return;}
    let cam=camera();let scale=f32(clock.w)/cam.z;
    let pix=vec2f(gid.xy);let screen=(pix+.5-center())/center().x;
    let pos=cam.xy+screen*(cam.z*.5);
    let z=dot(screen,screen);
    let u=noise(pos*.025);let v=noise(pos*.194);let w=noise(pos*.64);
    let p=pos+vec2f(v-.5,w-.5)*.27;
    let outOfFocus=smoothstep(.24,.71,abs(screen.y+.31*screen.x+.13*sin(clock.t*.56)));
    let k=gid.y*clock.w+gid.x;
    let c=samplePlate(p);let stepL=(.66+1.44*outOfFocus)/scale+.21;
    let a=samplePlate(p+vec2f(.79,.61)*stepL);let b=samplePlate(p-vec2f(.79,.61)*stepL);
    let l=samplePlate(p+vec2f(.61,-.79)*stepL);let r=samplePlate(p-vec2f(.61,-.79)*stepL);
    let mean=(a+b+l+r)*.25;
    let body=mix(c,mean,.04+.66*outOfFocus);
    let haze=(samplePlate(p+vec2f(4.,3.))+samplePlate(p-vec2f(3.,4.))+
              samplePlate(p+vec2f(-8.,4.))+samplePlate(p+vec2f(6.,-6.)))*.25;
    let high=height(b)-height(a);let ridge=height(c)-height(mean);
    let grain=rnd(key(vec2i(gid.xy))+clock.tick*211u)-.5;
    let led=1.003-.096*z+.034*(u-.5)+.019*(v-.5)+.017*(w-.5);
    let lightCloud=noise(pos/303.+vec2f(.09,.16)*sin(.31*clock.t));
    let beam=bell(screen.x*.81-screen.y*.54-.26*sin(clock.t*.49));
    var bg=vec3f(1.,.963,.876)*(led+.055*(lightCloud-.53)-.052*(1.-beam));
    // Suspended sub-millimetric vacuoles, fixed to the liquid layer. No guide sampling.
    let vac=bubble(pos,32.,scale,0.73)+bubble(pos+118.91,79.,scale,.81);
    bg+=vec3f(.82,.72,.60)*vac;
    let live=specimen(pix);let off=vec2f(1.,0.);
    let blurred=(specimen(pix+off)+specimen(pix-off)+specimen(pix+off.yx)+specimen(pix-off.yx))*.25;
    let dotInk=mix(live,blurred,.17+.64*outOfFocus);
    let blood=body.y;
    let skin=body.z;
    let pigment=stainAt(p);
    let rough=.70+.51*v+.38*(w-.5);
    let wetness=.39*height(mean)+.61*height(c);
    let soot=rough*(.27*log(1.+body.x)+.88*skin*(1.-.91*pigment)+.207*body.w)+1.17*dotInk.x;
    let red=rough*(.30*log(1.+blood)+1.27*pigment*skin+.54*body.w)+1.36*dotInk.y;
    let stain=.13*haze.z+.009*(haze.x+haze.y)+.034*haze.w;
    let density=vec3f(1.04,1.1,1.06)*soot+vec3f(.48,1.74,2.37)*red+
        vec3f(.29,.87,1.53)*stain;
    let floorInk=vec3f(.042,.032,.03);
    var color=floorInk+(bg-floorInk)*exp(-density);
    color+=vec3f(.93,.73,.51)*clamp(high*.28+.22*ridge,-.14,.14);
    let edge=clamp(live-blurred,vec2f(0.),vec2f(1.));
    color+=vec3f(.86,.69,.41)*sat(dot(edge,vec2f(.155,.23)));
    let sheen=smoothstep(.035,.35,high+.32*ridge)*smoothstep(.16,.60,wetness);
    let pearl=smoothstep(.33,1.18,dot(live,vec2f(1.)))*smoothstep(.70,.98,w);
    color+=vec3f(1.,.77,.47)*(.071*sheen+.117*pearl);
    color+=.014*grain+.019*(w-.5);
    film[k]=pack4x8unorm(vec4f(color,1.));
}
