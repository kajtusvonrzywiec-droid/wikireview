# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent demo implementation of the workflow of move-to-sandbox 9.1.
Source and credits: see DRAFT_MOVE.md. No Wikimedia writes.
"""
import json
import re
from pathlib import Path

# Etykiety CC-BY-SA-4.0 są oddzielnymi danymi; zob. THIRD_PARTY_NOTICES.md.
QUICK_LABELS = json.loads((Path(__file__).resolve().parent / "third_party" / "move_to_sandbox_labels.json").read_text(encoding="utf-8"))["entries"]
REASONS = {**dict(QUICK_LABELS), "custom": "Inne zalecenia"}

def target_title(author, title):
    return 'Wikipedysta:'+ (author or 'Brudnopis gościnny')+'/'+title

def normalize_target(value):
    if not isinstance(value,str):raise ValueError('Podaj nazwę brudnopisu.')
    value=' '.join(value.replace('_',' ').split())
    if not re.fullmatch(r'Wikipedysta:[^/]+/.+',value) or any(c in value for c in '#[]{}|<>') or len(value.encode('utf-8'))>255:
        raise ValueError('Podaj poprawny tytuł podstrony w przestrzeni Wikipedysta.')
    return value

def validate(data):
    target=normalize_target(data.get('target'))
    message=data.get('message')
    reason=data.get('reason')
    summary=data.get('summary')
    if reason not in REASONS or not isinstance(summary,str) or not summary.strip() or len(summary)>500:
        raise ValueError('Podaj uzasadnienie przeniesienia.')
    if not isinstance(message,str) or not message.strip() or len(message)>4000:
        raise ValueError('Uzupełnij wiadomość dla autora.')
    # The demo form has a separate, mandatory advice field. Do not send an empty generic message.
    advice=data.get('advice')
    if not isinstance(advice,str) or not advice.strip() or len(advice)>2000 or advice.strip() not in message:
        raise ValueError('Wskaż konkretne zalecenia w wiadomości dla autora.')
    return target
