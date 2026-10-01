"""Applies the Constitution (Amendment) (No. 2) Act 2025 [Act A1767] to the Federal Constitution in the malaysia-law
repository (append-only: one new commit on main).

    python -X utf8 append.py --repo DIR [--src DIR] [--offline] [--dry-run]

Act A1767 (enacted 2025-07-09, published 2025-07-18, in force 2026-10-01, the commencement the Laws of Malaysia portal
lists for it) goes with the Parliamentary Services Act 2025. It is already filed as enacted in
acts/2025/a1767-constitution-amendment-no-2/ (the PDF's text layer); this script applies its sections 2 to 4 to
constitution/art-056.md, art-057.md and art-065.md:

- Art. 56 and Art. 57: "or Clause (5A)" after "Clause (5)" in Clause (2) (Art. 57: its paragraph (bb)) and in
  Clause (6); a new Clause (5A) after Clause (5) (members of the Parliamentary Service Council may be President,
  Deputy President, Speaker or Deputy Speaker if unpaid).
- Art. 65: Clause (2) replaced (Clerks hold office until their terms expire, their appointment is revoked or they
  resign); new Clauses (2A) and (2B).

Section 5 (the serving Clerks) is a saving provision of the Act and is not part of the Constitution. Clause numbers
are set as the Laws of Malaysia reprint sets them, "(5A)"; the Act prints them in small capitals, which its text
layer reads as "(5a)". Every edit is checked to hit exactly one place. The Act's PDF is fetched (or read from --src)
and its sha256 compared with the one recorded when the Act was filed.

The commit is dated noon Asia/Kuala_Lumpur on the in-force day; the committer is Lexifina, dated now.
"""
import argparse
import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

PDF = ('https://lom.agc.gov.my/ilims/upload/portal/akta/outputaktap/2969198_BI/'
       'Act%20A1767-%20CONSTITUTION%20(AMENDMENT)%20(NO.2)%20ACT%202025.pdf')
PDF_SHA = '3105615a3343d9fb23ad6ae5091a246dc9e0dbdfdb60bb9aa6931479592c430f'
ACT = 'acts/2025/a1767-constitution-amendment-no-2'
DAY = '2026-10-01'
AUTHOR = ('Act A1767', 'act-a1767@agc.gov.my.invalid')
CLAUSE = re.compile(r'^(\d+\. )?\((\d+[A-Z]?)\) ')


def git(repo: Path, *args: str) -> str:
    return subprocess.run(['git', *args], cwd=repo, capture_output=True, text=True, encoding='utf-8', check=True).stdout


def caps(s: str) -> str:
    return re.sub(r'\((\d+)([a-z])\)', lambda m: f'({m.group(1)}{m.group(2).upper()})', s)


def quoted(section: str) -> list[str]:
    """The clauses a section inserts, as one line each, without the quotation marks."""
    return [caps(re.sub(r'\s+', ' ', c).strip()) for q in re.findall(r'“(\(\d+[a-z]?\) .+?)”', section, re.S)
            for c in re.split(r'\n\s*\n', q) if c.strip()]


def blocks(lines: list[str]) -> dict[str, tuple[int, int]]:
    """{clause number: (first line, line after the last)} for an article's lines (line 0 is the heading)."""
    starts = [(i, CLAUSE.match(x).group(2)) for i, x in enumerate(lines) if CLAUSE.match(x)]
    return {n: (i, starts[k + 1][0] if k + 1 < len(starts) else len(lines)) for k, (i, n) in enumerate(starts)}


