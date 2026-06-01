import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from commands.parser import parse_transcription

samples = [
    'Create a Flask API',
    'clear',
    'new session',
    'stop',
    'exit',
    'help',
    '',
]

for sample in samples:
    parsed = parse_transcription(sample)
    print(f"{sample!r} => {parsed.kind} {parsed.command} {parsed.matched_phrase}")
