struct Clock { @size(16) time:f32 }
@group(0) @binding(0) var<uniform> clock:Clock;
@vertex fn fullscreen(@builtin(vertex_index) i:u32)->@builtin(position) vec4f {
  return vec4f(vec2f(f32((i<<1u)&2u),f32(i&2u))*2.-1.,0.,1.);
}
// Bloodwork. All distances in portrait coordinates, with y increasing downward.
const blood=vec3f(.96,.024,.035);
const bone=vec3f(.98,.838,.66);
fn h(p:vec2f)->f32 {
 let a=fract(vec3f(p.xyx)*vec3f(.1031,.1030,.0973));
 let b=a+dot(a,a.yzx+33.33);
 return fract((b.x+b.y)*b.z);
}
fn noise(p:vec2f)->f32 {
 let i=floor(p);let a=fract(p);let u=a*a*(3.-2.*a);
 return mix(mix(h(i),h(i+vec2f(1,0)),u.x),mix(h(i+vec2f(0,1)),h(i+1.),u.x),u.y);
}
fn haze(p:vec2f)->f32{return noise(p)*.55+noise(p*2.13)*.27+noise(p*5.1)*.13+noise(p*11.)*.05;}
fn box(p:vec2f,r:vec2f)->f32 {let d=abs(p)-r;return length(max(d,vec2f(0)))+min(max(d.x,d.y),0.);}
fn seg(p:vec2f,a:vec2f,b:vec2f)->f32{let v=b-a;return length(p-a-v*clamp(dot(p-a,v)/dot(v,v),0.,1.));}
fn mask(d:f32)->f32{return 1.-smoothstep(-.0009,.0009,d);}
fn ramp(a:f32,b:f32,t:f32)->f32{return smoothstep(a,b,t);}
fn window(a:f32,b:f32,t:f32)->f32{return ramp(a,a+.24,t)*(1.-ramp(b-.24,b,t));}
// Engraved strokes. Local drawing area is one unit wide by two units high.
fn glyph(p:vec2f,id:u32)->f32 {
 let x=p.x;let y=p.y;
 let left=seg(p,vec2f(0,0),vec2f(0,2));
 let right=seg(p,vec2f(1,0),vec2f(1,2));
 let top=seg(p,vec2f(0,0),vec2f(1,0));
 let base=seg(p,vec2f(0,2),vec2f(1,2));
 let mid=seg(p,vec2f(0,1),vec2f(.83,1));
 let bowl=abs(box(p-vec2f(.5,1),vec2f(.1,.6))-.4);
 switch id {
 case 1u:{let q=vec2f(x,abs(y-1.));return min(left,min(seg(q,vec2f(0,1),vec2f(.6,1)),abs(length(vec2f(max(0.,q.x-.6),max(0.,q.y-.6)))-.4)));}
 case 2u:{return bowl;}
 case 3u:{return min(min(left,right),seg(p,vec2f(0),vec2f(1,2)));}
 case 4u:{return min(top,seg(p,vec2f(.5,0),vec2f(.5,2)));}
 case 5u:{return min(min(top,base),min(left,mid));}
 case 6u:{return min(left,min(abs(box(p-vec2f(.32,.5),vec2f(.33,.18))-.32),seg(p,vec2f(.37,1),vec2f(1,2))));}
 case 7u:{return min(left,abs(box(vec2f(x-.32,abs(y-1.)-.5),vec2f(.33,.17))-.33));}
 case 8u:{return min(left,base);}
 case 9u:{let q=vec2f(abs(x-.5),y);return min(seg(q,vec2f(.58,0),vec2f(.32,2)),seg(q,vec2f(.32,2),vec2f(0,.79)));}
 case 10u:{return min(left,min(seg(p,vec2f(0,1.26),vec2f(1,0)),seg(p,vec2f(.33,.89),vec2f(1,2))));}
 default:{return 10.;}
 }
}
fn letters(q:vec2f,word:u32)->f32 {
 let ids=array<u32,19>(1,2,3,2,4,5,3,4,5,6,7,8,2,2,1,9,2,6,10);
 let starts=array<u32,4>(0,2,5,10);
 let counts=array<u32,4>(2,3,5,9);
 let n=counts[word];
 let x=q.x/1.52+f32(n)*.5;
 if x<0.||x>=f32(n)||abs(q.y)>1.3{return 1.;}
 return glyph(vec2f((fract(x)-.5)*1.52+.5,q.y+1.),ids[starts[word]+u32(x)]);
}
fn inscription(p:vec2f,missing:f32,grain:f32)->vec3f {
 let slide=missing*(1.-ramp(13.9,14.6,clock.time));let a=letters((p+vec2f(.325-.123*slide,0))/.044,0u);
 let b=letters((p+vec2f(.119,0))/.044,1u);
 let c=letters((p-vec2f(.183-.085*slide,0))/.044,2u);
 let cut=.123-.06*grain;
 return bone*(1.-smoothstep(cut,cut+.035,min(a,c)))+blood*(1.-smoothstep(cut,cut+.035,b))*(1.-missing);
}
fn iris(point:vec2f,t:f32)->vec3f {
 let p=point-vec2f(.042*sin(t*1.3)+.09*ramp(11.7,11.85,t),.015*cos(t*3.));
 let d=length(p);let a=atan2(p.y,p.x);
 let fibers=noise(vec2f(a*97.,d*19.))*.72+noise(vec2f(a*31.,d*28.))*.28;
 let radius=.105+.022*sin(t*2.3);
 let lid=.24*(1.-pow(min(1.,abs(point.x)/.51),1.45))*(1.-window(12.2,12.77,t));
 let open=1.-smoothstep(lid,lid+.014,abs(point.y)+.014*noise(point*44.));
 let rim=abs(d-.222);
 var col=blood*(.18+.78*fibers+.55*exp(-rim*120.))*ramp(radius,radius+.008,d);
 col+=bone*pow(max(0.,1.-abs(d-radius-.01)*65.),2.)*.25;
 col*=1.-.87*ramp(.211,.267,d);
 col+=bone*exp(-length((p+vec2f(.054,.064))*vec2f(.55,1.))*94.)*2.;
 return col*open+blood*.23*exp(-abs(lid-abs(point.y))*90.);
}
fn result(p:vec2f,ok:bool)->f32 {
 let fail=abs(abs(p.y)-abs(p.x))*.707;
 let tick=min(seg(p,vec2f(-.52,0),vec2f(-.14,.39)),seg(p,vec2f(-.14,.39),vec2f(.58,-.39)));
 return min(abs(length(p)-.92),select(max(fail,length(p)-.62),tick,ok));
}
@fragment fn backdrop(@builtin(position) pos:vec4f)->@location(0) vec4f {
 let t=clock.time; let uv=(pos.xy-vec2f(540,720))/1080.;
 let grit=h(pos.xy+floor(t*24.));
 let arc=window(5.45,6.17,t)+window(19.27,19.59,t)+window(21.,21.45,t);
 let uv2=uv+vec2f((noise(vec2f(floor(uv.y*76.),floor(t*24.)))-.5)*.14*arc,0.);
 let p=uv2*(1.19-.19*ramp(0.,3.5,t)+.09*ramp(6.,8.,t))+.0015*vec2f(sin(16.*t),cos(10.*t));
 let missing=ramp(5.46,5.78,t)*(1.-ramp(20.83,21.23,t));
 let gap=.008+.52*ramp(9.52,11.9,t)*(1.-ramp(13.3,14.4,t))+.012*window(19.2,21.36,t);
 let age=haze(p*6.);
 let vapor=haze(p*3.8+vec2f(.07*t,-.21*t));
 let lamp=.78+.12*sin(27.*t)+.21*h(vec2f(floor(t*16.)));
 let flick=lamp*(1.-.73*arc);
 var col=vec3f(.017,.014,.02)+blood*pow(vapor,3.)*.13;
 if t<24.85 {
   let q=vec2f(abs(p.x)-gap,p.y);
   let steel=noise(vec2f(q.x*290.,q.y*2.));
   let rust=haze(q*48.);
   let rim=abs(box(vec2f(q.x-.22,p.y),vec2f(.197,.565)));
   if q.x>=0. {
     col=vec3f(.11,.108,.112)*(.24+.67*age+.3*steel+.27*rust);
     col+=vec3f(.29,.255,.215)*exp(-rim*322.)*rust;
     col*=1.-.74*exp(-abs(rim-.009)*540.);
     col+=blood*.47*exp(-q.x*34.)*(.34+gap*5.);
     let ribs=abs(fract((p.y+.51)*33.)-.5);
     if q.x>.1&&q.x<.34&&abs(p.y+.398)<.067 {col*=.19+.8*ramp(.19,.27,ribs);}
     let bolt=length(vec2f(q.x-.034,abs(abs(p.y)-.34)-.13));
     col+=bone*.43*exp(-abs(bolt-.008)*480.);
     col*=flick;
   } else {
     col=blood*.15*vapor+iris(p*max(1.,1.68-.7*ramp(10.,12.,t)),t);
   }
   let inspect=window(13.35,23.62,t);
   let board=p-vec2f(0.,-.064-.117*inspect-.86*ramp(9.52,10.3,t)*(1.-ramp(13.3,14.3,t)));
   let plaque=box(board,vec2f(.438,.112));
   col*=1.-.82*exp(-max(plaque,0.)*49.);
   col+=mask(plaque)*(vec3f(.036,.023,.023)+rust*.045);
   col+=bone*exp(-abs(plaque+.009)*630.)*.55*rust;
   col+=inscription(board,missing,rust)*(.85+.25*flick);
   let warn=window(3.48,5.69,t);
   let slash=seg(board,vec2f(-.211,.073),vec2f(-.211+.202*ramp(3.53,4.28,t),.073));
   col+=blood*warn*exp(-slash*290.);
   let laser=abs(p.y+.55-1.1*fract((t-6.1)*.69));
   col+=blood*window(6.1,7.63,t)*exp(-165.*laser)*(.48+age);
   if inspect>0. {
     let reference=p-vec2f(0.,.052);
     col+=inscription(reference,0.,rust)*inspect*(.53+.46*ramp(15.3,16.5,t));
     let scan=abs(p.x+.43-.86*clamp((t-15.9)/1.95,0.,1.));
     col+=blood*window(15.85,18.16,t)*exp(-scan*242.)*mask(abs(p.y+.06)-.206);
     col+=blood*window(17.8,21.31,t)*exp(-abs(box(p-vec2f(-.119,.052),vec2f(.103,.07)))*361.);
   }
   let ok=t<10.||t>21.5;
   let show=window(7.35,9.47,t)+window(19.28,20.98,t)+window(22.09,24.81,t);
   let mark=(p-vec2f(0.,.24+.05*inspect))/.103;
   let dist=result(mark,ok);
   col+=select(blood,bone,ok)*show*(1.-ramp(.059,.077,dist)+.27*exp(-dist*9.));
   let alert=exp(-abs(t-19.43)*10.)+exp(-abs(t-5.66)*16.);
   col+=blood*alert*(.42+rust*.58);
   col+=blood*pow(vapor,4.)*.53;
   col*=1.-ramp(24.44,24.84,t);
 } else {
   let k=t-24.85;
   let q=uv2/(.060+.012*exp(-k*5.));
   let tear=noise(vec2f(uv.x*338.,uv.y*3.-k*.38));
   let scratch=noise(vec2f(uv.x*780.,uv.y*13.));
   let v=vec2f(q.x+.04*(scratch-.5),q.y*.46-.47*max(0.,tear-.68));
   let d=letters(v,3u);
   let face=1.-ramp(.081,.108,d+.05*scratch);
   let reveal=ramp(.02,.38,k+.09*tear);
   col+=blood*(.14+.66*vapor)*exp(-abs(uv.y)*7.)*reveal;
   col+=mix(blood,bone,.85*ramp(.2,1.15,-q.y*.3+.71*tear+.39))*face*reveal*(.46+.74*scratch);
   col+=blood*max(0.,tear-.67)*exp(-abs(uv.y-.12)*13.)*reveal;
   col*=1.-ramp(3.77,4.14,k);
 }
 col*=1.-.84*ramp(.35,.86,length(uv));
 return vec4f(max(vec3f(0.),col+(grit-.5)*.062),1.);
}
