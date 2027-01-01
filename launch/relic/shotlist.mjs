import {writeFileSync} from 'node:fs'
const rows=[
[0,'Maverick · jet above the ridge','Start inside the cloud and let the jet break into daylight.'],
[40,'Singularity · blue tunnel','Use the red gate approach for a stronger color change.'],
[80,'Cascade · colored particle wave','Use the earlier close-up of cubes breaking apart to save the full wave for later.'],
[120,'Cloud Lab · rising hand','Use the ring of cloud with the sun in its center.'],
[160,'City · skyline flyover','Rise out of the street instead of flying between towers.'],
[200,'Tide · blue wake','Follow the tip of the luminous stroke in a tighter crop.'],
[240,'Origami · expanding fan','Use the butterfly closing into a diamond.'],
[280,'The Relay · wheel tread','Track along the fender as the sun peeks above it.'],
[320,'Velvet · red ribbon','Follow the hem as it falls back onto the pedestal.'],
[360,'Arrow · black sand turn','Enter on the dust plume and let the arrow reveal its path.'],
[450,'Arrow · sea spray','Use a wider view of the beach so the crossing reads in one shot.'],
[540,'Slop City · car and reflections','Start on the reflection in the hood and reveal the avenue.'],
[675,'Slop City · swing','Hold the top of the arc until the cable releases above the tram.'],
[855,'Maverick · Cloud Hunt through canyon fog','Enter later and finish on the pursuer emerging over the cloud deck.'],
[1095,'Cascade · cubes and spheres collide','Track a single cube, then pull back to reveal the wave.'],
[1245,'Origami · butterfly to lotus','Fold the plane into the cat for a more dramatic silhouette change.'],
[1455,'Three simultaneous views · prism refraction, truck on rough ground, cloth shading','Show one effect at a time on the drum hits, then resolve to the three panels.'],
[1680,'City flyover · Blender, WebGL and WebGPU callout','Keep the three panels moving and reveal the platform names beneath them.'],
[1920,'Cloud Lab · original and Relic wipe','Start on the sunlit edge so the density difference is easy to inspect.'],
[2100,'Foam · water channel comparison','Track the falling stream into the pool before locking the camera for the wipe.'],
[2280,'Gadget · indirect light comparison','Crop to the shadow inside the white housing, then pull back.'],
[2460,'The Relay · rover side pass','Start low in the dust, revealing the front axle first.'],
[2550,'The Relay · rear tracking shot','Hold the wide valley view until the dust catches up.'],
[2640,'Velvet & Silk · three figures','Cut directly from the red taillight to a red fold.'],
[2760,'Velvet & Silk · single red cloth in orbit','Move around to the backlit, translucent edge of the fabric.'],
[3000,'Fissure · blue','Hold the blue lighting for the entire benchmark so the slower result lands.'],
[3022,'Fissure · amber','Wipe from blue to amber across the same locked cube.'],
[3045,'Fissure · cyan','Replace this step with a close view inside the crack.'],
[3067,'Fissure · violet','Save violet for the callback before the end card.'],
[3090,'Forest Trail · neutral daylight','Frame the sun in the rear-view window.'],
[3112,'Forest Trail · golden light','Keep the truck moving as the lighting changes.'],
[3135,'Forest Trail · overcast','Cut to the ruts filling behind the tire.'],
[3157,'Forest Trail · sunset','Hold the silhouette and drop the overcast variation.'],
[3180,'Foam · warm','Start at the reflective lip of the channel.'],
[3210,'Foam · neutral','Use a moving boundary between warm and cool light.'],
[3240,'Foam · blue','Match the falling stream to a vertical edge on Gadget.'],
[3270,'Gadget · neutral','Show the inside of the contact shadow at macro scale.'],
[3292,'Gadget · amber','Move one light through the frame.'],
[3315,'Gadget · cyan','Hold the cyan state to make the material response legible.'],
[3337,'Gadget · magenta','Go straight from cyan into the size comparison.'],
[3360,'Model size · 4,920 B','Use one length-scaled bar behind the number.'],
[3420,'Model size · 2,088 B','Shrink that same bar while keeping the unit fixed.'],
[3480,'Model size · 840 B','Hold this smallest model longer for comparison.'],
[3540,'Lighting adapter · +312 B','Show the adapter as a separate segment attached to the model.'],
[3570,'Fissure · violet callback','Return to the opening jet with a changed sky.'],
[3600,'Black pause','Shorten the pause to half a second and let the rain start earlier.'],
[3690,'Relic wordmark in rain','Reveal the letters in the wake of the arrow.'],
[3870,'Tagline enters on the bell','End two seconds after the line lands with a shorter score tail.'],
[4350,'Fade to black','Cut cleanly to black on the last audible hit.']]
const time=f=>(f/60).toFixed(2)
const tr=rows.map(([f,shot,alt],i)=>{
 const next=rows[i+1]?.[0]??4440
 return `<tr><td><button data-frame="${f}" aria-label="Jump to ${time(f)} seconds, ${shot}"><span style="background-position:${i%7*100/6}% ${Math.floor(i/7)*100/6}%"></span>${time(f)}–${time(next)}</button></td><td>${shot.replaceAll('&','&amp;')}</td><td>${alt}</td></tr>`
}).join('\n')
writeFileSync('out/relic/v9/shots.html',`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Relic · Shot list</title>
<style>body{background:#111214;color:#f7f6f3;font:16px/1.45 system-ui;margin:3vw auto;width:94%;max-width:1440px}main{display:grid;grid-template-columns:42% auto;gap:3vw}aside{position:sticky;top:2vw;align-self:start}video{width:100%;background:black}h1{letter-spacing:-.04em;margin:0 0 .6em}p{color:#c3c5c9}table{border-collapse:collapse;text-align:left}td,th{padding:12px 8px;vertical-align:top;border-bottom:1px solid #37393c}td:nth-child(2){width:32%;font-weight:550}td:last-child{color:#c3c5c9}button{padding:0;border:0;background:none;cursor:pointer;color:#b9dbff;font:14px system-ui;font-variant-numeric:tabular-nums}span{display:block;width:144px;aspect-ratio:16/9;background-image:url(shots.png);background-size:700% 700%;margin-bottom:5px}button:hover{text-decoration:underline}tr:has(button:focus){background:#203043}@media(max-width:920px){main{display:block}aside{background:#111214;top:0}video{max-height:28vh}aside p{display:none}span{width:84px}button{font-size:11px}td,th{padding:8px 4px;font-size:13px}}</style>
<main><aside><h1>Relic · Shot list</h1><video controls playsinline preload="metadata" src="launch.mp4"></video><p>Select a frame to cue the film. Times are in seconds. The right column lists ideas for another cut.</p>
<p>The six-second title montage returns. The two Arrow shots now run from 6 to 9 seconds. Slop City takes over from the wet road. The wide cloth shot replaces the moss garden at 44 seconds.</p>
<p>For a quieter opening, try three two-second shots under the same title. Cut from the jet entering fog to the glowing wake, then to the rover wheel. Let the wheel throw dust into Arrow’s turn.</p></aside>
<table><thead><tr><th>Seconds</th><th>In the cut</th><th>Alternative</th></tr></thead><tbody>${tr}</tbody></table></main>
<script>const video=document.querySelector('video');for(const b of document.querySelectorAll('button'))b.onclick=()=>{video.currentTime=Number(b.dataset.frame)/60;video.play().catch(()=>video.controls=true)}</script></html>`)
