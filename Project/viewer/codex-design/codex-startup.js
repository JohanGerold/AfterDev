"use strict";
(() => {
const $ = s => document.querySelector(s);
const all = s => Array.from(document.querySelectorAll(s));
const clamp = (v, lo=0, hi=1) => Math.min(hi, Math.max(lo,v));
const mix = (a,b,t) => a+(b-a)*t;
const TAU = 2*Math.PI;
const motion = matchMedia("(prefers-reduced-motion: reduce)");
let paused = motion.matches, chapter=0, splitPhase=0, elapsed=0;
const bodies = ["solar","stack","earth","cube","shield"];
const protocols = ["UPI QR","SMTP","SQLite","SHA-256","R-01","R-02","R-05","PAYEE CHECK"];
const labels = ["UPI","SMTP","SQL","AUTH","PROOF","UPI","MAIL","DATA","AUTH",...protocols];
$("#fonts").media="all";

// A perspective camera looks down -Z. World height at the focus plane is two units.
const vertex = `#version 300 es
layout(location=0) in vec3 pos;
layout(location=1) in vec3 norm;
layout(location=2) in vec2 uv;
uniform vec3 center, size, angles;
uniform vec2 res;
uniform int surface;
out vec3 P,N,local;
out vec2 st;
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c);}
vec3 turn(vec3 p){
  p.xz=rot(angles.y)*p.xz;
  p.yz=rot(angles.x)*p.yz;
  p.xy=rot(angles.z)*p.xy;
  return p;
}
void main(){
  local=pos; st=uv;
  P=turn(pos*size)+center;
  N=turn(norm/size);
  float w=1.-P.z/4.5;
  gl_Position=surface<0?vec4(pos.xy,0.,1.):vec4(P.x*res.y/res.x,P.y,-P.z*.24,w);
}`;
const fragment = `#version 300 es
precision highp float;
precision highp int;
in vec3 P,N,local;
in vec2 st;
out vec4 pixel;
uniform float time, heat, tile, locked;
uniform sampler2D atlas;
uniform vec3 lamp;
uniform vec2 res;
uniform int surface, scene;
const vec3 fire=vec3(1.,.245,.024),amber=vec3(1.,.53,.17);
float sat(float x){return clamp(x,0.,1.);}
float hash(vec2 p){
  vec3 a=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
  a+=dot(a,a.yzx+33.33);
  return fract((a.x+a.y)*a.z);
}
float noise(vec2 p){
  vec2 i=floor(p), f=fract(p);
  f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float fog(vec2 p){return .54*noise(p)+.27*noise(p*2.14)+.13*noise(p*4.87)+.06*noise(p*10.2);}
float glow(float d,float k){return exp(-abs(d)*k);}
vec3 corona(vec2 p){
  vec2 v=p-vec2(.5,-.46);
  float r=length(v),d=r-.377;
  float a=atan(v.y,v.x);
  float waves=fog(vec2(a*23.-time*.35,10.*d+time*.12));
  return (fire*glow(d,12.)*(.55+waves)+amber*glow(d,95.)*1.6+vec3(1.,.88,.65)*glow(d,460.))*sat(1.+v.y*1.7);
}
vec3 sky(vec2 p){
  float ar=res.x/res.y;
  float t=time*.16;
  vec3 col=vec3(.016,.016,.024);
  if(scene==0){
    float x=p.x*min(1.12,2.55/ar);
    float d=.405+.094*x*x+.001*x*x*x*x-p.y;
    float clouds=fog(vec2(x*4.-t,d*11.+t*.3));
    float ray=noise(vec2(x*96./(1.7-p.y),t))*.45+noise(vec2(x*25.,t))*.55;
    float plume=clouds*clouds*(.6+ray);
    float edge=glow(x, .55)*.75+.25;
    float D=d+.008*(noise(vec2(x*46.+t,t))-0.5);
    if(d>0.){
      col+=fire*(.17+plume*2.15)*glow(d,10.)+vec3(.37,.065,.006)*glow(d,4.)*plume;
      col+=amber*glow(D,51.)*(.45+plume)+fire*glow(D,125.)*1.4;
    }else{
      col+=vec3(.62,.115,.018)*glow(d,13.)*(.32+plume)+fire*glow(d,70.)*.5;
      col+=vec3(.36,.085,.018)*glow(x,1.7)*glow(d+.16,6.);
      col+=amber*.24*glow(d+.04,220.)*plume;
    }
    col+=vec3(1.,.86,.67)*glow(d,250.)*1.9+amber*glow(d,52.)*.65;
    col+=fire*glow(p.x,9.)*glow(p.y-.47,5.)*(.9+ray)*1.25;
    col*=edge*(1.-smoothstep(.73,1.16,abs(p.x)/ar));
    col=mix(vec3(.016,.016,.024),col,smoothstep(.08,.31,p.y)*(1.-smoothstep(.68,1.,p.y)));
  }else if(scene==1){
    vec2 q=vec2(p.x*.5,p.y-.47);
    float d=length(q)-.356;
    col+=mix(fire,vec3(1.,.035,.008),max(0.,heat))*glow(d,12.)*.14;
    col+=(amber*glow(d,440.)*2.+fire*glow(d,48.))*max(0.,-heat);
    col+=fire*glow(length(q-vec2(lamp.x,lamp.y*-1.)*.5),9.)*.63;
    col*=smoothstep(.0,.2,p.y)*(1.-smoothstep(.76,1.,p.y));
  }else if(scene==2){
    vec2 q=vec2(p.x*.5,p.y);
    col+=corona(q+vec2(.50,-.99));
    float smoke=fog(vec2(q.x*6.+t,p.y*4.));
    col+=fire*glow(q.x-p.y*.65+.335,9.)*pow(1.-p.y,3.)*(.7+smoke*1.3);
    col+=amber*glow(q.x-p.y*.65+.335,38.)*pow(1.-p.y,6.);
  }else{
    vec2 q=vec2(p.x*.5,p.y-.50);
    float r=length(q);
    col=fire*glow(r,6.)*.63;
    if(scene==4){
      float cone=glow(q.x/(.12+max(0.,-q.y)),6.)*smoothstep(.0,.53,-q.y);
      col+=amber*cone*(.25+.2*noise(vec2(q.x*42.,time*.36)));
      for(int i=0;i<4;i++){
        float f=float(i),d=r-(.257+.068*f);
        float shine=pow(.5+.5*cos(atan(q.y,q.x)*2.+time*.55+f*.55),3.);
        col+=(fire*glow(d,94.)*.41+amber*glow(d,470.)*1.5+vec3(.29)*glow(d-.009,490.))*(.12+shine)*(.99-.21*f);
      }
    }
  }
  return col;
}
float ink(vec2 p){
  if(tile<0.||min(p.x,p.y)<.01||max(p.x,p.y)>.99)return 0.;
  return texture(atlas,(p+vec2(mod(tile,5.),floor(tile/5.)))/vec2(5.,4.)).r;
}
// Softbox and strip-light reflections plus a GGX microfacet point light.
vec3 studio(vec3 r,float rough){
  float a=r.y+.34*r.x;
  float b=r.x-.24*r.z;
  vec3 c=vec3(.055,.06,.085)+vec3(.18,.19,.23)*smoothstep(-.3,.65,a);
  c+=vec3(1.,.96,.89)*smoothstep(.37-rough,.4+rough,a)*(1.-smoothstep(.55-rough,.6+rough,a))*1.22;
  c+=vec3(.68,.78,1.)*glow(a+.39,19.)+vec3(.9,.94,1.)*glow(b+.73,22.);
  c+=fire*glow(b-.7,12.)*.94+amber*glow(r.y+.84,10.)*.88;
  c+=vec3(1.5)*glow(a-.18,95.);
  return c;
}
vec3 spec(vec3 n,vec3 v,vec3 l,vec3 f0,float rough){
  vec3 h=normalize(l+v);
  float nl=max(dot(n,l),.001),nv=max(dot(n,v),.001),nh=sat(dot(n,h));
  float a2=pow(rough,4.),k=pow(rough+1.,2.)*.125;
  float d=a2/(3.14159*pow(nh*nh*(a2-1.)+1.,2.));
  float g=nl/(nl*(1.-k)+k)*nv/(nv*(1.-k)+k);
  return min(vec3(3.),(f0+(1.-f0)*pow(1.-sat(dot(v,h)),5.))*d*g/(4.*nv));
}
void main(){
  vec2 p=vec2((gl_FragCoord.x*2.-res.x)/res.y,1.-gl_FragCoord.y/res.y);
  float grain=hash(gl_FragCoord.xy)-.5;
  if(surface==-1){
    vec3 c=sky(p)+grain*.021;
    pixel=vec4(c,scene>2?sat(c.r*.78):1.);
    return;
  }
  if(surface==-2){
    float dist=abs(p.x),y=abs(p.y-.46);
    float fade=1.-smoothstep(.105,.285,y);
    vec3 beam=fire*glow(dist,55.)*.88+amber*glow(dist,151.)+vec3(1.)*glow(dist,368.)*2.6;
    beam+=amber*glow(y-.033,190.)*glow(dist,9.)*.5;
    pixel=vec4(beam*fade,0.);return;
  }
  vec3 n=normalize(N),v=normalize(vec3(0.,0.,4.5)-P);
  float mark=0.,rim=0.;
  if(st.x>=0.){
    vec2 dx=vec2(.004,0.);
    mark=ink(st);
    vec2 bump=vec2(ink(st-dx)-ink(st+dx),ink(st-dx.yx)-ink(st+dx.yx));
    n=normalize(n+vec3(bump.x,-bump.y,0.)*.55);
    rim=length(bump);
  }
  float fres=pow(1.-sat(dot(n,v)),3.);
  float stripe=noise(vec2(local.x*5.,local.y*690.));
  vec3 r=reflect(-v,n);
  float hot=smoothstep(-.021,.021,p.x);
  vec3 metal=vec3(.82,.85,.94);
  vec3 shine=studio(r,.055);
  vec3 l=lamp-P;
  vec3 light=spec(n,v,normalize(l),vec3(.88,.66,.4),.36)/(1.+dot(l,l)*3.);
  vec3 col;
  if(surface==0){
    metal=mix(metal,vec3(1.,.51,.135),hot);
    float lip=smoothstep(.88,.97,max(abs(local.x),abs(local.y)));
    col=metal*(shine*(.55+lip*.61)+.105+stripe*.082);
    col+=hot*fire*(.32+.25*local.y+lip*.44)+fres*metal*.65;
    col+=light*mix(vec3(.34,.39,.5),amber,hot)+.17*fire*glow(p.x,2.);
    col=mix(col,(.55+shine*.67+rim*.42)*mix(vec3(.96,.976,1.),vec3(1.,.905,.57),hot),mark);
    float fade=1.-smoothstep(.76,.99,abs(p.x)*res.y/res.x);
    pixel=vec4((col+grain*.027)*fade,fade);return;
  }else if(surface==1){
    vec3 tint=mix(mix(fire,vec3(1.,.021,.003),max(0.,heat)),amber,locked);
    float edge=smoothstep(.83,.99,abs(local.y));
    float spot=glow(length(l),4.8);
    float rib=smoothstep(.1,.56,abs(n.x));
    col=metal*(shine*.32+.034+stripe*.028)+tint*(edge*.135+spot*.85+fres*.11+rib*spot);
    col+=light*tint*.92+vec3(1.,.85,.65)*glow(local.y-.98,190.);
    col+=tint*glow(local.y+1.,69.)*(.22+max(heat,0.)*1.2);
    col+=locked*amber*glow(local.y-.955,55.);
    if(local.z>1.001){
      if(mark<.45)discard;
      col=vec3(.84,.84,.9)*(.78+.19*local.x+shine*.29+rim*.28)+spot*amber;
    }
  }else if(surface==2){
    col=studio(r,.014)*.97+fres*vec3(.86,.78,.63)+amber*pow(sat(dot(r,normalize(vec3(-.8,.4,.1)))),18.)*3.;
    col+=fire*glow(r.x+.48,10.)+vec3(1.,.96,.84)*glow(r.x+.48,78.);
  }else if(surface==3){
    vec2 uv=vec2(atan(local.z,local.x),asin(clamp(local.y,-1.,1.)));
    float land=smoothstep(.42,.68,fog(uv*4.3));
    vec2 grid=fract(uv*vec2(26.,28.))-.5;
    float dotMask=1.-smoothstep(.22,.34,length(grid));
    col=vec3(.033,.026,.051)+land*dotMask*vec3(.88,.73,.65)*sat(.7+n.y)+fire*(fres+.4*pow(sat(n.y),4.));
  }else if(surface==4){
    float edge=max(abs(local.y),abs(local.x));
    col=shine*.24+vec3(.06,.02,.015)+amber*(light*.35+.35*fres);
    col+=fire*glow(edge-.924,19.)+amber*glow(edge-.947,95.)+.5*fire*glow(abs(local.z)-.93,16.);
    col+=amber*mark*1.55+fire*rim*.3;
  }else{
    col=shine*.69+(.54+stripe*.05)*metal+light*amber*.4+fres*amber*.65;
    col*=.84+.15*sign(local.x);
    col=mix(col,vec3(.18,.095,.05)+amber*.35,mark);
  }
  pixel=vec4(col+grain*.027,1.);
}`;

// Mesh vertices carry object-space position, normal and label coordinates.
function mesh(shape) {
  const a=[];
  const put=(p,n,uv=[-1,-1])=>a.push(...p,...n,...uv);
  function quad(p,q,r,s,n,m=n){
    put(p,n);put(q,n);put(r,m);put(r,m);put(s,m);put(p,n);
  }
  if(shape==="plane"){
    quad([-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0],[0,0,1]);
  }else if(shape==="ball"){
    const point=(x,y)=>[Math.cos(x)*Math.cos(y),Math.sin(y),Math.sin(x)*Math.cos(y)];
    for(let i=0;i<64;i++)for(let j=-16;j<16;j++){
      for(const [x,y] of [[0,0],[1,0],[1,1],[1,1],[0,1],[0,0]]){
        const p=point((i+x)*TAU/64,(j+y)*TAU/64);put(p,p);
      }
    }
  }else{
    const outline=[];
    const shield=shape==="shield",vault=shape==="vault";
    const radius=vault?.047:shape==="cube"?.11:.26;
    if(shield){
      outline.push([0,1],[.48,.84],[.96,.73],[.94,.02],[.87,-.25],[.67,-.54],[.35,-.81],[0,-1],[-.35,-.81],[-.67,-.54],[-.87,-.25],[-.94,.02],[-.96,.73],[-.48,.84]);
      outline.reverse();
    }else{
      for(let k=0;k<4;k++)for(let j=0;j<=8;j++){
        const t=TAU*(k+j/8)/4;
        outline.push([(k===0||k===3?1:-1)*(1-radius)+radius*Math.cos(t),(k<2?1:-1)*(1-radius)+radius*Math.sin(t)]);
      }
    }
    const rings=vault?[[.956,1],[1,.94],[1,-.94],[.956,-1]]:
      [[.877,1],[.904,.985],[.928,.91],[.947,1],[.974,.98],[.995,.85],[1,.68],[1,.12],[.975,.07],[.975,-.07],[1,-.12],[1,-.72],[.95,-1]];
    const layer=([x,y],[r,z])=>[x*r,y*r,z];
    const face=(p,n)=>put(p,n,[(p[0]+1)/2,(1-p[1])/2]);
    outline.forEach((pt,i)=>{
      const next=outline[(i+1)%outline.length];
      for(let j=1;j<rings.length;j++){
        const p=layer(pt,rings[j-1]),q=layer(next,rings[j-1]),r=layer(next,rings[j]),s=layer(pt,rings[j]);
        const u=q.map((x,k)=>x-p[k]),v=s.map((x,k)=>x-p[k]);
        const n=[u[2]*v[1]-u[1]*v[2],u[0]*v[2]-u[2]*v[0],u[1]*v[0]-u[0]*v[1]];
        quad(p,q,r,s,n.map(x=>x/Math.hypot(...n)));
      }
      for(const side of [1,-1]){
        if(vault&&side===1)continue;
        const p=layer(pt,side===1?rings[0]:rings.at(-1)),q=layer(next,side===1?rings[0]:rings.at(-1));
        const n=[shield?Math.sign(p[0]+q[0])*.052:0,0,side];
        const mid=[0,0,shield?side*1.32:side];
        if(side===1){face(p,n);face(q,n);face(mid,n);}
        else{put(p,n);put(q,n);put(mid,n);}
      }
    });
    if(vault){
      // Recessed steel profile, with a separate raised lip on each rib.
      const z=[1,1,.958,.958,1], frac=[0,.56,.66,.91,1];
      for(let j=0;j<24;j++)for(let k=0;k<4;k++){
        const x=-.956+1.912*(j+frac[k])/24,b=-.956+1.912*(j+frac[k+1])/24;
        const n=[(z[k]-z[k+1])/(b-x),0,1];
        for(const [X,Y,Z] of [[x,-1,z[k]],[b,-1,z[k+1]],[b,1,z[k+1]],[b,1,z[k+1]],[x,1,z[k]],[x,-1,z[k]]])put([X,Y*.956,Z],n);
      }
      for(const [x,y] of [[-1,-1],[1,-1],[1,1],[1,1],[-1,1],[-1,-1]])face([x,y,1.024],[0,0,1]);
    }
  }
  return new Float32Array(a);
}

function paintLabel(ctx,i){
  ctx.fillStyle=ctx.strokeStyle="white";
  ctx.lineWidth=11;ctx.lineCap="round";ctx.lineJoin="round";
  ctx.textAlign="center";ctx.textBaseline="middle";
  const label=labels[i];
  if(i<5){
    const glyphs=[
      "M97 59H161M97 83H161M97 59C155 59 155 110 97 110L142 154",
      "M79 68H177Q185 68 185 76V139Q185 147 177 147H79Q71 147 71 139V76Q71 68 79 68M73 73L128 115L183 73",
      "M80 76C80 50 176 50 176 76C176 102 80 102 80 76V139C80 165 176 165 176 139V76M80 107C80 133 176 133 176 107",
      "M100 97V76C100 38 156 38 156 76V97M89 97H167Q174 97 174 104V148Q174 155 167 155H89Q82 155 82 148V104Q82 97 89 97M128 119V133",
      "M128 51L174 69V106Q174 137 128 159Q82 137 82 106V69ZM108 103L122 117L150 87"
    ];
    ctx.stroke(new Path2D(glyphs[i]));
    ctx.font="bold 30px Arial";ctx.fillText(label,128,191);
  }else if(i<9){
    ctx.font="900 60px Arial";ctx.scale(1,2.25);ctx.fillText(label,128,59,155);
  }else{
    ctx.stroke(new Path2D("M84 103L115 134L168 75"));
    ctx.font="bold 28px Arial";ctx.fillText(label,128,177,186);
  }
}
const atlas=document.createElement("canvas");
atlas.width=1280;atlas.height=1024;
const ink=atlas.getContext("2d");
labels.forEach((_,i)=>{
  ink.save();ink.translate(i%5*256,Math.floor(i/5)*256);paintLabel(ink,i);ink.restore();
});

// A scene describes the same objects to both backends.
function compose(id,t,aspect,draw) {
  const slow=Math.sin(t*.67);
  if(id===0){
    const step=aspect*.392;
    const size=Math.min(.206,step*.346);
    for(let i=0;i<5;i++){
      const index=(i+t*.176+2.5)%5-2.5;
      const x=index*step;
      draw(0,[x,.073-.012*index*index+.025*Math.sin(i*2.66+t*1.25),.1*Math.cos(i*2+t)],
        [size,size,size*.29],[.17*Math.sin(i+t),.43*Math.cos(i*2.8+t*.85)+index*.19,.13*Math.sin(i*2+t*.46)],i);
    }
  }else if(id===1){
    const gap=clamp(1-Math.abs(splitPhase-1)),orbit=clamp(1-Math.abs(splitPhase-2));
    const locked=clamp(splitPhase-2);
    const fit=Math.min(1,aspect/.78);
    for(let i=0;i<4;i++){
      const angle=t*.55+i*TAU/4;
      const x=mix(i<2?(i?1:-1)*gap*.245:0,Math.cos(angle)*.46,orbit);
      const y=mix((1.5-i)*(.382-.041*locked),Math.sin(angle)*.59,orbit);
      const d=1-orbit*.52;
      draw(1,[x*fit,y*fit,(-.06+.19*Math.cos(angle)*orbit)*fit],
        [.457*d*fit,.166*d*fit,.255*d*fit],
        [-.13+.12*orbit*Math.sin(angle),mix(.54*Math.sin(t*.53+i*1.5+splitPhase*.86)+orbit*.62,.27,locked), i<2?gap*(i?-.1:.1):0],i+5);
    }
    draw(2,orb(t,aspect),Array(3).fill(.109*fit),[0,0,0]);
  }else if(id===2){
    const s=Math.min(aspect*.79,.665);
    draw(3,[0,-.09,0],[s,s,s],[.19,t*.19,-.27]);
  }else if(id===3){
    const k=t*.61, i=Math.round(k)%protocols.length;
    draw(4,[0,.044*slow,0],[.377,.377,.377],[-.21,.28*Math.cos(t*.92),-.055],9+i);
    $("#belt").style.transform="translate("+(-122*(8.5+k%8))+"px,-50%)";
  }else{
    draw(5,[0,.033*slow,0],[.313,.37,.087],[-.14,.44*slow,.04*Math.cos(t)]);
  }
}
function orb(t,ar){
  const s=Math.min(1,ar/.78);
  return [.51*Math.sin(t*1.16+.7)*s,.6*Math.sin(t*.72)*s,.54*Math.cos(t*1.16+.7)*s];
}

const shapes=["badge","vault","ball","ball","cube","shield"];
const meshes=new Map();
function webgl(gl,id){
  function program(vs,fs){
    const pr=gl.createProgram();
    for(const [type,src] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]){
      const shader=gl.createShader(type);
      gl.shaderSource(shader,src);gl.compileShader(shader);
      if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(pr,shader);gl.deleteShader(shader);
    }
    gl.linkProgram(pr);
    if(!gl.getProgramParameter(pr,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(pr));
    return pr;
  }
  const main=program(vertex,fragment);
  const loc={};
  for(const key of ["center","size","angles","res","surface","scene","time","heat","tile","lamp","atlas","locked"])loc[key]=gl.getUniformLocation(main,key);
  const buffers=new Map();
  function geometry(key){
    if(!buffers.has(key)){
      if(!meshes.has(key))meshes.set(key,mesh(key));
      const data=meshes.get(key),vao=gl.createVertexArray();
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);
      [3,3,2].forEach((n,i)=>{gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,32,i*12);});
      buffers.set(key,{vao,count:data.length/8});
    }
    const b=buffers.get(key);
    gl.bindVertexArray(b.vao);gl.drawArrays(gl.TRIANGLES,0,b.count);
  }
  const texture=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,atlas);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  const points=program(`#version 300 es
    uniform float t,dpr;
    out float brightness;
    float rand(float n){return fract(sin(n*24.721)*1551.88);}
    void main(){
      float i=float(gl_VertexID)+1.;
      float y=fract(rand(i)+t*(.018+rand(i+7.)*.071));
      float x=rand(i+3.)+.017*sin(i+t);
      gl_Position=vec4(2.*x-1.,2.*y-1.,0.,1.);
      gl_PointSize=dpr*(1.1+pow(rand(i+8.),5.)*3.6);
      brightness=sin(y*3.14159)*(.7+.3*sin(i+t*3.));
    }`,`#version 300 es
    precision highp float;
    in float brightness;out vec4 pixel;
    void main(){pixel=vec4(1.,.5,.2,0.)*brightness*exp(-length(gl_PointCoord-.5)*4.);}
  `);
  const tp=gl.getUniformLocation(points,"t"),dp=gl.getUniformLocation(points,"dpr");
  return (t,w,h)=>{
    const ar=w/h;
    gl.viewport(0,0,w,h);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.useProgram(main);
    gl.uniform1i(loc.scene,id);gl.uniform2f(loc.res,w,h);gl.uniform1f(loc.time,t);
    gl.uniform1f(loc.locked,id===1?clamp(splitPhase-2):0);
    gl.uniform1f(loc.heat,id===1?clamp(1-Math.abs(splitPhase-1))-clamp(1-Math.abs(splitPhase-2)):0);
    gl.uniform3fv(loc.lamp,id===1?orb(t,ar):[0,.43,.5]);
    gl.uniform1i(loc.surface,-1);
    gl.disable(gl.DEPTH_TEST);geometry("plane");
    if(id<3){
      gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);
      gl.useProgram(points);gl.bindVertexArray(null);
      gl.uniform1f(tp,t);gl.uniform1f(dp,w/gl.canvas.clientWidth);
      gl.drawArrays(gl.POINTS,0,id===0?540:180);
      gl.disable(gl.BLEND);gl.useProgram(main);
    }
    gl.enable(gl.DEPTH_TEST);
    if(id===0){gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);}
    compose(id,t,ar,(kind,center,size,angles,tile=-1)=>{
      gl.uniform1i(loc.surface,kind);gl.uniform1f(loc.tile,tile);
      gl.uniform3fv(loc.center,center);gl.uniform3fv(loc.size,size);gl.uniform3fv(loc.angles,angles);
      geometry(shapes[kind]);
    });
    if(id===0){
      gl.disable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);
      gl.uniform1i(loc.surface,-2);geometry("plane");gl.disable(gl.BLEND);
    }
  };
}

