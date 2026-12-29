"""Plan aligned takes without rendering. Only an explicit --edge sends speech to a service."""
import argparse
import asyncio
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import wave

from media import document, sha

ROOT = Path(__file__).resolve().parent
EDGE = ('en-US-AndrewMultilingualNeural', 'en-US-AvaMultilingualNeural', 'en-GB-RyanNeural')
FIELDS = ('text', 'voice', 'model', 'rate', 'direction', 'pronunciation')


def key(line):
    return {k: line.get(k, '') for k in FIELDS}


def matches(line, take):
    return all((not v and k == 'model') or v == take.get(k, '') for k, v in key(line).items())


def digest(line):
    return hashlib.sha256(json.dumps(key(line), sort_keys=True).encode()).hexdigest()


def checked_path(folder, t):
    path = (folder/t['wav']).resolve(strict=True)
    if not path.is_relative_to(folder.resolve()) or path.suffix.lower() != '.wav':
        raise ValueError(f"Keep {t['wav']} inside {folder}")
    if t.get('digest') and t['digest'] != 'sha256:' + sha(path):
        raise ValueError(f'{path} no longer matches its alignment. Import the replacement with fresh word times.')
    try:
        with wave.open(str(path)) as wav:
            if abs(wav.getnframes() / wav.getframerate() - t['seconds']) > 1.1 / wav.getframerate():
                raise ValueError(f"Wrong duration for {path}. Align the edited take before using it.")
    except wave.Error as e:
        raise ValueError(f'{path} needs a PCM WAV take. {e}') from e
    return path


def check_words(t):
    words = t['words']
    expected = t['text'].split()
    if not isinstance(words, list) or any(not isinstance(w, dict) or
            type(w.get('count', 1)) is not int or w.get('count', 1) < 1 for w in words):
        raise ValueError('A measured speech group must cover one or more consecutive words.')
    covered = sum(w.get('count', 1) for w in words)
    if covered != len(expected) or not expected:
        raise ValueError(f"{t['text']} needs {len(expected)} words. Received {covered}. Supply a corrected alignment.")
    end = 0.0
    for i, word in enumerate(words):
        if (any(type(word.get(k)) not in (int, float) for k in ('start', 'end')) or
                not (end <= word['start'] < word['end'] <= t['seconds']) or type(word.get('heard')) is not bool):
            raise ValueError(f"Word {i+1} in {t['text']} needs ordered times inside the take and a heard flag")
        end = word['end']


def recordings(index):
    takes = document(index).get('takes')
    if not isinstance(takes, list) or any(not isinstance(t, dict) for t in takes):
        raise ValueError(f"{index} needs a takes array")
    for i, t in enumerate(takes):
        if (any(not isinstance(t.get(k), str) or not t[k].strip() for k in ('text', 'voice', 'wav')) or
                any(not isinstance(t.get(k, ''), str) for k in ('direction', 'pronunciation', 'digest', 'model')) or
                any(type(t.get(k)) not in (int, float) or not math.isfinite(t[k]) or t[k] <= 0
                    for k in ('rate', 'seconds')) or not isinstance(t.get('words'), list)):
            raise ValueError(f'{index} take {i+1} needs text, voice, wav, positive rate and seconds, and measured words.')
    return takes


async def synthesize(line, tmp, edge_tts, name):
    if line['voice'] not in EDGE or line['direction'] or line['pronunciation']:
        raise ValueError(f"Line {line['line']} needs a directed or different voice. Use --import with its aligned take.")
    if line['model'] and line['model'] != 'edge-tts/' + edge_tts.__version__:
        raise ValueError(f"Use {line['model']} for line {line['line']} or change the film's model explicitly.")
    rate = 100 * (line['rate'] - 1)
    if abs(round(rate)-rate) > 1e-8:
        raise ValueError('Edge accepts speech rate changes in whole percentages')
    audio, wav = tmp/(name+'.mp3'), tmp/(name+'.wav')
    speech = edge_tts.Communicate(line['text'], line['voice'], rate=f'{round(rate):+d}%', boundary='WordBoundary')
    words = []
    with audio.open('wb') as out:
        async for part in speech.stream():
            if part['type'] == 'audio':
                out.write(part['data'])
            elif part['type'] == 'WordBoundary':
                words.append(dict(start=part['offset']/1e7, end=(part['offset']+part['duration'])/1e7,
                                  heard=True, word=part['text'], count=len(part['text'].split())))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-nostdin', '-i', audio, '-ar', '48000', '-ac', '1', wav], check=True)
    with wave.open(str(wav)) as w:
        duration = w.getnframes() / w.getframerate()
    take = dict(key(line), model='edge-tts/' + edge_tts.__version__, words=words, seconds=duration)
    check_words(take)
    def normalized(text):
        return re.sub(r"[^\w]", "", text).lower()
    spoken = [word for span in words for word in span['word'].split()]
    for actual, source in zip(spoken, line['text'].split()):
        if normalized(actual) != normalized(source):
            raise ValueError(f"Edge said {actual!r} for {source!r} on line {line['line']}. Import an aligned take.")
    return take, wav


