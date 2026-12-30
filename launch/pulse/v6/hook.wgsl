// seconds 3.2 layers 4 atlas hook
// The hook. A heartbeat breaks into real diffs that start readable and end as a blur, then a laser cuts the frame in two.
const LINE1=.5;
const LINE2=1.7;
const SLICE=2.8;

fn xf(p:vec2f,t:f32)->vec3f { return vec3f(p,1.); }
fn fade(t:f32)->f32 { return 1.; }
fn fx(uv:vec2f,t:f32)->vec4f {
  let hit=exp(-max(t-SLICE-.1,0.)*9.)*step(SLICE+.1,t);
  return vec4f(0.,0.,.003*hit,.3*hit);
}
// How far each half has slid from the cut, in pixels.
fn part(t:f32)->f32 { let u=lin(SLICE+.1,3.2,t);return 26.*u*u; }

// How far the patches have scrolled, in pixels: slow enough to read, then gone.
fn scrolled(t:f32)->f32 { let u=max(t-.3,0.);return 70.*u+240.*u*u*u; }
fn walls(px:vec2f,t:f32)->vec3f {
  let ci=i32(clamp(floor(px.x/640.),0.,2.));
  let rate=.8+.25*f32((ci*2+1)%3);
  var acc=vec3f(0.);
  for(var k=0;k<8;k++){
    let y=px.y-150.+scrolled(t+(f32(k)-4.)*.0021)*rate;
    let hit=page(T_D1+ci,vec2f(px.x-f32(ci)*640.-36.,select(y,(y+4680.)%4680.,y>0.)));
    var tint=vec3f(.50,.47,.46);
    if hit.y>.75 {tint=vec3f(.20,.80,.47);} else if hit.y>.25 {tint=vec3f(1.,.16,.18);}
    acc+=tint*(hit.x*1.15+.055*step(.2,hit.y)*step(px.x-f32(ci)*640.,628.)*step(24.,px.x-f32(ci)*640.));
  }
  return acc/8.;
}
fn bg(px:vec2f,t:f32)->vec3f {
  let gap=part(t);
  let side=sign(px.y-540.);
  let sp=px-vec2f(side*gap*1.6,side*gap);
  var col=void_bg(sp,t,.6*ss(.45,1.5,t));
  col*=ss(gap,gap+1.5,abs(px.y-540.)+.01+step(gap,.001)*2.);

  // The trace sweeps in, then its pieces fall away.
  let sweep=t/.55;
  let broke=max(t-.62,0.);
  if broke<.6 && abs(px.y-540.)<340. {
    let piece=floor(px.x/46.);
    let drift=(h11(piece)-.5)*1500.*broke*broke+(h11(piece+9.)-.5)*90.*broke;
    var dist=999.;
    var prev=vec2f(0.);
    for(var k=-7;k<=7;k++){
      let x=px.x+f32(k)*2.;
      let q=vec2f(x,540.-210.*ekg((x-960.)/1500.+.36)+drift);
      if k>-7 {dist=min(dist,seg(px,prev,q));}
      prev=q;
    }
    let seen=step(px.x,1920.*sweep)*(1.-ss(.0,.5,broke))*(.3+.7*ss(1920.*sweep-900.,1920.*sweep,px.x)+step(1.,sweep));
    col+=(HOT*ink(dist,1.6)+DEEP*.7*halo(dist,9.))*seen;
    let head=vec2f(1920.*sweep,540.-210.*ekg((1920.*sweep-960.)/1500.+.36));
    col+=(vec3f(1.,.6,.55)*ink(length(px-head),3.)+DEEP*halo(length(px-head),20.))*step(sweep,1.);
  }

  // The laser crosses in three frames and stays in the gap.
  let reach=1920.*lin(SLICE,SLICE+.1,t);
  if t>=SLICE {
    let dy=abs(px.y-540.);
    let on=step(px.x,reach);
    let tip=exp(-pow((px.x-reach)/160.,2.))*step(t,SLICE+.12);
    let life=1.-.55*lin(SLICE+.12,3.2,t);
    col+=(vec3f(1.,.82,.78)*ink(dy,1.2+2.*tip)+HOT*halo(dy,5.+14.*tip)*.9+DEEP*halo(dy,38.)*.35)*on*life;
  }
  return col;
}
fn over(px:vec2f,t:f32)->vec4f {
  let gap=part(t);
  let side=sign(px.y-540.);
  let sp=px-vec2f(side*gap*1.6,side*gap);
  let read=1.-.86*ss(LINE2-.12,LINE2+.18,t)*exp(-pow((sp.y-560.)/210.,2.))*exp(-pow((sp.x-960.)/960.,4.));
  let d=(sp-RES*.5)/RES.y;
  let c=walls(sp,t)*mix(.92,.62,ss(LINE2-.1,LINE2+.2,t))*ss(.34,.62,t)*ss(118.,168.,sp.y)*read*(1.-.35*dot(d,d))*ss(gap+1.,gap+6.,abs(px.y-540.)+step(gap,.001)*9.);
  let a=min(max(c.r,max(c.g,c.b)),1.);
  return vec4f(c/max(a,.0001),a);
}
fn layer(i:i32,t:f32)->L {
  let gap=part(t);
  let out=1.-.6*lin(SLICE+.14,3.2,t);
  switch i {
  case 0:{return screen();}
  case 3:{
    var l=punch(T_HOOK1,t,LINE1,9.);
    l.p+=vec2f(gap*1.6,-gap);l.a*=(1.-.45*ss(LINE2-.1,LINE2+.2,t))*out;return l;}
  case 1:{
    let u=settle((t-LINE2)/.35);
    return txt(T_HOOK2,960.-gap*1.6,596.+10.*(1.-u)+gap,.5,CREAM,ss(LINE2,LINE2+.14,t)*out);}
  case 2:{return source(T_S_HOOK,t,LINE1);}
  default:{return off();}
  }
}
fn vig(t:f32)->f32 { return 1.; }