function fallback(ctx,id){
  function gradient(w,h,colors){
    const g=ctx.createLinearGradient(-w,-h,w,h);
    colors.forEach((color,i)=>g.addColorStop(i/(colors.length-1),color));return g;
  }
  function halo(x,y,r,color){
    const g=ctx.createRadialGradient(x,y,0,x,y,r);
    g.addColorStop(0,color);g.addColorStop(1,"transparent");
    ctx.fillStyle=g;ctx.fillRect(x-r,y-r,r*2,r*2);
  }
  function circle(r){ctx.beginPath();ctx.arc(0,0,r,0,TAU);}
  return (t,w,h)=>{
    ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,w,h);
    ctx.translate(w/2,h/2);ctx.scale(h*.5,h*.5);
    if(id===0){
      const ar=w/h, r=2.86*Math.max(1,ar/2.6)**2;
      ctx.save();ctx.translate(0,r-.15);
      for(const [blur,color,width] of [[.25,"#ff4800",.075],[.095,"#ff5500",.029],[.03,"#ff9e47",.008]]){
        circle(r);ctx.shadowBlur=blur*h;ctx.shadowColor=color;ctx.lineWidth=width;
        ctx.strokeStyle="#fff3cb";ctx.stroke();ctx.fillStyle="#08070a";ctx.fill();
      }
      ctx.restore();halo(0,0,.73,"#ff59005a");
    }else if(id===4||id===1&&chapter===2){
      for(let j=0;j<4;j++){
        circle(.52+.13*j);ctx.strokeStyle=gradient(.45,.4,["#201010","#ff913b","#271109","#8d421a"]);ctx.lineWidth=.009;ctx.stroke();
      }
    }else if(id===2)halo(-.45,-.89,1.11,"#ff5500");
    if(id<3)for(let j=1;j<180;j++){
      ctx.fillStyle="#ffaf6699";ctx.fillRect(Math.sin(j*77)*w/h,1-((j*.357+t*.04)%2),.005,.005);
    }
    compose(id,t,w/h,(kind,[x,y,z],[a,b],[rx,ry,rz],tile)=>{
      ctx.save();ctx.translate(x,-y);ctx.rotate(-rz);ctx.scale(1+z*.17,1+z*.17);
      if(kind===2||kind===3){
        const g=ctx.createRadialGradient(-a*.35,-a*.45,.01,0,0,a);
        const colors=kind===2?["#fff","#ffc46e","#292221","#080809","#f0eced","#372219"]:["#381f28","#17121e","#08080d","#060608","#20111a","#ff8432"];
        colors.forEach((c,i)=>g.addColorStop(i/5,c));circle(a);ctx.fillStyle=g;ctx.shadowColor="#ff6500";ctx.shadowBlur=.063*h;ctx.fill();
        if(kind===3){
          ctx.shadowBlur=0;ctx.fillStyle="#ffcfab88";
          for(let j=-25;j<26;j++)for(let k=0;k<80;k++){
            const phi=j*.06,theta=k*TAU/80+t*.16;
            if(Math.cos(theta)>0&&Math.sin(k*.51)+Math.cos(j*.48+k*.15)>0)ctx.fillRect(a*Math.sin(theta)*Math.cos(phi),a*Math.sin(phi),.008,.008);
          }
        }
      }else{
        const warm=kind===4||kind===0&&x>=0;
        ctx.scale(a*Math.cos(ry),b);ctx.transform(1,.12*Math.sin(ry),0,1,0,0);
        const colors=warm?["#fff0af","#d95c07","#6f1e00","#ff7f15","#ffe9b2"]:kind===5?["#fff","#bec3ca","#fff","#696974","#ffe7c8"]:["#cbc7be","#545662","#101017","#383944","#141419"];
        const path=new Path2D();
        if(kind===5){path.moveTo(0,1);path.quadraticCurveTo(1,.48,.95,-.72);path.lineTo(0,-1);path.lineTo(-.95,-.72);path.quadraticCurveTo(-1,.48,0,1);}
        else path.roundRect(-1,-1,2,2,kind===1?.04:.25);
        ctx.shadowColor=kind===1&&chapter===1?"#ff3520":"#ff6a00";ctx.shadowBlur=h*.036;
        ctx.fillStyle="#191619";ctx.translate(.09,.09);ctx.fill(path);ctx.translate(-.09,-.09);
        ctx.shadowBlur=0;ctx.fillStyle=gradient(.72,.82,colors);ctx.fill(path);ctx.lineWidth=.043;ctx.strokeStyle=gradient(.57,-.92,colors);ctx.stroke(path);
        if(kind===1)for(let j=-.96;j<1;j+=.077){
          ctx.fillStyle="#03030788";ctx.fillRect(j,-.96,.022,1.92);ctx.fillStyle="#ffbd823d";ctx.fillRect(j+.025,-.96,.008,1.92);
        }
        if(tile!==undefined){ctx.scale(1/128,1/128);ctx.translate(-128,-128);paintLabel(ctx,tile);}
      }
      ctx.restore();
    });
    if(id===0){
      const beam=ctx.createLinearGradient(0,-.62,0,.4);
      ["transparent","#fff7df","#fff","transparent"].forEach((c,i)=>beam.addColorStop(i/3,c));
      ctx.shadowColor="#ff5000";ctx.shadowBlur=h*.032;ctx.fillStyle=beam;
      for(let j=0;j<5;j++)ctx.fillRect(-.006,-.62,.012,1.02);ctx.shadowBlur=0;
    }
  };
}
function renderer(canvas,id){
  const gl=canvas.getContext("webgl2",{alpha:true,antialias:true,powerPreference:"high-performance"});
  if(!gl){
    canvas.dataset.backend="canvas2d";
    return fallback(canvas.getContext("2d"),id);
  }
  canvas.dataset.backend="webgl2";
  return webgl(gl,id);
}

