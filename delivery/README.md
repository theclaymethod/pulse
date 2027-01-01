# Native delivery

Build from this directory with the pinned Blood compiler. The binary uses
FFmpeg and ffprobe on PATH. Hashing, JSON, rights checks, SRT generation and
file staging run in Blood.

```sh
blood build -o program
./program verify ../out/pulse-v1/shaders/launch.mp4 --frames 900 --audio
export PULSE_COMPILER="$PWD/../pulse/.build/pulsec"
export PULSE_STDLIB="$PWD/../pulse/templates"
./program deliver ../pulse/films/library/bearing.pulse --inventory
./program deliver ../pulse/films/library/bearing.pulse -o ../out/bearing
```

`verify MOVIE` and its alias `finish MOVIE` write the measured master as JSON
and return nonzero on failure. Defaults are 1080 × 1440 at 30 fps. Override
with `--width N --height N --fps N`. Use `--frames N` for an exact count and
`--audio` to require a mix. A supplied mix must always cover the video.
Checks include ordered presentation timestamps, stream duration, packet
continuity, full decode, decoded picture count and a stable SHA-256.
These checks cannot judge intelligibility or artistic quality.

`deliver FILM -o DIR` reads the native compiler's checked export, score and
evidence. It renders and verifies cut.mp4 against the score, rechecks the
source and installs the new directory with original.pulse, score.json,
captions.srt, inputs.json, evidence.json, optional rights.json and delivery.json.
Use `--compiler PATH` or PULSE_COMPILER to select the native compiler.
The renderer defaults to the same executable. For custom painters, use
`--renderer PATH` or PULSE_RENDERER with a native linker accepting
`render FILM --backend avfoundation -o PATH`.
This is a distribution package. Editable project export and revision
merging belong to the editor.

## Public clearance

First run the same command with `--inventory` to print the pins. For
`--public --rights FILE`, provide a pulse.rights/1 JSON object whose
`assets` map has a matching `digest` and nonempty `permission` string per pin.
A voice must use gemini-3.8-flash-tts or a recorded take with
`approved_recording: true` on its permission. List insert turn names lacking
speech in `no_dialogue` when they have source audio and no captions.

A standalone movie has only the `cast.master` pin. With audio it requires
`"no_dialogue": ["master"]` for public clearance. Use film delivery for
dialogue so the tool can check its individual takes. Permissions and
no-dialogue declarations are attestations. Nothing is published.

## Remaining FFmpeg dependencies

Delivery requests Bloodshot’s AVFoundation backend on macOS. That selects the video encoder only. A successful verification does not certify a fully native pipeline.

- **Picture assembly.** Comparisons (`pulse compare`), multi-clip cuts/captions/transitions (`pulse compose`), and rig-free storyboard contact sheets (`pulse update --stills` via `bloodshot sheet`) now run natively through Bloodshot with zero FFmpeg filtergraphs. Remaining legacy paths: moving rig overlays, knit cuts, and LUT grading in `update/src/main.blood` and `update/src/grade.blood`, plus clip transforms and recording assembly in `capture/src/render.blood` and `capture/src/record.blood`.
- **Encoding and mux.** Move the raw frame writers in `capture/src/render.blood` and `gpu/src/main.blood` to Bloodshot’s VideoToolbox writer. Replace the stream copy in `update/src/voice.blood` and the pinned Bloodshot SDK’s `src/host/encode/audio_copy.blood` with native sample passthrough. Check packet timestamps and audio identity before switching.
- **Sound.** Move narration placement in `pulse/src/stage.blood` and mixing in `update/src/voice.blood` to Blood PCM processing. The pinned SDK’s `encoder.blood` can also select FFmpeg for non-WAV multi-clip mixes.
- **Inspection.** `delivery/src/media.blood` and `delivery/src/film.blood` still depend on FFmpeg or ffprobe for decoding and timing checks. Preserve full decode, frame count, packet continuity and cue checks when migrating to AVAssetReader.
