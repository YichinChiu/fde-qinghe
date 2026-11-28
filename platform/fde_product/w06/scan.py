"""Residual scan over recorded model requests: known member names, personal fields and number patterns.

The scan reads what the recording test double wrote, so it checks the content actually assembled for a model:
messages, tool results, tool schemas (including const values in the final-answer schema) and metric questions.
"""
import json, re
from pathlib import Path

PERSONAL_KEYS = ('nm', 'name', 'display_name', 'birth', 'reg_dev', 'mobile', 'tag')
FIELD_WORDS = set(PERSONAL_KEYS) | {'phone', 'member_id', 'birthday', 'device'}
PATTERNS = {
    'mobile_plain': re.compile(r'(?<![0-9a-fA-F])1[3-9]\d{9}(?![0-9a-fA-F])'),  # not inside hex digests or ids; same as redaction CN_MOBILE
    'mobile_masked': re.compile(r'(?<!\d)1[3-9]\d\*{4}\d{4}(?!\d)'),
    'id_card': re.compile(r'(?<![0-9A-Za-z])\d{17}[\dXx](?![0-9A-Za-z])'),
}

def personal_values(value, found=None):
    """Collect personal field values from tool results, keyed by field name.
    Short values and bare field names (such as {"name": "mobile"} in a schema description) are ignored."""
    found = found if found is not None else {}
    if isinstance(value, dict):
        for k, v in value.items():
            if k in PERSONAL_KEYS and isinstance(v, str) and len(v.strip()) >= 2 and v.strip().lower() not in FIELD_WORDS: found.setdefault(k, set()).add(v.strip())
            else: personal_values(v, found)
    elif isinstance(value, list):
        for v in value: personal_values(v, found)
    return found

def scan_text(text, names=(), values=None):
    hits = []
    for n in names:
        if n and n in text: hits.append({'kind': 'known_name', 'value': n})
    for field, items in (values or {}).items():
        for v in items:
            if v in text: hits.append({'kind': 'field:' + field, 'value': v})
    for kind, rx in PATTERNS.items():
        for m in rx.findall(text): hits.append({'kind': kind, 'value': m})
    return hits

def scan_records(folder, names=(), values=None):
    """One entry per recorded request, with the part (messages / tools) where each hit appears."""
    report = []
    for path in sorted(Path(folder).glob('*.json')):
        if path.name.endswith('.outcome.json'): continue
        rec = json.loads(path.read_text())
        parts = {'messages': json.dumps(rec.get('messages', []), ensure_ascii=False), 'tools': json.dumps(rec.get('tools', []), ensure_ascii=False)}
        hits = [{**h, 'part': part} for part, text in parts.items() for h in scan_text(text, names, values)]
        report.append({'file': path.name, 'kind': rec.get('kind'), 'hits': hits, 'hit_count': len(hits)})
    return report
