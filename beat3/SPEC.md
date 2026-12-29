# Beat v3 language

A .turn file declares a film title, frame size, rate, voice and cast, followed by named turns. See [a complete film](examples/queue.turn).

```
turn guess
  ask "Which message leaves first?"
  think 1.2s until queue.served

turn serve
  say "[{queue.first_arrival}'s](out). First in, first out."
  change queue.served to 1 at out over 1.6s
```

- Mark spoken phrases with `[text](name)`. Use `at`, `during`, `before` or `after` with a phrase and optionally `over 700ms`. A change sets an absolute destination. A camera move can run independently. The score uses absolute frame indices.
- A question reserves thinking time and requires a later change to the named property. The compiler checks for premature motion and framing that singles out the answer. It cannot judge what the narration implies.
- A fifo has two to six names, joined, buffer and served channels. The first_arrival fact always names the original first person. A thrust_bearing has three to sixteen balls and load, gap and turned channels. See [bearing](examples/bearing.turn).
- A source selects one matching line. A recording declares named rectangles in source pixels and advances its clock in seconds. See [Studio](examples/studio.turn). Both require a sibling file named after the cast member with extension .pin containing blake3: followed by the file digest in hex. T10 prints the observed digest. Review the file before changing a pin.
- The optional takes/index.json beside the script contains a takes array. Each entry has text, voice, rate, wav relative to takes, seconds, and words with start and end in seconds and a heard boolean. Match the spoken text, voice and rate exactly. Missing takes use estimated durations. Check the measured count before delivery.
- The JSON score identifies itself as beat.score/3. It includes turns, moves, shots and notes. Use diff to inspect changes in timing and pose. Check reports diagnostics with a source line and exits unsuccessfully on errors. Render uses Bloodshot directly.
