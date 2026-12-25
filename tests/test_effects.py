import json
from pathlib import Path

import pytest
from conftest import BASE, edit

from explainer_dsl.checker import check
from explainer_dsl.effects import HANDLERS, SIGNATURES, DryRun, Handler, UnhandledEffect, op, register, run
from explainer_dsl.geometry import proof_viewport, unproject_point, visible_rect
from explainer_dsl.pages import CHROME, Essay, Sheet
from explainer_dsl.publish import PublishDrop
from explainer_dsl.video import Landscape, Reel, Square, Wide

LOUPE = '{ loupe (0.2, 0.3) -> (0.6, 0.6) zoom 2 size 0.4; say "This capture'


def test_prelude_declares_the_four_effects():
    assert set(SIGNATURES) == {"Voice", "Camera", "Render", "Publish"}
    assert SIGNATURES["Voice"]["speak"].returns == "Duration"
    assert [name for name, _ in SIGNATURES["Camera"]["loupe"].params] == ["origin", "at", "zoom", "size"]


def test_an_operation_is_checked_against_its_declared_signature():
    with pytest.raises(TypeError):
        op("Camera", "loupe", origin=[0, 0], at=[1, 1])


def test_a_deck_lowers_to_a_flat_effect_program(accepts):
    deck = accepts(edit('{ say "This capture', LOUPE))
    calls = [f"{call.effect}.{call.op}" for call in deck.ops]
    assert calls[:4] == ["Render.target", "Camera.cut", "Render.show", "Voice.speak"]
    assert calls[4:8] == ["Camera.cut", "Render.show", "Camera.loupe", "Voice.speak"]
    assert deck.effects == {"Render", "Camera", "Voice"}


def test_speak_resumes_with_a_duration(accepts):
    deck = accepts(BASE)
    handler = DryRun()
    handler.begin(deck)
    seconds = handler.perform(op("Voice", "speak", text="Five plain words right here."))
    assert 1.0 < seconds < 1.5


def test_one_source_video_handlers_reproject_loupe_to_same_source_pixel(accepts, tmp_path):
    deck = accepts(edit('{ say "This capture', LOUPE))
    lowered = {}
    for cls in (Square, Reel, Landscape, Wide):
        run(deck, cls(tmp_path / f"{cls.name}.mp4", render=False))
        lowered[cls.name] = json.loads((tmp_path / f"{cls.name}.deck.json").read_text())
    assert [lowered[name]["aspect"] for name in ("square", "reel", "landscape", "wide")] == ["1:1", "9:16", "16:9", "16:9"]
    assert lowered["landscape"]["cards"] == lowered["wide"]["cards"]
    # Non-proof cards are identical across all aspects.
    for idx in (0, 2, 3):
        assert lowered["square"]["cards"][idx] == lowered["reel"]["cards"][idx] == lowered["landscape"]["cards"][idx]
    # Proof loupe origin maps back to the exact same source pixel (0.2, 0.3) of the 96x96 shot.png.
    for name, aspect in (("square", "1:1"), ("reel", "9:16"), ("landscape", "16:9")):
        card = lowered[name]["cards"][1]
        vw, vh, _ = proof_viewport(aspect, card["media"])
        rect = visible_rect(96, 96, vw, vh, is_still=True, crop=card.get("crop"))
        u, v = unproject_point(card["loupe"]["from"][0], card["loupe"]["from"][1], 96, 96, rect)
        assert abs(u - 0.2) < 0.01 and abs(v - 0.3) < 0.01, (name, card["loupe"], u, v)


def test_essay_handler_turns_voice_into_prose_and_camera_into_a_loupe(accepts, tmp_path):
    deck = accepts(edit('{ say "This capture', LOUPE))
    built = run(deck, Essay(tmp_path / "essay.html"))
    page = built.path.read_text()
    assert built.ok
    for beat in deck.beats:
        assert beat.say in page and beat.id in page
    assert "data-loupe=" in page and deck.evidence["shot"].sha256[:8] in page
    assert "\u2014" not in page and "#00" + "ffff" not in page.lower()


@pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome prints the PDF")
def test_sheet_handler_prints_a_pdf(accepts, tmp_path):
    built = run(accepts(BASE), Sheet(tmp_path / "sheet.pdf"))
    assert built.ok and built.path.read_bytes().startswith(b"%PDF")


