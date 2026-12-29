# Pulse update interface

The checked scene is a Story in [story.blood](src/story.blood). Frames start at zero and end is exclusive at 30 fps. Presentation order breaks ties. Node keys are stable across moves, flows and state changes. Coordinates are pixel centers on a 1080 by 1440 canvas. A flow follows both endpoints until an unflow cue removes it. Node centers stay between y 370 and 700 so they clear the code and evidence. States are ready, running, failed or passed. A proof matches an entire evidence line. It confirms the citation, not the validity of the experiment.

The Bloodshot renderer consumes Story through a Painter in namespace bloodshot.pulse. Sample absolute time in nanoseconds. Use the pinned SDK to compile update/src as a standalone study. Run update/program FILE --check or update/program FILE --backend ffmpeg -o output.mp4. Draw the same scene when seeking backward. Native Pulse films can insert the output as a pinned clip.

A procedural title uses group 0 binding 0, one 16-byte uniform containing an f32 clock in seconds at offset zero. Vertex fullscreen emits one triangle, fragment backdrop returns opaque RGBA. No texture, sampler, font atlas or browser fallback. The Pulse WebGPU command supplies this clock. Pulse and Bloodshot shots share a 30 fps delivery timeline with explicit cut boundaries.
