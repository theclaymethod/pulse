// Run from Pulse root. Keep the measured comparison plates and 74-second score locked.
import {readFileSync, writeFileSync} from 'node:fs'
const project = JSON.parse(readFileSync('.scratch/relic/v6/project.json'))
const {media, clips, markers} = project
const moon = '../../../../moonshots/'
const demos = moon+'vengeance/.scratch/moonshots/'
Object.assign(media,{
  prism:demos+'spectral-glass.mp4', trail:demos+'forest-trail.mp4',
  impact:demos+'destruction.mp4', silk:demos+'velvet-silk-ensemble-bullet-time.mp4',
  velvet:demos+'velvet-silk-bullet-time.mp4', moss:moon+'vengeance/.scratch/moss-garden/final/moss.png',
  city:moon+'blood-vgpu/.scratch/metro/flight.mp4', jet:moon+'blood-vgpu/.scratch/maverick/combat-proof/gameplay.mp4',
  race:moon+'neural-sdf-fzero/.scratch/sdf-singularity-race.mp4',
  wet:'../asphalt/open.mp4', rover:'../v5/capture/relic.mp4', intro:'../preroll/title.png'
})
const key=(at,value,ease='smooth')=>({at,value,ease})
const ramp=(n,a,b)=>[key(0,a),key(n-1,b)]
const mask=(x,y,w,h,f)=>({type:'mask',shape:'ellipse',center_x:x,center_y:y,half_width:w,half_height:h,feather:f,outer_feather:f,invert:true})
const blur=radius=>({type:'blur',radius})
const grade=stops=>({type:'grade',stops})
function take(id,src,at,end,start,a,b,{speed='1',x=960,y=540,focus,run,fx=[],rect,scope=0,fade=0}={}){
  markers[id]=at
  const duration=end-at,scale=ramp(duration,a,b)
  const transform={anchor_x:x,anchor_y:y,scale_x:scale,scale_y:scale}
  if(fade)transform.opacity=[key(0,0),key(fade,1)]
  const base={id,src,at,duration,in:start,track:1,fit:'stretch',audio:false,transform,effects:fx}
  if(speed!=='1')base.speed=speed
  if(rect)base.rect=rect
  clips.push(base)
  // Defocus the perimeter of the actual moving plate. Keep the action plane sharp.
  function layer(suffix,track,effects){
    clips.push({...base,id:id+suffix,track,effects:[...fx,...effects]})
  }
  if(focus){
    const [cx,cy,w,h,r]=focus
    layer('.focus',2,[blur(r),mask(cx,cy,w,h,Math.min(w,h)*.66)])
  }
  if(run){
    const [cy,length]=run
    layer('.rush',2,[{type:'directional_blur',length:ramp(duration,2,length),angle:0},mask(960,cy,ramp(duration,930,510),430,310)])
  }
  if(scope)for(const [side,top] of [['top',0],['bottom',1080-scope]])
    clips.push({id:id+'.'+side,src:'black',track:side==='top'?3:4,at,duration,in:0,rect:[0,top,1920,scope]})
}
// Light passes through glass, splits across wet pavement, then catches the wheel.
clips.find(c=>c.id==="film").at=1920
clips.find(c=>c.id==="film").in=1920
clips.find(c=>c.id==="film").duration=2520
take('split','prism',0,105,15,1.68,1.13,{focus:[970,440,510,225,12],fade:14})
take('reflection','wet',105,240,571,1.16,1.01,{y:620,run:[530,20]})
const headlights=clips.find(c=>c.id==="reflection")
clips.push({...headlights,id:"streak",track:3,blend:"screen",effects:[{type:"luma_key",level:.52,feather:.18},{type:"directional_blur",length:158,angle:0}],transform:{...headlights.transform,opacity:.35}})
take('tread','rover',240,360,4,1.48,1.22,{speed:'2/3',rect:[-336,-190,2592,1460],focus:[1030,740,520,340,9]})
clips.push({id:'promise',src:'intro',track:7,at:22,in:0,duration:207,transform:{ty:300,opacity:[key(0,0),key(19,1),key(185,1),key(206,0)]}})
// Follow the tire down to ground level, then lift the horizon to the skyline.
take('mud','trail',360,540,20,1.33,1.01,{x:895,y:540,run:[525,18],scope:86})
take('fender','rover',540,630,180,1.08,1,{rect:[-336,-190,2592,1460],scope:86})
take('avenue','city',630,810,663,1.24,1.01,{run:[512,34],scope:86})
take('tower','impact',810,990,72,1.04,1.25,{x:1120,y:365,scope:86})
take('fabric','silk',990,1200,72,1.39,1.02,{focus:[980,545,695,330,8],scope:86})
// Match the central vanishing point across street, flight and tunnel.
take('lift','city',1200,1440,925,1.22,1,{run:[475,42],scope:86})
take('contrail','jet',1440,1650,69,1.36,1.02,{speed:'1/3',run:[530,58],scope:86,fx:[grade(-.55)]})
take('gate','race',1650,1920,107,1.38,1.01,{speed:'2/3',run:[580,88],scope:86,fx:[grade(-.8)]})
// Integrate adjacent race exposures to soften rapidly passing tunnel ribs.
const gate = clips.find(c=>c.id==="gate")
for(const [i,opacity] of [[1,.5],[2,1/3],[3,.25]])clips.push({...gate,id:"exposure"+i,in:gate.in+i,track:4+i,transform:{...gate.transform,opacity}})
clips.find(c=>c.id==="gate.rush").track=8
clips.find(c=>c.id==="gate.top").track=9
clips.find(c=>c.id==="gate.bottom").track=10
// Macro interlude. Shift the sharp region from the moss to the water.
take('bank','moss',2640,2760,0,1.32,1.06,{focus:[ramp(120,540,1230),580,450,215,17]})
take('fold','velvet',2760,3000,6,1.06,1.19,{focus:[1030,465,650,360,9]})
// Slow the water surface without changing the two sides of the benchmark.
for(const c of clips){
  if(['foam.original','foam.relic'].includes(c.id))c.speed='1/3'
  if(c.src==='foam' && c.id.startsWith('mood'))c.speed='1/4'
}
writeFileSync('.scratch/relic/v7/project.json',JSON.stringify(project,null,2)+'\n')
