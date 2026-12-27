"""A runnable portrait walkthrough with desktop and mobile capture tracks."""
from pathlib import Path

DECK = '''// Writing guide: assume the viewer has no context and will only watch once quickly.
// Stick to 2-3 ideas, talk like a friend, and save punchy lines for a few big moments.
capture "field-notes" {
  url "__URL__"
  viewport (1280, 800)
  deviceScaleFactor 2
  select filter "#filter"
  select note "#featured"
  goto; snapshot(home)
  click(filter); snapshot(filtered)
  click(note); snapshot(opened)
}
capture "field-notes" {
  url "__URL__"
  viewport mobile
  deviceScaleFactor 2
  select filter "#filter"
  select note "#featured"
  goto; click(filter); click(note); snapshot(opened)
}

deck "Field Notes walkthrough" : Explainer<3:4, 12s..25s> {
  voice "studio-narrator" @ 1.00x
  music none
  emit portrait
  use notes = capture("captures/field-notes")

  hook "Find a trail note" {
    request "Show how someone finds and opens a note on desktop and mobile."
    proves "Filter the list by saved notes."
    proves "Open a note from the filtered list."
    proves "Read the same note on a phone."
  }

  demo_stage(capture=notes, device=desktop, frame=browser, state=home) "Show saved notes" {
    play(to=filtered)
    say "Start by showing only the notes you saved."
  }

  demo_stage(capture=notes, device=desktop, frame=browser, state=filtered) "Open the trail note" {
    play(to=opened)
    say "Open the ridge note from the filtered list."
  }

  demo_stage(capture=notes, device=mobile, frame=iphone, state=opened) "Read it on mobile" {
    say "The same note fits a narrow screen."
  }

  callout "The trail note stays in view" {
    say "Now you can find the note on either screen."
  }
}
'''

PAGE = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Field Notes</title>
<style>
* { box-sizing: border-box }
body { margin: 0; background: #ece9df; color: #222a20; font: 18px/1.5 system-ui, sans-serif }
main { max-width: 940px; margin: 0 auto; padding: clamp(24px, 7vw, 80px) }
h1 { width: fit-content; margin: 0 0 18px; font: 650 clamp(42px, 7vw, 90px)/1 Georgia, serif; letter-spacing: -.035em }
p { margin: 0 }
button { min-height: 48px; font: inherit; color: inherit; cursor: pointer }
#filter { margin: 24px 0 32px; padding: 8px 18px; border: 1px solid #40543e; border-radius: 6px; background: transparent }
#filter[aria-pressed=true] { color: white; background: #40543e }
article { border-block-start: 1px solid #868d7b; padding: 16px 0 22px }
article button { padding: 0; border: 0; background: transparent; font-weight: 650; text-align: left; text-decoration: underline; text-underline-offset: 4px }
article > p:not([hidden]) { max-width: 42ch; margin: 10px 0 0 }
</style>
</head>
<body>
<main>
  <h1>Field Notes</h1>
  <p>Trail observations and routes worth keeping.</p>
  <button id="filter" type="button" aria-pressed="false">Saved notes</button>
  <article>
    <button id="featured" type="button" aria-expanded="false" aria-controls="detail">A morning on the ridge</button>
    <p id="detail" hidden>Start at the creek crossing. Keep west at the saddle for an open view of the valley.</p>
  </article>
  <article id="unsaved"><p>Fern loop after rain</p></article>
</main>
<script>
const filter = document.querySelector('#filter');
const note = document.querySelector('#featured');
filter.addEventListener('click', () => {
  const shown = filter.getAttribute('aria-pressed') !== 'true';
  filter.setAttribute('aria-pressed', String(shown));
  document.querySelector('#unsaved').hidden = shown;
});
note.addEventListener('click', () => {
  const expanded = note.getAttribute('aria-expanded') !== 'true';
  note.setAttribute('aria-expanded', String(expanded));
  document.querySelector('#detail').hidden = !expanded;
});
</script>
</body>
</html>
'''


def scaffold(path: Path) -> Path:
    if path.suffix != ".beat":
        raise ValueError("walkthrough template needs a .beat path")
    page = path.with_name(path.stem + "-app.html")
    if path.exists() or page.exists():
        raise ValueError(f"refusing to replace {path} or {page}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with page.open("x") as handle:
        handle.write(PAGE)
    try:
        with path.open("x") as handle:
            handle.write(DECK.replace("__URL__", page.resolve().as_uri()))
    except OSError:
        page.unlink()
        raise
    return page
