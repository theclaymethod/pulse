# Pulse's authoring and rendering boundary

Read [the elevator script](films/intercut/ride.pulse) to see how Pulse intercuts an outside film and directs a Bloodshot scene with speech. Follow the [directing guide](SCENES.md) to render it and change a take. The [language reference](SPEC.md) describes the compiler and the [design notes](TOOLCHAIN.md) explain the editorial choices.

Optimize for how much a viewer can explain correctly after one viewing. For the author, optimize for the smallest trustworthy edit. A good agent should be able to change a fact, a pause or a visual treatment without reconstructing the lesson.

## Recommendation

Use Pulse as a small, typed language for lessons. Keep the compiler and the native graphics library in Blood. Render with Bloodshot. Keep the [motion macro](MOTION.md) at the boundary where a library author exposes a native painter to Pulse. A general macro system in the Blood compiler would make the renderer responsible for editorial concepts such as a prediction, a reveal or a source citation.

| Who is editing | What they should write | What the tools should do |
|---|---|---|
| An agent writing a lesson | Claims, evidence, spoken lines, named objects, questions and cues | Check the facts that can be calculated, then compile a frame schedule from measured speech |
| An agent packaging a common teaching pattern | A typed template with sensible defaults | Expand into the same ordinary declarations and diagnose errors at the call |
| A graphics author | A Blood module with named controls, default durations and a painter | Expand the declaration, type-check the native code and render at any frame |
| A filmmaker working outside the available patterns | A custom painter, camera rig or standalone Bloodshot edit | Keep the authored lesson intact and make the independent export explicit |

The key distinction is revision. In [the elevator lesson](films/lift/distance.pulse), the author can change the top floor once. The narration, graph and answer then use the same new value. Teaching patterns such as prediction and comparison remain reusable across subjects. The native painter knows about a car, a plot and an arrow. It does not decide when a viewer should see the answer.

## What to invest in next

1. **A small library of complete explanations.** Start with a changing quantity, a controlled comparison, an annotated mechanism, a map or network, and a software demonstration tied to a real recording. Author two unrelated lessons per pattern. Reuse the parts that support the same edits. Keep one-off visual decisions in the painter.
2. **A shared visual model.** Give parts stable identities, bounds and anchors so a pointer, a close-up and a label can refer to the same changing object. Let a chart, a narrated number and an evidence claim consume the same data selection. Integrate BloodGrip for 3D camera direction. Preserve the existing gallery as an import path while moving frequently edited graphics to native parts.
3. **An agent repair loop.** Discover templates and painter contracts, compile a plan, inspect source-linked diagnostics, preview the changed range, then verify the entire narrated cut. Keep the compiler deterministic. Give optional Gemini Decision review the script, shot sequence and final movie with sound. Return semantic warnings at a line and frame without blocking rendering.
4. **Two delivery profiles from one lesson.** For internal work, favor fast drafts and short iteration time. An ordinary check permits estimated timing. A [delivery](SCENES.md#check-a-delivery) requires measured takes. Public delivery also checks the voice, media permissions and insert captions. An editor still needs to assess the film before publication.

## How to tell if the library helps

- **Authoring effort.** Record how many attempts, custom painter edits and render minutes an agent needs for an unseen topic. Repeat after a fact change and a style change.
- **Understanding.** Compare complete alternate cuts of equal factual scope. Counterbalance order and withhold creator and tool labels. After one viewing, ask the viewer to solve a new case and explain the principle. For the lift, try an ascent of seven floors followed by a descent of five. The correct distance is twelve floors and the displacement is two floors up.
- **Engagement.** Collect preference and where attention slipped separately from correctness. Use independent subagents to screen alternatives, then check promising cuts with intended viewers. For a shorter edit, preserve comprehension first and compare seconds saved second.

A compiler can reject an inconsistent number or a premature reveal of a declared channel. A painter can still draw a misleading image from valid inputs. A technically clean video can still lose the viewer. Keep those three evaluations separate.