def once(lines: list[str], clause: str, old: str, new: str, within: str = ''):
    a, b = blocks(lines)[clause]
    hits = [i for i in range(a, b) if old in lines[i] and within in lines[i]]
    assert len(hits) == 1 and lines[hits[0]].count(old) == 1, (clause, old, hits)
    lines[hits[0]] = lines[hits[0]].replace(old, new)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True, type=Path)
    ap.add_argument('--src', type=Path)
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    repo = a.repo.resolve()
    src = (a.src or repo.parent / 'src').resolve()
    pdf = src / 'A1767.pdf'
    if not pdf.exists() and not a.offline:
        src.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(PDF, headers={'User-Agent': 'Mozilla/5.0'})
        pdf.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    if pdf.exists():
        assert hashlib.sha256(pdf.read_bytes()).hexdigest() == PDF_SHA, 'the Act PDF changed'
    s = {n: git(repo, 'show', f'HEAD:{ACT}/s-00{n}.md') for n in (2, 3, 4)}

    def load(n):
        return (repo / f'constitution/art-{n:03d}.md').read_text(encoding='utf-8').rstrip('\n').split('\n')

    # Section 2: Article 56.  Section 3: Article 57.
    for art, sec, extra in ((56, 2, ''), (57, 3, '(bb)')):
        new = quoted(s[sec])
        assert len(new) == 1 and new[0].startswith('(5A) '), new
        assert s[sec].count('by inserting after the words “Clause (5)” the words “or Clause (5a)”') == 2
        lines = load(art)
        once(lines, '2', 'Clause (5)', 'Clause (5) or Clause (5A)', extra)
        once(lines, '6', 'Clause (5)', 'Clause (5) or Clause (5A)')
        end = blocks(lines)['5'][1]
        lines[end:end] = new
        (repo / f'constitution/art-{art:03d}.md').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')

    # Section 4: Article 65.
    new = quoted(s[4])
    assert [q.split(' ', 1)[0] for q in new] == ['(2)', '(2A)', '(2B)'], new
    lines = load(65)
    a2, b2 = blocks(lines)['2']
    assert b2 - a2 == 1 and 'general public service' in lines[a2]
    lines[a2:b2] = new
    (repo / 'constitution/art-065.md').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')

    readme = (repo / 'constitution/README.md').read_text(encoding='utf-8')
    readme, k = re.subn(r'(\d+) versions, from 2020-10-15 \(latest in force: [\d-]+\)',
                        lambda m: f'{int(m.group(1)) + 1} versions, from 2020-10-15 (latest in force: {DAY})', readme, count=1)
    assert k == 1
    for art in (56, 57, 65):
        row = f'| Art. {art} | [art-{art:03d}.md](art-{art:03d}.md) | 0 |  |'
        assert row in readme, row
        readme = readme.replace(row, f'| Art. {art} | [art-{art:03d}.md](art-{art:03d}.md) | 1 | {DAY} |')
    readme = readme.rstrip('\n') + (f'\n\nArt. 56, 57 and 65 as amended by the Constitution (Amendment) (No. 2) Act 2025 [Act A1767], '
                                    f'in force {DAY}: official text from the Laws of Malaysia portal (<{PDF}>, sha256 {PDF_SHA}).\n')
    (repo / 'constitution/README.md').write_text(readme, encoding='utf-8', newline='\n')

    msg = f'''FC: Art. 56, Art. 57, Art. 65 (Act A1767)

Constitution (Amendment) (No. 2) Act 2025 [Act A1767], sections 2 to 4, applied to the Federal
Constitution. Members of the Parliamentary Service Council may be President or Deputy President of the
Senate and Speaker or Deputy Speaker if unpaid (new Clause (5A) of Art. 56 and 57); the Clerks of both
Houses are no longer appointed from the general public service and hold office on terms of appointment
(Art. 65(2), new (2A) and (2B)). Section 5 (the serving Clerks) is a saving provision of the Act.

Official text of the Act from the Laws of Malaysia portal, as filed in {ACT}/.
In force from {DAY}: the commencement the portal lists for it.

Kind: constitution
In-force: {DAY}
Law: Act A1767
Enacted: 2025-07-09
Published: 2025-07-18
Affecting: FC Art. 56, Art. 57, Art. 65
Source: {PDF}
Source-sha256: {PDF_SHA}
'''
    paths = ['constitution/art-056.md', 'constitution/art-057.md', 'constitution/art-065.md', 'constitution/README.md',
             'tools/constitution/append.py']
    me, tool = Path(__file__).resolve(), repo / 'tools/constitution/append.py'
    if me != tool:
        tool.parent.mkdir(parents=True, exist_ok=True)
        tool.write_bytes(me.read_bytes())
    if a.dry_run:
        print(msg)
        return
    git(repo, 'add', '--', *paths)
    env = {**os.environ, 'GIT_AUTHOR_NAME': AUTHOR[0], 'GIT_AUTHOR_EMAIL': AUTHOR[1],
           'GIT_AUTHOR_DATE': f'{DAY}T12:00:00+0800', 'GIT_COMMITTER_NAME': 'Lexifina',
           'GIT_COMMITTER_EMAIL': 'malaysia-law@lexifina.com',
           'GIT_COMMITTER_DATE': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+0000')}
    subprocess.run(['git', '-c', 'user.name=Lexifina', '-c', 'user.email=malaysia-law@lexifina.com', 'commit', '-q',
                    '-F', '-'], cwd=repo, input=msg, text=True, encoding='utf-8', env=env, check=True)


if __name__ == '__main__':
    main()