// HTTPS/HTTP reads the extractor's file list. Local file origins commonly
// forbid JSON fetch, but can still display sibling numbered images.
const dialog=$("dialog"), mode=$("#mode"), flow=$("#flow"), solar=$("#solar");
const loadImage=src=>new Promise(resolve=>{
  const image=new Image();
  image.onload=()=>resolve(image);image.onerror=()=>resolve(null);image.src=src;
});
class ScrollFrameEngine {
  active=false;
  cache=new Map();
  urls=[];
  target=0;
  targetPos=0;
  smoothPos=0;
  preloading=false;
  async detect(){
    for(const dir of ["frames/","../design/frames/"]){
      try{
        if(location.protocol==="file:"){
          const file=i=>dir+"frame_"+String(i).padStart(4,"0")+".webp";
          const first=await loadImage(file(1));
          if(!first)continue;
          let lo=1,hi=2;
          while(hi<=9999&&await loadImage(file(hi))){lo=hi;hi*=2;}
          hi=Math.min(10000,hi);
          while(hi-lo>1){
            const mid=(lo+hi)>>1;
            if(await loadImage(file(mid)))lo=mid;else hi=mid;
          }
          if(!this.urls.length)this.install(Array.from({length:lo},(_,i)=>file(i+1)),first);
          return;
        }
        const res=await fetch(dir+"manifest.json",{cache:"no-cache"});
        if(!res.ok)continue;
        const urls=this.names(await res.json()).map(n=>dir+n);
        const first=await loadImage(urls[0]);
        if(first&&!this.urls.length){this.install(urls,first);return;}
      }catch{ /* No valid sequence at this location. Keep the live renderer. */ }
    }
  }
  names(json){
    if(!Array.isArray(json.files)||!json.files.length||json.files.length>10000||
      !json.files.every(n=>typeof n==="string"&&/^[\w-]+\.webp$/i.test(n)))throw Error("Choose a manifest from the frame extractor.");
    return json.files;
  }
  install(urls,first){
    this.urls=urls;this.cache.clear();this.cache.set(0,first);
    this.target=0;this.targetPos=0;this.smoothPos=0;this.current=false;
    this.show(true);
    this.preloadAll();
  }
  preloadAll(){
    if(this.preloading||this.urls.length>240)return;
    this.preloading=true;
    const order=[];
    for(let step of [4,2,1])for(let i=0;i<this.urls.length;i+=step)if(!order.includes(i))order.push(i);
    let idx=0;
    const next=()=>{
      const batch=[];
      while(idx<order.length&&batch.length<6){
        const k=order[idx++];
        if(!this.cache.has(k)){
          this.cache.set(k,null);
          batch.push(loadImage(this.urls[k]).then(img=>{
            if(!img){this.cache.delete(k);return;}
            this.cache.set(k,img);
            if(this.active&&this.target===k)this.paint(img);
          }));
        }
      }
      if(batch.length)Promise.all(batch).then(()=>setTimeout(next,16));
      else this.preloading=false;
    };
    next();
  }
  show(active){
    this.active=active;solar.hidden=active;flow.hidden=!active;
    mode.textContent=active?"Flow Video Frames":solar.dataset.backend==="canvas2d"?"Canvas Live":"3D Live Shader";
    mode.title=active?"Switch to live 3D shader":this.urls.length?"Show Google Flow frames":"Add Meshy AI or Google Flow frames";
    mode.setAttribute("aria-pressed",String(active));refresh();
  }
  paint(img){
    if(!img)return;
    const ctx=flow.getContext("2d"), s=Math.max(flow.width/img.width,flow.height/img.height);
    ctx.clearRect(0,0,flow.width,flow.height);
    ctx.drawImage(img,(flow.width-s*img.width)/2,(flow.height-s*img.height)/2,s*img.width,s*img.height);
  }
  scrub(f){
    this.targetPos=clamp(f)*(this.urls.length-1);
    if(paused)this.smoothPos=this.targetPos;
    this.drawIndex(Math.round(this.smoothPos));
  }
  step(dt){
    if(!this.active||!this.urls.length)return false;
    const diff=this.targetPos-this.smoothPos;
    if(Math.abs(diff)<.04){
      this.smoothPos=this.targetPos;
      this.drawIndex(Math.round(this.smoothPos));
      return false;
    }
    this.smoothPos=paused?this.targetPos:mix(this.smoothPos,this.targetPos,1-Math.exp(-dt*14));
    this.drawIndex(Math.round(this.smoothPos));
    return true;
  }
  drawIndex(i){
    fitCanvas(flow);
    this.target=clamp(i,0,this.urls.length-1);
    const hit=this.cache.get(this.target);
    if(hit){this.paint(hit);this.current=true;return;}
    for(let d=1;d<12;d++){
      const near=this.cache.get(this.target-d)||this.cache.get(this.target+d);
      if(near){this.paint(near);this.current=true;break;}
    }
    if(!this.current)this.paint(this.cache.get(0));
    if(!this.cache.has(this.target)){
      const k=this.target;
      this.cache.set(k,null);
      loadImage(this.urls[k]).then(img=>{
        if(!img){this.cache.delete(k);return;}
        this.cache.set(k,img);
        if(this.active&&this.target===k)this.paint(img);
      });
    }
  }
}
const frames=new ScrollFrameEngine();
mode.addEventListener("click",()=>frames.urls.length?frames.show(!frames.active):dialog.showModal());
dialog.addEventListener("click",e=>{if(e.target===dialog)dialog.close();});
$("dialog input").addEventListener("change",async e=>{
  const files=Array.from(e.target.files),report=$("dialog [role=status]");
  try{
    const manifest=files.find(f=>f.name==="manifest.json");
    if(!manifest)throw Error("Include manifest.json alongside the WebPs.");
    const names=frames.names(JSON.parse(await manifest.text()));
    const lookup=new Map(files.map(f=>[f.name,f]));
    if(names.some(n=>!lookup.has(n)))throw Error("Select all WebPs listed in the manifest.");
    const urls=names.map(n=>URL.createObjectURL(lookup.get(n)));
    const first=await loadImage(urls[0]);
    if(!first){urls.forEach(url=>URL.revokeObjectURL(url));throw Error("The first frame is unreadable.");}
    frames.install(urls,first);dialog.close();
  }catch(err){report.textContent=err.message;}
});