def main(args):
    parser = argparse.ArgumentParser(prog='pulse record', description=__doc__)
    parser.add_argument('film', type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--edge', action='store_true', help='Record missing internal lines with an approved Edge voice')
    action.add_argument('--import', dest='source', type=Path, help='Folder containing an aligned index.json and WAV files')
    parser.add_argument('--turn', action='append', help='Limit to this spoken turn, repeatable')
    parser.add_argument('--retake', action='store_true', help='Replace the selected take and retain its previous WAV and alignment in history')
    opts = parser.parse_args(args)
    if opts.retake and (not opts.turn or not (opts.edge or opts.source)):
        parser.error('--retake needs --turn NAME and either --edge or --import DIR')
    film = opts.film.resolve(strict=True)
    folder = film.parent/'takes'
    index = folder/'index.json'
    available = recordings(index) if index.exists() else []
    lines = json.loads(subprocess.check_output([ROOT/'pulse', 'script', film]))
    unknown = set(opts.turn or []) - {line['turn'] for line in lines}
    if unknown:
        raise ValueError(f"Unknown spoken turn {', '.join(sorted(unknown))}")
    missing, report, replacing = {}, [], {}
    for line in lines:
        if opts.turn and line['turn'] not in opts.turn:
            continue
        existing = [t for t in available if matches(line, t)]
        if len(existing) > 1:
            raise ValueError(f"Ambiguous take on line {line['line']}. Set an explicit voice model or keep one matching take.")
        if existing and not opts.retake:
            checked_path(folder, existing[0])
            check_words(existing[0])
            line.update(wav=existing[0]['wav'], model=existing[0].get('model', ''))
        else:
            missing[digest(line)] = line
            if existing:
                replacing[digest(line)] = existing[0]
        report.append(dict(key(line), id=digest(line), turn=line['turn'], line=line['line'], wav=line['wav']))
    if opts.retake:
        for line in lines:
            if line['turn'] not in opts.turn and digest(line) in replacing:
                raise ValueError(f"Turn {line['turn']} uses the same take. Include --turn {line['turn']} or give it separate delivery instructions.")
    if missing and (opts.edge or opts.source):
        if opts.edge:
            try:
                import edge_tts
            except ImportError as e:
                raise ValueError('Install edge-tts in this Python environment to use --edge') from e
        else:
            provided = recordings(opts.source/'index.json')
        folder.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as work:
            tmp = Path(work)
            for request, line in missing.items():
                if opts.edge:
                    for attempt in range(2):
                        try:
                            take, wav = asyncio.run(asyncio.wait_for(synthesize(line, tmp, edge_tts, request), timeout=60))
                            break
                        except (TimeoutError, RuntimeError, OSError, edge_tts.exceptions.EdgeTTSException) as e:
                            if attempt:
                                raise ValueError(f"Edge failed on line {line['line']}. Earlier takes are saved. {e}") from e
                            print(f"Retrying line {line['line']} after {type(e).__name__}", file=sys.stderr)
                else:
                    takes = [t for t in provided if matches(line, t)]
                    if len(takes) != 1:
                        raise ValueError(f"Expected one matching aligned take for line {line['line']}. Found {len(takes)}.")
                    take = takes[0]
                    check_words(take)
                    wav = checked_path(opts.source, take)
                stamp = sha(wav)
                stem = f"{digest(take)[:16]}-{stamp[:16]}"
                staged = tmp/(stem+'.wav')
                shutil.copyfile(wav, staged)
                if sha(staged) != stamp:
                    raise ValueError(f'The recording for line {line["line"]} changed during import. Check the alignment and retry.')
                # Publish one aligned line at a time. A failed service call must never
                # discard earlier takes or overwrite another recorder's work.
                lock = os.open(folder, os.O_RDONLY)
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    data = document(index) if index.exists() else {'takes': []}
                    prior = replacing.get(request)
                    now = [other for other in data['takes'] if matches(line, other)]
                    if now != ([prior] if prior else []):
                        raise ValueError(f"Line {line['line']} was just recorded elsewhere. Inspect the new take before replacing it.")
                    name = stem+'.wav'
                    count = 1
                    # A hand edit can occupy the content-derived filename. Keep those
                    # bytes intact and let --retake repair the active alignment.
                    while (folder/name).is_symlink() or ((folder/name).exists() and
                            (not (folder/name).is_file() or sha(folder/name) != stamp)):
                        count += 1
                        name = f'{stem}-{count}.wav'
                    take.update(wav=name, digest='sha256:' + stamp)
                    if prior:
                        data['takes'].remove(prior)
                        # History lives outside the active list. Earlier content-addressed
                        # WAVs stay in place, even when the same line is recorded twice.
                        history = data.setdefault('history', [])
                        if not isinstance(history, list):
                            raise ValueError(f'{index} history must be a list of earlier takes')
                        history.append(prior)
                    data['takes'].append(take)
                    (tmp/'index.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')
                    if not (folder/name).exists():
                        staged.rename(folder/name)
                    (tmp/'index.json').replace(index)
                finally:
                    os.close(lock)
                for row in report:
                    if row['id'] == request:
                        row.update(wav=name, model=take.get('model',''), id=digest(take))
                        if prior:
                            row.update(previous=prior['wav'])
    print(json.dumps(dict(schema='pulse.record/1', missing=sum(not t['wav'] for t in report), lines=report), indent=2))
    return 0
