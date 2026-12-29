"""Local ASR round-trip gate for Pulse audio and video verification.

Probes local Whisper backends in ranked order (mlx-whisper, whisper-cli,
faster-whisper, whisper) with zero paid APIs, transcribes rendered WAV/MP4
audio back against the reference narration script, and scores:
  - Normalized Word Error Rate (WER <= 5% default threshold)
  - Numeric entity recall (== 1.0 default threshold, catching digit drops/hallucinations)

Degrades gracefully with an explicit availability report when no local Whisper
backend is installed.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .tts_normalize import normalize_for_tts

DEFAULT_MAX_WER = 0.05
DEFAULT_MIN_NUMERIC_RECALL = 1.0

_HF_HUB_DIR = Path.home() / ".cache/huggingface/hub"
_MLX_PREFERRED_MODELS = (
    "mlx-community/whisper-small-mlx",
    "mlx-community/whisper-base-mlx",
    "mlx-community/whisper-tiny-mlx",
)
_GGML_SEARCH_DIRS = (
    Path("/opt/homebrew/share/whisper-cpp"),
    Path.home() / ".cache/whisper",
    Path.home() / ".local/share/whisper",
    Path.home() / "models",
)

_NUMBER_WORDS_ONES = {
    "zero": 0, "oh": 0,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
}
_NUMBER_WORDS_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_NUMBER_SCALES = {
    "hundred": 100,
    "thousand": 1000,
    "million": 1_000_000,
    "billion": 1_000_000_000,
    "trillion": 1_000_000_000_000,
}
_ORDINAL_WORDS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
    "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
    "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18,
    "nineteenth": 19, "twentieth": 20, "thirtieth": 30, "fortieth": 40,
    "fiftieth": 50, "sixtieth": 60, "seventieth": 70, "eightieth": 80,
    "ninetieth": 90, "hundredth": 100, "thousandth": 1000,
}
_ALL_NUM_TOKENS = frozenset(
    (*_NUMBER_WORDS_ONES, *_NUMBER_WORDS_TENS, *_NUMBER_SCALES, *_ORDINAL_WORDS)
)
_WORD_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")


@dataclass(frozen=True)
class ASRBackend:
    name: str
    available: bool
    binary: str | None = None
    model: str | None = None
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "available": self.available,
            "binary": self.binary,
            "model": self.model,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ASRMetrics:
    wer: float
    substitutions: int
    insertions: int
    deletions: int
    ref_words: int
    hyp_words: int
    numeric_entity_recall: float
    ref_numbers: list[str]
    hyp_numbers: list[str]
    missing_numbers: list[str]
    mismatches: list[tuple[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "wer": round(self.wer, 4),
            "wer_pct": round(self.wer * 100.0, 2),
            "substitutions": self.substitutions,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "ref_words": self.ref_words,
            "hyp_words": self.hyp_words,
            "numeric_entity_recall": round(self.numeric_entity_recall, 4),
            "ref_numbers": list(self.ref_numbers),
            "hyp_numbers": list(self.hyp_numbers),
            "missing_numbers": list(self.missing_numbers),
            "mismatches": [[a, b] for a, b in self.mismatches],
        }


@dataclass
class ASRGateResult:
    status: str  # "pass" | "fail" | "skipped"
    ok: bool
    backend: str
    model: str | None = None
    reference: str = ""
    transcript: str = ""
    metrics: ASRMetrics | None = None
    max_wer: float = DEFAULT_MAX_WER
    min_numeric_recall: float = DEFAULT_MIN_NUMERIC_RECALL
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    availability: list[dict] = field(default_factory=list)

    def summary_line(self) -> str:
        if self.status == "skipped":
            reason = self.warnings[0] if self.warnings else "no local Whisper backend available"
            return f"asr status=skipped backend={self.backend} reason={reason}"
        m = self.metrics
        wer_pct = f"{m.wer * 100:.1f}%" if m else "-"
        num_rec = f"{m.numeric_entity_recall * 100:.1f}%" if m else "-"
        flags = []
        if m and m.wer > self.max_wer:
            flags.append(f"wer>{self.max_wer * 100:g}%")
        if m and m.numeric_entity_recall < self.min_numeric_recall:
            flags.append(f"missing_nums={','.join(m.missing_numbers)}")
        flag_str = f" flags={';'.join(flags)}" if flags else ""
        return (
            f"asr status={self.status} backend={self.backend} "
            f"wer={wer_pct} numeric_recall={num_rec}{flag_str}"
        )

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "ok": self.ok,
            "backend": self.backend,
            "model": self.model,
            "reference": self.reference,
            "transcript": self.transcript,
            "thresholds": {
                "max_wer": self.max_wer,
                "min_numeric_recall": self.min_numeric_recall,
            },
            "metrics": self.metrics.to_dict() if self.metrics else None,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "availability": list(self.availability),
        }


def _find_cached_mlx_model(hub_dir: Path | None = None) -> str:
    override = os.environ.get("PULSE_ASR_MODEL")
    if override:
        return override
    root = hub_dir or _HF_HUB_DIR
    for model_id in _MLX_PREFERRED_MODELS:
        cache_name = "models--" + model_id.replace("/", "--")
        if (root / cache_name / "snapshots").is_dir():
            return model_id
    return _MLX_PREFERRED_MODELS[-1]


def _find_ggml_model(search_dirs: tuple[Path, ...] = _GGML_SEARCH_DIRS) -> Path | None:
    override = os.environ.get("PULSE_WHISPER_MODEL")
    if override and Path(override).is_file():
        return Path(override)
    for directory in search_dirs:
        if not directory.is_dir():
            continue
        for pattern in ("ggml-small*.bin", "ggml-base*.bin", "ggml-tiny*.bin", "ggml-*.bin"):
            matches = sorted(directory.glob(pattern))
            if matches:
                return matches[0]
    return None


def probe_asr_backends(
    *,
    which=shutil.which,
    find_spec=importlib.util.find_spec,
    hub_dir: Path | None = None,
    ggml_dirs: tuple[Path, ...] = _GGML_SEARCH_DIRS,
    extra_bin_dirs: tuple[Path, ...] | None = None,
) -> list[ASRBackend]:
    """Probe all supported local Whisper backends and report exact availability."""
    results: list[ASRBackend] = []
    if extra_bin_dirs is None:
        extra_bin_dirs = (
            (Path.home() / ".local/bin", Path("/opt/homebrew/bin"))
            if which is shutil.which
            else ()
        )

    def _locate(names: tuple[str, ...]) -> str | None:
        for directory in extra_bin_dirs:
            for name in names:
                candidate = directory / name
                if candidate.exists():
                    return str(candidate)
        for name in names:
            found = which(name)
            if found:
                return found
        return None

    # 1. mlx_whisper (Apple Silicon MLX, 100% local)
    mlx_bin = _locate(("mlx_whisper", "mlx-whisper"))
    if mlx_bin:
        model = _find_cached_mlx_model(hub_dir)
        results.append(ASRBackend("mlx-whisper", True, binary=mlx_bin, model=model, reason="local binary ready"))
    else:
        results.append(ASRBackend("mlx-whisper", False, reason="mlx_whisper not found in PATH or ~/.local/bin"))

    # 2. whisper-cli (whisper.cpp)
    wcli = _locate(("whisper-cli",))
    ggml = _find_ggml_model(ggml_dirs)
    if wcli and ggml:
        results.append(ASRBackend("whisper-cli", True, binary=wcli, model=str(ggml), reason="local binary and ggml model ready"))
    elif wcli:
        results.append(ASRBackend("whisper-cli", False, binary=wcli, reason="whisper-cli found but no ggml-*.bin model file located"))
    else:
        results.append(ASRBackend("whisper-cli", False, reason="whisper-cli not found in PATH"))

    # 3. faster-whisper (Python module or CLI)
    fw_bin = _locate(("faster-whisper",))
    fw_mod = find_spec("faster_whisper") is not None
    if fw_mod or fw_bin:
        model = os.environ.get("PULSE_ASR_MODEL", "base.en")
        results.append(
            ASRBackend(
                "faster-whisper",
                True,
                binary=fw_bin or "python:faster_whisper",
                model=model,
                reason="python module available" if fw_mod else "local binary ready",
            )
        )
    else:
        results.append(ASRBackend("faster-whisper", False, reason="faster_whisper package/CLI not installed"))

    # 4. openai-whisper CLI
    wh_bin = _locate(("whisper",))
    if wh_bin:
        model = os.environ.get("PULSE_ASR_MODEL", "base.en")
        results.append(ASRBackend("whisper", True, binary=wh_bin, model=model, reason="local CLI ready"))
    else:
        results.append(ASRBackend("whisper", False, reason="whisper CLI not found in PATH"))

    return results


def detect_asr_backend(
    preferred: str | None = None,
    *,
    which=shutil.which,
    find_spec=importlib.util.find_spec,
    hub_dir: Path | None = None,
    ggml_dirs: tuple[Path, ...] = _GGML_SEARCH_DIRS,
) -> tuple[ASRBackend | None, list[ASRBackend]]:
    """Select the highest-priority available local Whisper backend."""
    probed = probe_asr_backends(which=which, find_spec=find_spec, hub_dir=hub_dir, ggml_dirs=ggml_dirs)
    if preferred and preferred.lower() == "none":
        return None, probed
    if preferred:
        key = preferred.strip().lower().replace("_", "-")
        for b in probed:
            if b.name == key and b.available:
                return b, probed
        return None, probed
    for b in probed:
        if b.available:
            return b, probed
    return None, probed


def canonicalize_for_asr(text: str) -> list[str]:
    """Normalize reference or ASR hypothesis text into canonical lowercase word tokens.

    Expands digits, decimals, percentages, units, and acronyms consistently on
    both sides while keeping standard dictionary spellings (so Whisper outputs
    like 'forte' or 'Chromium' match the reference cleanly).
    """
    expanded = normalize_for_tts(text, phonetic_pitfalls=False).lower()
    # Collapse filler "and" inside spoken numbers ("one hundred and five" -> "one hundred five").
    expanded = re.sub(r"\b(hundred|thousand|million|billion)\s+and\s+", r"\1 ", expanded)
    expanded = expanded.replace("-", " ").replace("’", "'")
    return _WORD_RE.findall(expanded)


def parse_word_number_span(tokens: list[str], start: int) -> tuple[str | None, int]:
    """Parse a contiguous run of English number words starting at `start` into a canonical string."""
    idx = start
    n = len(tokens)
    if idx >= n or tokens[idx] not in _ALL_NUM_TOKENS:
        return None, start

    # Handle standalone ordinal ("first", "third", "twentieth") or compound ("twenty first").
    total = 0
    current = 0
    consumed = False
    is_ordinal = False

    while idx < n:
        tok = tokens[idx]
        if tok in _NUMBER_WORDS_ONES:
            # Avoid merging two separate single numbers like "four six" into one unless scale/tens precedes.
            if consumed and current == 0 and total == 0:
                break
            if consumed and current > 0 and current < 20:
                break
            current += _NUMBER_WORDS_ONES[tok]
            consumed = True
            idx += 1
        elif tok in _NUMBER_WORDS_TENS:
            if consumed and current > 0 and current < 100:
                break
            current += _NUMBER_WORDS_TENS[tok]
            consumed = True
            idx += 1
        elif tok == "hundred":
            if not consumed:
                current = 1
            current *= 100
            consumed = True
            idx += 1
        elif tok in _NUMBER_SCALES:
            if not consumed:
                current = 1
            total += current * _NUMBER_SCALES[tok]
            current = 0
            consumed = True
            idx += 1
        elif tok in _ORDINAL_WORDS:
            val = _ORDINAL_WORDS[tok]
            if val in (100, 1000):
                if not consumed:
                    current = 1
                total += current * val
                current = 0
            else:
                if consumed and current > 0 and current < 20:
                    break
                current += val
            consumed = True
            is_ordinal = True
            idx += 1
            break
        else:
            break

    if not consumed:
        return None, start

    value = total + current
    # Check for decimal continuation: "point one four"
    if not is_ordinal and idx + 1 < n and tokens[idx] == "point" and tokens[idx + 1] in _NUMBER_WORDS_ONES:
        idx += 1
        frac_digits: list[str] = []
        while idx < n and tokens[idx] in _NUMBER_WORDS_ONES and _NUMBER_WORDS_ONES[tokens[idx]] < 10:
            frac_digits.append(str(_NUMBER_WORDS_ONES[tokens[idx]]))
            idx += 1
        if frac_digits:
            return f"{value}.{''.join(frac_digits)}", idx

    return str(value), idx


def extract_numeric_entities(text: str) -> list[str]:
    """Extract canonical numeric entities from raw or spoken text.

    Both '4' and 'four' produce '4'; '105' and 'one hundred five' produce '105';
    '3.14' and 'three point one four' produce '3.14'.
    """
    tokens = canonicalize_for_asr(text)
    entities: list[str] = []
    i = 0
    while i < len(tokens):
        val, next_i = parse_word_number_span(tokens, i)
        if val is not None:
            entities.append(val)
            i = next_i
        else:
            i += 1
    return entities


def _align_words(ref: list[str], hyp: list[str]) -> tuple[int, int, int, list[tuple[str, str]]]:
    """Compute Levenshtein alignment (S, I, D) and mismatch pairs between word lists."""
    m, n = len(ref), len(hyp)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    op = [[""] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        dp[i][0] = i
        op[i][0] = "D"
    for j in range(1, n + 1):
        dp[0][j] = j
        op[0][j] = "I"
    for i in range(1, m + 1):
        r_tok = ref[i - 1]
        for j in range(1, n + 1):
            h_tok = hyp[j - 1]
            if r_tok == h_tok:
                dp[i][j] = dp[i - 1][j - 1]
                op[i][j] = "M"
            else:
                sub = dp[i - 1][j - 1] + 1
                ins = dp[i][j - 1] + 1
                dele = dp[i - 1][j] + 1
                best = min(sub, ins, dele)
                dp[i][j] = best
                op[i][j] = "S" if best == sub else ("D" if best == dele else "I")

    subs = ins = dels = 0
    mismatches: list[tuple[str, str]] = []
    i, j = m, n
    while i > 0 or j > 0:
        action = op[i][j]
        if action == "M":
            i -= 1
            j -= 1
        elif action == "S":
            subs += 1
            mismatches.append((ref[i - 1], hyp[j - 1]))
            i -= 1
            j -= 1
        elif action == "D":
            dels += 1
            mismatches.append((ref[i - 1], "<missing>"))
            i -= 1
        else:
            ins += 1
            mismatches.append(("<extra>", hyp[j - 1]))
            j -= 1
    mismatches.reverse()
    return subs, ins, dels, mismatches


def score_transcript(reference: str, hypothesis: str) -> ASRMetrics:
    """Deterministically compute normalized WER and numeric entity recall."""
    ref_tokens = canonicalize_for_asr(reference)
    hyp_tokens = canonicalize_for_asr(hypothesis)
    subs, ins, dels, mismatches = _align_words(ref_tokens, hyp_tokens)
    wer = (subs + ins + dels) / len(ref_tokens) if ref_tokens else (0.0 if not hyp_tokens else 1.0)

    ref_nums = extract_numeric_entities(reference)
    hyp_nums = extract_numeric_entities(hypothesis)
    if not ref_nums:
        recall = 1.0
        missing: list[str] = []
    else:
        ref_counts = Counter(ref_nums)
        hyp_counts = Counter(hyp_nums)
        matched = sum(min(ref_counts[k], hyp_counts[k]) for k in ref_counts)
        recall = matched / len(ref_nums)
        missing = []
        remaining = Counter(hyp_counts)
        for num in ref_nums:
            if remaining[num] > 0:
                remaining[num] -= 1
            else:
                missing.append(num)

    return ASRMetrics(
        wer=wer,
        substitutions=subs,
        insertions=ins,
        deletions=dels,
        ref_words=len(ref_tokens),
        hyp_words=len(hyp_tokens),
        numeric_entity_recall=recall,
        ref_numbers=ref_nums,
        hyp_numbers=hyp_nums,
        missing_numbers=missing,
        mismatches=mismatches,
    )


def evaluate_transcript_gate(
    reference: str,
    transcript: str,
    *,
    backend: str = "simulated",
    model: str | None = None,
    max_wer: float = DEFAULT_MAX_WER,
    min_numeric_recall: float = DEFAULT_MIN_NUMERIC_RECALL,
    availability: list[dict] | None = None,
) -> ASRGateResult:
    """Apply WER and numeric entity recall thresholds to a reference/transcript pair."""
    metrics = score_transcript(reference, transcript)
    errors: list[str] = []
    warnings: list[str] = []

    if metrics.wer > max_wer:
        top = ", ".join(f"{a}->{b}" for a, b in metrics.mismatches[:5])
        errors.append(
            f"ASR WER {metrics.wer * 100:.1f}% exceeds {max_wer * 100:g}% threshold"
            + (f" (mismatches: {top})" if top else "")
        )
    if metrics.numeric_entity_recall < min_numeric_recall:
        errors.append(
            f"ASR numeric entity recall {metrics.numeric_entity_recall * 100:.1f}% < "
            f"{min_numeric_recall * 100:g}% (missing numbers: {', '.join(metrics.missing_numbers)})"
        )

    passed = not errors
    return ASRGateResult(
        status="pass" if passed else "fail",
        ok=passed,
        backend=backend,
        model=model,
        reference=reference,
        transcript=transcript,
        metrics=metrics,
        max_wer=max_wer,
        min_numeric_recall=min_numeric_recall,
        warnings=warnings,
        errors=errors,
        availability=availability or [],
    )


def _extract_wav_16k_mono(media_path: Path, out_wav: Path, runner=subprocess.run) -> Path:
    res = runner(
        [
            "ffmpeg", "-v", "error", "-y", "-i", str(media_path),
            "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav),
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg audio extraction failed for {media_path}: {res.stderr.strip()}")
    return out_wav


def transcribe_local(
    audio_path: Path,
    backend: ASRBackend,
    *,
    model: str | None = None,
    language: str = "en",
    runner=subprocess.run,
) -> str:
    """Transcribe a local WAV/MP4 file using the detected local Whisper backend."""
    media = Path(audio_path)
    if not media.is_file():
        raise FileNotFoundError(f"audio file not found: {media}")
    chosen_model = model or backend.model

    with tempfile.TemporaryDirectory(prefix="pulse-asr-") as tmp:
        work = Path(tmp)
        target = media
        if backend.name == "whisper-cli" or media.suffix.lower() not in (".wav", ".mp3", ".m4a", ".flac"):
            target = _extract_wav_16k_mono(media, work / "audio_16k.wav", runner=runner)

        if backend.name == "mlx-whisper":
            cmd = [
                backend.binary,
                str(target),
                "--model", str(chosen_model),
                "--language", language,
                "--output-format", "json",
                "--output-dir", str(work),
                "--verbose", "False",
            ]
            res = runner(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"mlx-whisper failed: {(res.stderr or res.stdout)[-800:]}")
            json_files = sorted(work.glob("*.json"))
            if not json_files:
                raise RuntimeError("mlx-whisper produced no JSON transcript")
            data = json.loads(json_files[0].read_text())
            return str(data.get("text", "")).strip()

        if backend.name == "whisper-cli":
            out_prefix = work / "out"
            cmd = [
                backend.binary,
                "-m", str(chosen_model),
                "-f", str(target),
                "-l", language,
                "-otxt",
                "-of", str(out_prefix),
                "-nt",
            ]
            res = runner(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"whisper-cli failed: {(res.stderr or res.stdout)[-800:]}")
            txt = out_prefix.with_suffix(".txt")
            return txt.read_text().strip() if txt.is_file() else (res.stdout or "").strip()

        if backend.name == "faster-whisper":
            script = (
                "import sys; from faster_whisper import WhisperModel; "
                "m = WhisperModel(sys.argv[2], compute_type='int8'); "
                "segs, _ = m.transcribe(sys.argv[1], language=sys.argv[3]); "
                "print(' '.join(s.text.strip() for s in segs))"
            )
            res = runner(["python3", "-c", script, str(target), str(chosen_model or "base.en"), language], capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"faster-whisper failed: {(res.stderr or res.stdout)[-800:]}")
            return (res.stdout or "").strip()

        if backend.name == "whisper":
            cmd = [
                backend.binary,
                str(target),
                "--model", str(chosen_model or "base.en"),
                "--language", language,
                "--output_format", "json",
                "--output_dir", str(work),
            ]
            res = runner(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"whisper CLI failed: {(res.stderr or res.stdout)[-800:]}")
            json_files = sorted(work.glob("*.json"))
            if not json_files:
                raise RuntimeError("whisper CLI produced no JSON transcript")
            data = json.loads(json_files[0].read_text())
            return str(data.get("text", "")).strip()

    raise ValueError(f"unsupported ASR backend: {backend.name}")


def extract_reference_script(deck_path: Path) -> str:
    """Extract reference narration text from a .deck.json or .pulse file."""
    path = Path(deck_path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text())
        cards = data.get("cards", [])
        lines = [str(line).strip() for c in cards if (line := c.get("voice") or c.get("say"))]
        return " ".join(lines)
    if path.suffix.lower() == ".pulse":
        from .checker import check

        deck, _ = check(path.read_text(), path.resolve().parent)
        lines = [b.say.strip() for b in deck.beats if b.say]
        return " ".join(lines)
    return path.read_text().strip()


def run_asr_gate(
    audio_path: Path,
    reference_text: str,
    *,
    preferred_backend: str | None = None,
    model: str | None = None,
    max_wer: float = DEFAULT_MAX_WER,
    min_numeric_recall: float = DEFAULT_MIN_NUMERIC_RECALL,
    require_backend: bool = False,
    transcriber=None,
    which=shutil.which,
    find_spec=importlib.util.find_spec,
    hub_dir: Path | None = None,
    ggml_dirs: tuple[Path, ...] = _GGML_SEARCH_DIRS,
    runner=subprocess.run,
) -> ASRGateResult:
    """Run the full local ASR round-trip gate on an audio/video file."""
    media = Path(audio_path)
    backend, probed = detect_asr_backend(
        preferred_backend,
        which=which,
        find_spec=find_spec,
        hub_dir=hub_dir,
        ggml_dirs=ggml_dirs,
    )
    avail_dicts = [b.to_dict() for b in probed]

    if not reference_text.strip():
        return ASRGateResult(
            status="skipped",
            ok=True,
            backend=backend.name if backend else "none",
            model=model or (backend.model if backend else None),
            reference=reference_text,
            max_wer=max_wer,
            min_numeric_recall=min_numeric_recall,
            warnings=["empty reference narration; ASR gate skipped"],
            availability=avail_dicts,
        )

    if transcriber is not None:
        transcript = transcriber(media)
        return evaluate_transcript_gate(
            reference_text,
            transcript,
            backend=preferred_backend or "custom",
            model=model,
            max_wer=max_wer,
            min_numeric_recall=min_numeric_recall,
            availability=avail_dicts,
        )

    if backend is None:
        msg = "no local Whisper backend available (checked: " + ", ".join(
            f"{b.name}={b.reason}" for b in probed
        ) + ")"
        return ASRGateResult(
            status="fail" if require_backend else "skipped",
            ok=not require_backend,
            backend="none",
            reference=reference_text,
            max_wer=max_wer,
            min_numeric_recall=min_numeric_recall,
            warnings=[] if require_backend else [msg],
            errors=[msg] if require_backend else [],
            availability=avail_dicts,
        )

    if not media.is_file():
        return ASRGateResult(
            status="fail",
            ok=False,
            backend=backend.name,
            model=model or backend.model,
            reference=reference_text,
            max_wer=max_wer,
            min_numeric_recall=min_numeric_recall,
            errors=[f"audio/video file not found: {media}"],
            availability=avail_dicts,
        )

    transcript = transcribe_local(media, backend, model=model, runner=runner)
    return evaluate_transcript_gate(
        reference_text,
        transcript,
        backend=backend.name,
        model=model or backend.model,
        max_wer=max_wer,
        min_numeric_recall=min_numeric_recall,
        availability=avail_dicts,
    )
