// Keep v8's score and benchmark cues. Use the original six-second title montage rhythm.
import {readFileSync,writeFileSync} from 'node:fs'
const p=JSON.parse(readFileSync('.scratch/relic/v8/project.json'))
const {media,markers}=p
const clips=p.clips=p.clips.filter(c=>!['moss','wet','tide'].includes(c.src))
for(const k of ['moss','wet'])delete media[k]
for(const k of ['glow','rain','bank'])delete markers[k]
Object.assign(media,{
  promise:'../preroll/title.png',rover:'../v5/capture/relic.mp4',
  speedway:'../../../../moonshots/neural-sdf-fzero/.scratch/sdf-singularity-race.mp4'
})
const key=(at,value)=>({at,value,ease:'smooth'})
function beat(id,src,at,n,start,from,to,extra={}){
  markers[id]=at
  const z=[key(0,from),key(n-1,to)]
  clips.push({id,src,at,duration:n,track:1,in:start,audio:false,fit:'stretch',
    transform:{scale_x:z,scale_y:z,anchor_x:960,anchor_y:540},...extra})
}
const dark=stops=>[{type:'grade',stops}]
beat('sky','maverick',0,40,238,1.17,1.03,{effects:dark(-.8)})
beat('tunnel','speedway',40,40,137,1.24,1.01,{speed:'1/2',effects:dark(-.7)})
beat('particles','cascade',80,40,231,1.14,1.04,{speed:'1/2',effects:dark(-1.25)})
beat('clouds','cloud',120,40,444,1,1.06,{rect:[-192,-1396,2304,2592],effects:dark(-.55)})
beat('skyline','city',160,40,1170,1.15,1,{speed:'2',effects:dark(-.75)})
beat('wake','tide',200,40,96,1.04,1.1,{rect:[-610,-720,3140,1766]})
beat('crease','origami',240,40,167,1.22,1.02)
beat('wheel','rover',280,40,30,1.09,1,{rect:[-336,-190,2592,1460]})
beat('ribbon','velvet',320,40,144,1.3,1.15)
clips.push({id:'overture',src:'promise',track:7,at:0,in:0,duration:360,audio:false},
  {id:'breath',src:'black',at:344,in:0,track:8,duration:16,transform:{opacity:[key(0,0),key(15,1)]}})
function shift(name,at,n){
  const source=markers[name]
  for(const c of clips.filter(c=>c.at===source&&(c.id===name||c.id.startsWith(name+'.')))){
    const retime=o=>{
      if(!o||typeof o!=='object')return
      if('value' in o&&'at' in o)o.at=Math.round(o.at*(n-1)/(c.duration-1))
      else Object.values(o).forEach(retime)
    }
    retime(c.transform)
    retime(c.effects)
    c.at=at
    c.duration=n
  }
  markers[name]=at
}
shift('sand',360,90)
shift('spray',450,90)
shift('drive',540,135)
beat('ensemble','silk',2640,120,228,1.03,1.14)
writeFileSync('.scratch/relic/v9/project.json',JSON.stringify(p,null,2)+'\n')