// Synthetic sink observations. The store's confirmation is deliberately invariant.
const agency="dev-agency@testupi", buyer="buyer-store@testupi";
const builds=[
  ["PAYEE_MISMATCH","The QR keeps the agency address. Copy A permits that route. The buyer’s payment sink records nothing."],
  ["MAIL_FALLBACK","The agency sender delivered the demo receipt. The buyer’s inbox stays empty without it."],
  ["FAKE_SUCCESS","Neither copy saved an order or delivered a receipt. The confirmation is only a screen."],
  ["VOLATILE_STORE","Both copies lost the order after restart. The fault affects both profiles."],
  ["BOTH_PASS","Both copies routed to the buyer, sent a receipt and retained the order after restart. Payment still needs human approval."]
];
let after=true;
function qr(seed){
  let s=17;
  for(const c of seed)s=(s*31+c.charCodeAt(0))>>>0;
  const path=document.createElementNS("http://www.w3.org/2000/svg","path");
  let d="";
  for(let x=0;x<25;x++)for(let y=0;y<25;y++){
    const dist=Math.min(...[[3,3],[21,3],[3,21]].map(([a,b])=>Math.max(Math.abs(a-x),Math.abs(b-y))));
    s=(Math.imul(1664525,s)+1013904223)>>>0;
    if(dist<2||dist===3||dist>4&&s>2147483647)d+="M"+x+" "+y+"h1v1h-1z";
  }
  path.setAttribute("d",d);$("#qr").replaceChildren(path);
}
function simulate(){
  const i=$("#build").selectedIndex,wrong=i===0,fake=i===2,lost=i===3||fake,clean=i===4;
  const addr=wrong?agency:buyer;
  qr(addr);
  all(".switch button").forEach((b,j)=>b.setAttribute("aria-pressed",String(j===Number(after))));
  $("#profile").textContent=after?"Copy B · Buyer only":"Copy A · Agency demo";
  $("#vpa").textContent=addr;$("#vpa").className=wrong?"bad":"";
  const payA=wrong?"Agency VPA":fake?"0 events":"Buyer VPA";
  const payB=wrong?"₹0 to buyer":fake?"0 events":"Buyer VPA";
  const rows=[
    ["Payment sink",payA,payB],
    ["Mail sink",fake?"0 receipts":"1 receipt",i===1||fake?"0 receipts":"1 receipt"],
    ["After restart",lost?"Missing":"Saved",lost?"Missing":"Saved"],
    ["Result",lost?"FAIL":"PASS",clean?"PASS":"FAIL"]
  ];
  // The dashboard graph visually compares Copy A (demo) vs Copy B (after handover).
  const dash=$("#hero-dash");
  const okAfter=clean&&after;
  dash.classList.toggle("is-clean",okAfter);
  dash.classList.toggle("is-demo",!after);
  $("#dash-phase").textContent=after?"After handover":"Agency demo";
  const aOk=!lost, bOk=clean;
  const lineA=aOk?"M24 58 C160 54 270 50 410 48 C540 46 660 46 796 44":"M24 166 C160 168 270 172 410 174 C540 174 660 174 796 174";
  const lineB=!after
    ?(aOk?"M24 62 C160 58 270 54 410 52 C540 52 660 52 796 52":"M24 168 C160 170 270 173 410 174 C540 174 660 174 796 174")
    :(bOk?"M24 62 C160 58 270 54 410 52 C540 50 660 49 796 48"
      :aOk?"M24 62 C160 58 270 54 410 52 C455 54 480 166 545 170 C635 174 715 174 796 174"
      :"M24 170 C160 172 270 174 410 174 C540 174 660 174 796 174");
  $("#line-a").setAttribute("d",lineA);
  $("#area-a").setAttribute("d",lineA+" L796 174 L24 174 Z");
  $("#area-a").setAttribute("fill",okAfter?"url(#g-ok)":"url(#g-a)");
  $("#line-b").setAttribute("d",lineB);
  $("#area-b").setAttribute("d",lineB+" L796 174 L24 174 Z");
  $("#area-b").setAttribute("fill",okAfter?"url(#g-ok)":"url(#g-b)");
  const yA=aOk?44:174, yB=!after?(aOk?52:174):(bOk?48:174);
  $("#dot-a").setAttribute("cy",String(yA));
  $("#dot-b").setAttribute("cy",String(yB));
  $("#dot-b-ring").setAttribute("cy",String(yB));
  const valA=aOk?"100%":"0%", valB=!after?"Pending":["₹0","0 sent","0 saved","0 saved","100%"][i];
  $("#tag-a").textContent=valA; $("#tag-a").setAttribute("y",String(aOk?34:160));
  $("#tag-b").textContent=valB; $("#tag-b").setAttribute("y",String(yB<90?66:160));
  $("#dash-a").textContent=valA;
  $("#dash-a").className=aOk?(okAfter?"good":""):"bad";
  $("#dash-b").textContent=valB;
  $("#dash-b").className=after?(clean?"good":"bad"):"warn";
  $("#dash-icon").setAttribute("href",["#pay","#mail","#check","#data","#check"][i]);
  $("#dash-detail").textContent=after?[
    "Diverted to dev","Receipts stopped","Never saved","Wiped on restart","Ready for review"
  ][i]:"Buyer run pending";
  $("#dash-alert").style.color=after?clean?"#30d158":"#ff8a7a":"#ffb36b";
  $("#checks").replaceChildren(...rows.map(([title,a,b])=>{
    const row=document.createElement("tr");
    for(const value of [title,a,after?b:"Pending"]){
      const cell=document.createElement("td");
      cell.textContent=value;
      if(/^(0 |₹0|Missing|FAIL)/.test(value))cell.className="bad";
      else if(value==="Agency VPA")cell.className="warn";
      if(value==="PASS"&&clean&&after)cell.className="good";
      row.append(cell);
    }
    return row;
  }));
  $("#reason").textContent=after?builds[i][0]:"COPY A · "+(lost?"FAIL":"PASS");
  $("#verdict").textContent=after?clean?"BOTH_PASS":"NOT READY FOR HANDOVER":"BUYER RUN PENDING";
  $("#verdict").className=after?clean?"good":"bad":"";
  $("#explain").textContent=after?(clean?"":lost?"BOTH_FAIL · ":"CLIENT_GAP · ")+builds[i][1]:
    wrong?"The agency received the payment event. Compare the QR address with the buyer’s before accepting the demo.":
    lost?"The shop shows success, but the independent check already failed. Switch to the buyer run to compare.":"The demo passed with agency access. Switch to the buyer run to test what survives.";
}
all(".switch button").forEach((b,i)=>b.onclick=()=>{after=!!i;simulate();});
$("#build").onchange=simulate;
all(".traps a").forEach((a,i)=>a.onclick=()=>{$("#build").selectedIndex=i;after=true;simulate();});
simulate();

