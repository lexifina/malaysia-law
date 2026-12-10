"""Writes the notes of the Laws of Malaysia reprint of the Federal Constitution to constitution/notes.json, adds one
line about them to constitution/README.md, and optionally commits.

    python -X utf8 tools/constitution/notes_lom.py --src DIR [--commit]

Source: the English reprint on the Laws of Malaysia portal (https://lom.agc.gov.my/federal-constitution.php), PDF
https://lom.agc.gov.my/ilims/upload/portal/akta/outputaktap/2630992_BI/REPRINT%202025%20-%20BI%20WJW25%EF%80%A20908%20Teks%20B5.pdf
(DIR/fc_bi.pdf, downloaded when missing). The reprint prints its amendment and source notes on separate "NOTES"
pages. `pdftotext -layout` reads them; a line that is exactly a provision heading ("Art. 95a", "Part VI",
"Eleventh Schedule", "... Schedule—(cont.)") starts an entry and every other line belongs to the current entry, as the
page sets it (common indentation removed). The running header ("Federal Constitution", "NOTES") is dropped.
Check: the non-space characters of all entries equal those of all NOTES pages without that header ("N/N chars").
--commit: one commit, Kind: documentation, author and committer Lexifina, dated now.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = 'https://lom.agc.gov.my/federal-constitution.php'
PDF = ('https://lom.agc.gov.my/ilims/upload/portal/akta/outputaktap/2630992_BI/'
       'REPRINT%202025%20-%20BI%20WJW25%EF%80%A20908%20Teks%20B5.pdf')
ORD = 'First|Second|Third|Fourth|Fifth|Sixth|Seventh|Eighth|Ninth|Tenth|Eleventh|Twelfth|Thirteenth'
HEAD = re.compile(rf'^(Art\. \d+[a-z]*|Part [IVXLC]+[A-Z]?|({ORD}) Schedule)(—\(cont\.\))?$')
LINE = ('Notes: notes.json holds the amendment and source notes printed on the NOTES pages of the Laws of Malaysia '
        'reprint, one entry per provision heading.')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', type=Path, required=True)
    ap.add_argument('--commit', action='store_true')
    a = ap.parse_args()
    pdf = a.src / 'fc_bi.pdf'
    if not pdf.exists():
        with urllib.request.urlopen(urllib.request.Request(PDF, headers={'User-Agent': 'Mozilla/5.0'}), timeout=120) as r:
            pdf.write_bytes(r.read())
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    pages = subprocess.run(['pdftotext', '-enc', 'UTF-8', '-layout', str(pdf), '-'], capture_output=True,
                           check=True).stdout.decode('utf-8').split('\f')
    notes_pages = [p for p in pages if re.match(r'\s*Federal Constitution\s*\n\s*NOTES\s*\n', p)]
    entries: list[dict] = []
    raw = []
    for p in notes_pages:
        body = re.sub(r'^\s*Federal Constitution\s*\n\s*NOTES\s*\n', '', p)
        raw.append(body)
        for line in body.split('\n'):
            m = HEAD.match(line.strip()) if line and not line[0].isspace() else None
            if m:
                prov = m.group(1)
                if entries and m.group(3) and entries[-1]['provision'] == prov:
                    entries[-1]['_lines'].append(line.strip())
                    continue
                entries.append({'provision': prov, '_lines': [] if not m.group(3) else [line.strip()],
                                '_cont': bool(m.group(3))})
                continue
            if not entries:
                entries.append({'provision': '(before the first heading)', '_lines': []})
            entries[-1]['_lines'].append(line.rstrip())
    out = []
    for e in entries:
        ls = e['_lines']
        while ls and not ls[0].strip():
            ls.pop(0)
        while ls and not ls[-1].strip():
            ls.pop()
        ind = min((len(l) - len(l.lstrip()) for l in ls if l.strip()), default=0)
        text = '\n'.join(l[ind:] if l.strip() else '' for l in ls)
        text = re.sub(r'\n{3,}', '\n\n', text)
        out.append({'provision': e['provision'], 'note': text, 'source': PDF})
    strip = lambda s: re.sub(r'\s+', '', s)
    # an entry opened by a "—(cont.)" heading keeps that heading line in its note
    got = strip(''.join(('' if e.get('_cont') else e['provision']) + o['note'] for e, o in zip(entries, out)))
    want = strip(''.join(raw))
    print(f'{len(notes_pages)} NOTES pages, {len(out)} entries; chars {len(got)}/{len(want)} equal: {got == want}')
    if got != want:
        return 1
    c = ROOT / 'constitution'
    (c / 'notes.json').write_text(json.dumps({'status': [], 'notes': out, 'source_pdf_sha256': sha}, ensure_ascii=False,
                                             indent=2) + '\n', encoding='utf-8', newline='\n')
    readme = subprocess.run(['git', '-C', str(ROOT), 'show', 'HEAD:constitution/README.md'], capture_output=True,
                            check=True).stdout.decode('utf-8')
    if LINE not in readme:
        readme = readme.rstrip('\n') + '\n\n' + LINE + '\n'
    (c / 'README.md').write_text(readme, encoding='utf-8', newline='\n')
    if a.commit:
        env = dict(os.environ, GIT_AUTHOR_NAME='Lexifina', GIT_AUTHOR_EMAIL='malaysia-law@lexifina.com',
                   GIT_COMMITTER_NAME='Lexifina', GIT_COMMITTER_EMAIL='malaysia-law@lexifina.com')
        env.pop('GIT_AUTHOR_DATE', None)
        env.pop('GIT_COMMITTER_DATE', None)
        msg = ('constitution/notes.json: the reprint\'s amendment and source notes\n\n'
               'The notes printed on the NOTES pages of the Laws of Malaysia reprint of the Federal Constitution,\n'
               'one entry per provision heading, as the pages set them.\n\n'
               f'Source: {PAGE}\n'
               f'Source: {PDF}\n'
               'Kind: documentation\n')
        subprocess.run(['git', '-C', str(ROOT), 'add', '--sparse', '--', 'constitution/notes.json',
                        'constitution/README.md', 'tools/constitution/notes_lom.py'], check=True, env=env)
        subprocess.run(['git', '-C', str(ROOT), '-c', 'user.name=Lexifina', '-c', 'user.email=malaysia-law@lexifina.com',
                        'commit', '-q', '-F', '-'], input=msg.encode('utf-8'), check=True, env=env)
    return 0


if __name__ == '__main__':
    sys.exit(main())