def test_dispatch_picks_the_method_for_kind_and_handler(accepts, tmp_path):
    deck = accepts(edit('{ say "This capture', LOUPE))
    essay, sheet = Essay(tmp_path / "e.html"), Sheet(tmp_path / "s.pdf")
    for handler in (essay, sheet):
        handler.begin(deck)
        for call in deck.ops:
            handler.perform(call)
    assert "data-loupe" in essay.card(essay.sections[1])
    printed = sheet.card(sheet.sections[1])
    assert "data-loupe" not in printed and "Detail" in printed
    assert essay.card(essay.sections[0]) == sheet.card(sheet.sections[0])


def test_emit_rejects_a_handler_that_leaves_an_effect_unhandled(base):
    class Captions(Handler):
        name, handles = "captions", frozenset({"Voice"})

    with pytest.raises(Exception) as caught:
        check(edit("  use shot", "  emit captions\n  use shot"), base, {**HANDLERS, "captions": Captions})
    found = [d for d in caught.value.diagnostics if d.code == "E0501"]
    assert found and found[0].span.line == 2 and "Camera" in found[0].message


def test_running_a_partial_handler_fails_before_any_output(accepts):
    class Captions(Handler):
        name, handles = "captions", frozenset({"Voice"})

    with pytest.raises(UnhandledEffect):
        run(accepts(BASE), Captions())


def test_emit_rejects_an_unknown_target(rejects):
    rejects(edit("  use shot", "  emit hologram\n  use shot"), "E0101", 2)


def test_a_handler_must_implement_every_operation_it_claims():
    class Mute(Handler):
        name, handles = "mute", frozenset({"Voice"})

    with pytest.raises(TypeError):
        register(Mute)
    assert "mute" not in HANDLERS


def test_publish_is_an_effect_the_handler_records(accepts, tmp_path):
    deck = accepts(edit("  hook", '  publish "CTX-PROD-236"\n  hook'))
    handler = Essay(tmp_path / "essay.html")
    run(deck, handler)
    assert "Publish" in deck.effects and handler.drops == ["CTX-PROD-236"]


def test_publish_handler_dry_run_never_invokes_curl(accepts, tmp_path):
    deck = accepts(edit("  hook", '  publish "CTX-PROD-244"\n  hook'))
    called = []
    artifact = tmp_path / "demo.mp4"
    artifact.write_bytes(b"fake")
    built = run(deck, PublishDrop("https://example.invalid/drop", artifact, execute=False, runner=lambda *a, **k: called.append(a)))
    assert built.ok and not called
    assert built.receipt["mode"] == "dry-run"
    assert built.receipt["drops"][0]["card_id"] == "CTX-PROD-244"
    assert "dry_run=1" in built.log and "curl" in built.log


def test_publish_handler_execute_runs_curl_and_parses_receipt(accepts, tmp_path):
    deck = accepts(edit("  hook", '  publish "CTX-PROD-244"\n  hook'))
    artifact = tmp_path / "proof.png"
    artifact.write_bytes(b"png")
    seen = []

    def fake_run(cmd, **kwargs):
        seen.append(cmd)
        class R:
            returncode = 0
            stdout = '{"id":"drop_42","ok":true}'
            stderr = ""
        return R()

    built = run(deck, PublishDrop("https://example.invalid/drop", artifact, text="Beat v1.0", execute=True, runner=fake_run))
    assert built.ok and len(seen) == 1
    assert seen[0][:4] == ["curl", "-fsS", "-F", "text=Beat v1.0"]
    assert seen[0][4:7] == ["-F", f"file=@{artifact}", "https://example.invalid/drop"]
    assert built.receipt["drops"][0]["response"] == {"id": "drop_42", "ok": True}


def test_publish_handler_fails_cleanly_on_missing_artifact_when_executing(accepts, tmp_path):
    deck = accepts(edit("  hook", '  publish "CTX-PROD-244"\n  hook'))
    built = run(deck, PublishDrop("https://example.invalid/drop", tmp_path / "missing.mp4", execute=True))
    assert not built.ok and "artifact not found" in built.log