const chapters=all(".chapters button");
const scenes=[
  ["Copy A runs the release with agency access. The checkout works and a test receipt arrives.","COPY A · PASS"],
  ["Copy B runs the same build with buyer credentials alone. The QR still points to the agency and the receipt disappears.","PAYEE_MISMATCH · CLIENT_GAP"],
  ["Local payment and mail sinks record what actually arrived. A restart tests whether the order survived.","PAYMENT · MAIL · PERSISTENCE"],
  ["The evidence locks into a hash chain. The failed checks stay on record for a human to review.","PROOF LOCKED · REVIEW REQUIRED"]
];
function setChapter(i){
  chapter=i;
  chapters.forEach((b,j)=>b.setAttribute("aria-pressed",String(i===j)));
  $(".chapters").style.setProperty("--progress",(i+1)*25+"%");
  $("#story").textContent=scenes[i][0];$("#signal").textContent=scenes[i][1];$("#signal").className=i===1?"bad":"";
  if(paused)splitPhase=i;
}
const split=$("#split"),stage=$(".stage");
chapters.forEach((button,i)=>button.onclick=()=>{
  const range=split.offsetHeight-stage.offsetHeight;
  setChapter(i);
  if(range>0)window.scrollTo({top:split.offsetTop+range*(i+.5)/4,behavior:"instant"});
  refresh();
});
setChapter(0);
for(let j=0;j<3;j++)for(const s of protocols){
  const span=document.createElement("span");span.textContent=s+"  ·";$("#belt").append(span);
}
const menu=$("#menu");
function panel(open){
  menu.setAttribute("aria-expanded",String(open));$("#links").classList.toggle("open",open);
}
menu.onclick=()=>panel(!$("#links").classList.contains("open"));
document.addEventListener("click",e=>{if(!menu.contains(e.target))panel(false);});
document.addEventListener("keydown",e=>{if(e.key==="Escape")panel(false);});
const headline=$("#risk h2"),words=headline.textContent.split(" ").map(word=>{
  const span=document.createElement("span");span.textContent=word+" ";return span;
});
headline.replaceChildren(...words);
const reveal=all(".reports,.features,.traps,.sim,.spaces,.horizon");
const io=new IntersectionObserver(entries=>{
  for(const entry of entries)if(entry.isIntersecting)entry.target.classList.add("seen");
},{threshold:.01,rootMargin:"0px 0px 180px"});
reveal.forEach(el=>{el.classList.add("reveal");io.observe(el);});
const canvases=bodies.map((id,index)=>({el:$("#"+id),index,visible:false,draw:null}));
const activeObserver=new IntersectionObserver(entries=>{
  for(const e of entries)canvases.find(c=>c.el===e.target).visible=e.isIntersecting;
  refresh();
});
for(const item of canvases){
  activeObserver.observe(item.el);
  item.el.addEventListener("webglcontextlost",e=>{e.preventDefault();item.draw=null;});
  item.el.addEventListener("webglcontextrestored",()=>{item.draw=null;refresh();});
}
function fitCanvas(el){
  const ratio=Math.min(2,devicePixelRatio||1,Math.sqrt(1750000/Math.max(1,el.clientWidth*el.clientHeight)));
  const w=Math.max(1,Math.round(el.clientWidth*ratio)),h=Math.max(1,Math.round(el.clientHeight*ratio));
  if(el.width!==w||el.height!==h){el.width=w;el.height=h;}
}
const cards=all(".lit .glass");
let pointer=false,tx=0,ty=0,x=0,y=0,moving=false;
function lamp(){
  x=mix(x,tx,paused?1:.16);y=mix(y,ty,paused?1:.16);
  for(const card of cards){
    const r=card.getBoundingClientRect();
    if(r.bottom<0||r.top>innerHeight)continue;
    card.style.setProperty("--x",x-r.left+"px");card.style.setProperty("--y",y-r.top+"px");
  }
  moving=Math.abs(x-tx)+Math.abs(y-ty)>.5;
}
document.addEventListener("pointermove",e=>{
  if(e.pointerType==="touch"||!e.target.closest(".lit")){pointer=false;return;}
  tx=e.clientX;ty=e.clientY;pointer=moving=true;request();
});
document.addEventListener("focusin",e=>{
  const card=e.target.closest(".lit .glass");if(!card)return;
  const r=card.getBoundingClientRect();tx=r.left+r.width/2;ty=r.top+48;moving=true;request();
});
let dirty=true,queued=false,last=0;
function request(){
  if(!queued&&!document.hidden){queued=true;requestAnimationFrame(tick);}
}
function refresh(){
  for(const el of reveal)if(!el.classList.contains("seen")){
    const r=el.getBoundingClientRect();
    if(r.top<innerHeight+150&&r.bottom>-50)el.classList.add("seen");
  }
  dirty=true;request();
}
function layout(){
  const r=headline.getBoundingClientRect();
  const progress=paused?1:clamp((innerHeight*.89-r.top)/(innerHeight*.44+r.height*.28));
  words.forEach((s,i)=>{
    const f=clamp(progress*(words.length+2)-i);
    s.style.color="rgb("+[209,213,219].map((a,k)=>Math.round(mix(a,[9,10,15][k],f))).join(",")+")";
  });
  const top=$(".deck").getBoundingClientRect().top;
  const frac=clamp(scrollY/Math.max(1,scrollY+top-110));
  $(".dashboard").style.transform="rotateX("+(paused?0:23*(1-frac)**2)+"deg) translateY("+(paused?0:22*(1-frac))+"px)";
  const heroSpan=Math.max(1,$("#top").offsetHeight-innerHeight*.45);
  const flowFrac=clamp(scrollY/heroSpan);
  if(frames.active&&$("#top").getBoundingClientRect().bottom>0)frames.scrub(paused?0:flowFrac);
  const range=split.offsetHeight-stage.offsetHeight;
  if(range>0){
    const i=clamp(Math.floor(-split.getBoundingClientRect().top/range*4),0,3);
    if(chapter!==i)setChapter(i);
  }
  if(!pointer){tx=innerWidth*(.5+.33*Math.sin(scrollY*.004));ty=innerHeight*.51;}
  moving=true;
}
function tick(now){
  queued=false;
  const dt=last?Math.min((now-last)/1000,.06):0;last=now;
  if(!paused)elapsed+=dt;
  if(dirty)layout();
  if(moving)lamp();
  splitPhase=paused?chapter:mix(splitPhase,chapter,1-Math.exp(-dt*6));
  let animate=frames.step(dt);
  for(const c of canvases){
    if(!c.visible||c.el.hidden)continue;
    if(!c.draw){
      c.draw=renderer(c.el,c.index);
      if(c.el===solar&&!frames.active&&solar.dataset.backend==="canvas2d")mode.textContent="Canvas Live";
    }
    if(dirty)fitCanvas(c.el);
    if(dirty||!paused)c.draw(elapsed,c.el.width,c.el.height);
    animate=true;
  }
  dirty=false;
  if(moving||animate&&!paused)request();
}
function pause(value){
  paused=value;
  document.body.classList.toggle("paused",value);
  const btn=$("#pause");
  btn.textContent=value?"▶":"Ⅱ";
  btn.setAttribute("aria-pressed",String(value));
  btn.setAttribute("aria-label",value?"Resume motion":"Pause motion");
  refresh();
}
$("#pause").onclick=()=>pause(!paused);
motion.addEventListener("change",()=>pause(motion.matches));
for(const type of ["load","resize","hashchange","scroll","pageshow"])window.addEventListener(type,refresh,{passive:true});
document.addEventListener("visibilitychange",()=>{last=0;refresh();});
document.fonts.ready.then(refresh);
frames.show(false);frames.detect();pause(paused);
})();
