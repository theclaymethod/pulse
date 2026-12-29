# Beat v3

Write a film as a cast and a sequence of turns. Mark a phrase, tie a change to it and tell the camera where to look. Objects keep their last state until the next change.

Run from the repository root on macOS with Metal and a configured Bloodshot SDK. The build uses Blood 0.0.23 from the SDK. Set BLOODSHOT_SDK to its absolute directory if the default installation differs. The build uses a temporary SDK copy and writes only inside beat3.

```sh
./beat3/build.sh
B=./beat3/beat3
$B check beat3/examples/queue.turn
$B score beat3/examples/queue.turn
$B diff beat3/examples/queue.turn beat3/examples/queue.pause.turn
$B render beat3/examples/studio.turn -o studio.mp4
```

See [the language](SPEC.md), [the camera edit](examples/bearing.orbit.turn) and [the spoken edit](examples/studio.phrase.turn). The examples default to silent captioned drafts. For measured timing, record the output of `beat3 lines FILM` and provide the take index described in the spec. The compiler never sends text to a speech service.
