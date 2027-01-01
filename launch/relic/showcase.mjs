// Run from Pulse root. Preserve the v7 benchmark timing, score and end titles.
import {readFileSync,writeFileSync} from 'node:fs'
const p=JSON.parse(readFileSync('.scratch/relic/v7/project.json'))
const {media:m}=p
const wave='../../../../moonshots/vengeance/.scratch/wave-c05e346/movies/'
for(const name of ['origami','tide','cascade','swing-body','slop-city','maverick'])m[name]=wave+name+'.mp4'
m.arrow='../../../../moonshots/arrow-neural-webgpu/.scratch/arrow-full-compare.mp4'
const clips=p.clips=p.clips.filter(c=>c.at>=1920 || c.id==='score')
p.markers={relay:2460,fissure:3000,title:3690,bell:3870}
const key=(at,value)=>({at,value,ease:'smooth'})
const ramp=(n,a,b)=>[key(0,a),key(n-1,b)]
const grade=stops=>({type:'grade',stops})
const mask=(x,y,w,h,f)=>({type:'mask',shape:'ellipse',center_x:x,center_y:y,half_width:w,half_height:h,feather:f,outer_feather:f,invert:true})
const add=(id,src,track,at,duration,opts={})=>clips.push({id,src,track,at,duration,in:0,audio:false,...opts})
function shot(id,src,at,end,start,a,b,{speed='1',rect,run,focus,fx=[],samples=1}={}){
  p.markers[id]=at
  const n=end-at,scale=ramp(n,a,b)
  const transform={anchor_x:960,anchor_y:540,scale_x:scale,scale_y:scale}
  const base={in:start,speed,fit:'stretch',rect,transform,effects:fx}
  add(id,src,1,at,n,base)
  for(let i=1;i<samples;i++)add(id+'.tap'+i,src,i+1,at,n,{...base,in:start+i,transform:{...transform,opacity:1/(i+1)}})
  if(run)add(id+'.speed',src,6,at,n,{...base,effects:[...fx,{type:'directional_blur',angle:0,length:ramp(n,2,run)},mask(960,550,ramp(n,1020,560),435,330)]})
  if(focus)add(id+'.focus',src,6,at,n,{...base,effects:[...fx,{type:'blur',radius:10},mask(...focus)]})
}
function line(id,text,at,end,y,size,track=15){
  m[id]={type:'text',text,size,font:'AvenirNext-DemiBold',align:'center',color:'#FFFFFF'}
  const n=end-at
  add(id,id,track,at,n,{rect:[0,y-size,1920,size*2],transform:{ty:ramp(18,12,0),opacity:[key(0,0),key(10,1),key(n-12,1),key(n-1,0)]}})
}
// Use the lower WebGPU view only, excluding the comparison labels.
const arrow=[-144,-1356,2208,2484]
shot('sand','arrow',0,135,224,1.06,1,{rect:arrow})
shot('spray','arrow',135,285,783,1.06,1,{rect:arrow,run:28,speed:'2/3',samples:3})
shot('glow','tide',285,435,49,1.15,1.02,{focus:[ramp(150,530,1290),658,600,270,200]})
shot('rain','wet',435,525,630,1.15,1,{run:32})
shot('drive','slop-city',525,675,48,1.21,1.02,{run:40,samples:3})
shot('swing','swing-body',675,855,36,1.24,1.01,{run:36,samples:3,speed:'3/4'})
shot('hunt','maverick',855,1095,24,1.35,1.01,{run:45,fx:[grade(-.65)],samples:3})
shot('scatter','cascade',1095,1245,177,1.17,1,{samples:2,speed:'2/3',fx:[grade(-.85)]})
shot('paper','origami',1245,1455,51,1.07,1.27,{focus:[960,540,585,485,160]})
// Three primitives from the actual demonstrations. Their labels stay on the same baseline.
const panels=[['prism','Refraction',12],['trail','Surface relief',0],['silk','Cloth shading',74]]
for(const [i,[src,label,start]] of panels.entries()){
  const x=640*i,id='panel'+i
  add(id,src,1+i,1455,225,{in:start,rect:[x,0,640,1080],fit:'cover',effects:[grade(-.6)]})
  m[id+'label']={type:'text',text:label,size:50,font:'AvenirNext-DemiBold',align:'center',color:'#FFFFFF'}
  add(id+'text',id+'label',9+i,1455+i*18,225-i*18,{rect:[x,828,640,108],transform:{opacity:ramp(14,0,1)}})
}
m.scrim={type:'gradient',from:'#00000000',to:'#000000ED',angle:90}
add('shade','scrim',8,1455,225,{rect:[0,560,1920,520]})
add('panel.shade','shade',12,1455,225,{rect:[0,0,1920,346]})
line('primitive','Train a neural shader on one effect.',1455,1680,146,74)
shot('orbit','city',1680,1920,939,1.12,1,{fx:[grade(-2.3),{type:'blur',radius:7}]})
line('ecosystem','Neural shaders for',1680,1920,470,70)
line('targets','Blender, WebGL and WebGPU scenes.',1680,1920,590,90,16)
for(const name of Object.keys(m))if(!clips.some(c=>c.src===name))delete m[name]
writeFileSync('.scratch/relic/v8/project.json',JSON.stringify(p,null,2)+'\n')
