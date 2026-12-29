// Pulse fullscreen pass. Seconds 0–3 Welch, 3–6 Blood, 6–10 Pulse signature.
struct Clock { @size(16) time:f32 }
@group(0) @binding(0) var<uniform> clock:Clock;
@vertex fn fullscreen(@builtin(vertex_index) i:u32)->@builtin(position) vec4f {
  return vec4f(vec2f(f32((i<<1u)&2u),f32(i&2u))*2.-1.,0.,1.);
}
fn line(p:vec2f,a:vec2f,b:vec2f)->f32 {
  let h=b-a;return length(p-a-h*clamp(dot(p-a,h)/dot(h,h),0.,1.));
}
fn box(p:vec2f,b:vec2f)->f32 {
 let d=abs(p)-b;return length(max(d,vec2f(0)))+min(max(d.x,d.y),0.);
}
fn glyph(p:vec2f,id:i32)->f32 {
 let q=p-vec2f(.32,.65);
 let ring=abs(length(q)-.29);
 switch id {
 case 0:{return min(box(p-vec2f(.09,.5),vec2f(.09,.5)),min(line(p,vec2f(.14,.6),vec2f(.62,.07)),line(p,vec2f(.31,.42),vec2f(.65,.94)))-.084);}
 case 1:{return min(max(ring-.084,-box(q-vec2f(.28,.104),vec2f(.18,.087))),box(q-vec2f(0,-.014),vec2f(.284,.065)));}
 case 2:{return min(ring-.086,box(p-vec2f(.036,.805),vec2f(.087,.535)));}
 case 3:{return min(max(ring-.09,-q.y),min(box(q-vec2f(-.29,-.19),vec2f(.09,.193)),box(q-vec2f(.29,-.015),vec2f(.09,.37))));}
 case 4:{
   let bowl=abs(length(vec2f(max(p.x-.36,0.),p.y-.322))-.23)-.092;
   return min(box(p-vec2f(.09,.50),vec2f(.09,.50)),max(bowl,.09-p.x));
 }
 case 5:{return box(p-vec2f(.09,.5),vec2f(.092,.50));}
 case 6:{
 let path=array<vec2f,13>(vec2f(.53,.43),vec2f(.4,.36),vec2f(.22,.36),vec2f(.105,.42),vec2f(.09,.51),vec2f(.16,.59),vec2f(.31,.64),vec2f(.47,.68),vec2f(.54,.75),vec2f(.53,.87),vec2f(.41,.94),vec2f(.21,.94),vec2f(.078,.87));
 var d=1.;
 for(var j=1;j<13;j++){d=min(d,line(p,path[j-1],path[j]));}
 return d-.084;}
 default:{return length(p-vec2f(.10,.89))-.113;}
 }
}
fn word(p:vec2f,logo:bool,t:f32)->f32 {
 let ids=array<i32,7>(0,1,1,2,3,2,7);
 let xs=array<f32,7>(0.,.82,1.61,2.43,3.60,4.48,5.29);
 let lid=array<i32,6>(4,3,5,6,1,7);
 let lx=array<f32,6>(0.,.84,1.67,1.97,2.71,3.53);
 var d=99.;
 for(var i=0;i<7;i++){
   if logo && i==6 {break;}
   var id=ids[i];var x=xs[i];
   if logo {id=lid[i];x=lx[i];}
   let u=smoothstep(0.,.44,t-.044*f32(i));
   let q=p-vec2f(x,1.7*(1.-u));
   if abs(q.x-.33)<.53 { d=min(d,glyph(q,id)); }
 }
 return max(d,p.y-1.36);
}
fn beat(x:f32)->f32 {
 return .033*exp(-550.*pow(abs(x+.17),2.))-.065*exp(-1700.*pow(abs(x+.048),2.))+
 .30*exp(-1800.*x*x)-.14*exp(-1250.*pow(abs(x-.043),2.))+.052*exp(-255.*pow(abs(x-.16),2.));
}
// Four by seven bitmap text. Each hex digit is a scanline.
fn cue(p:vec2f, t:f32)->vec3f {
 let bg=vec3f(.045,.022,.034);
 let q=(p+vec2f(.427,.107))*155.;
 let r=i32(q.y/17.);
 if q.x<0. || q.y<0. || r>1 || q.y%17.>=7. {return bg;}
 let index=i32(q.x/6.);
 if index>=22 || q.x%6.>=4. {return bg;}
 // transform steps.reflow
 let row0=array<u32,22>(0x044e443u,0x00bc888u,0x00e1797u,0x00e9999u,0x007861eu,0x034e444u,0x0069996u,0x00bc888u,0x009fff9u,0u,0x007861eu,0x044e443u,0x0069f87u,0x00e99e8u,0x007861eu,0x4u,0x00bc888u,0x0069f87u,0x034e444u,0x0444443u,0x0069996u,0x0099ff6u);
 // after key over 1.4s
 let row1=array<u32,22>(0x00e1797u,0x034e444u,0x044e443u,0x0069f87u,0x00bc888u,0u,0x088ace9u,0x0069f87u,0x009996cu,0u,0x0069996u,0x00999a4u,0x0069f87u,0x00bc888u,0u,0x4c4444eu,4u,0x26aaaf2u,0x007861eu,0u,0u,0u);
 let bits=select(row0[index],row1[index],r==1);
 let shift=u32(27-i32(q.y%17.)*4-i32(q.x%6.));
 let ink=select(vec3f(1.,.94,.87),vec3f(1.,.30,.33),(r==0 && index<9)||(r==1 && index>=15));
 let mask=f32((bits>>shift)&1u)*smoothstep(0.,.09,t-.025*f32(index+22*r));
 return mix(bg,ink,mask);
}
@fragment fn backdrop(@builtin(position) pos:vec4f)->@location(0) vec4f {
 let p=(pos.xy-vec2f(540,720))/1080.;
 let t=clock.time;
 if t>=10. {return vec4f(cue(p,t-10.),1.);}
 let welch=t<3.;let logo=t>=6.;
 let age=select(t%3.,t-6.,logo);
 let gold=vec3f(1.,.74,.27);
 let red=vec3f(1.,.16,.22);
 let ink=select(red,gold,welch);
 var rgb=select(vec3f(.048,.018,.035),vec3f(.032,.055,.098),welch);
 let y=p.y-.27;
 if welch{
   let grid=abs(fract((p+vec2f(.0,t*.014))*17.+.5)-.5);
   rgb+=vec3f(.029,.043,.055)*(1.-smoothstep(.003,.022,min(grid.x,grid.y)));
   for(var i=0;i<36;i++){
     let f=f32(i)/35.;
     let x=p.x*(1.+f*.45);
     let v=y-.28*(f-.5)+.19*sin(x*7.+f*4.-t*2.7)*exp(-5.*x*x);
     let k=mix(vec3f(.08,.52,.84),gold,f);
     rgb+=k*(.7-.38*f)*exp(-540.*abs(v));
   }
   let x=.39*cos(t*2.);
   let pt=vec2f(x,.27-.14-.19*sin(x*7.-t*2.7)*exp(-5.*x*x));
   rgb+=gold*(1.-smoothstep(.008,.01,length(p-pt)));
 }else{
   let x=p.x+.11*sin(t*3.);
   let dist=y+beat(x);
   rgb+=red*.24*exp(-10.*abs(dist));
   for(var j=0;j<22;j++){
     let f=f32(j)/21.;
     let v=y+.103*f+beat(x-.09*f)*(.97-.43*f)+.021*f*sin(p.x*17.+f*3.+t*4.);
     rgb+=mix(red,vec3f(1.,.65,.48),f*f)*(.16+.56*f)*exp(-630.*abs(v));
   }
   let a=fract(t*.73)*1.3-.65;
   let glow=length(vec2f(p.x-a,dist));
   rgb+=vec3f(1.,.43,.25)*(.008/max(.004,glow))*exp(-11.*glow);
 }
 let scale=select(.157,.222,logo);
 let q=(p-vec2f(select(-.43,-.415,logo),-.227))/scale;
 let d=word(q,logo,age);
 let color=select(vec3f(1.,.965,.89),ink,q.x>select(3.29,3.48,logo));
 rgb=mix(rgb,color,1.-smoothstep(-.005,.005,d));
 return vec4f(rgb,1.);
}
