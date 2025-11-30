"""Plumbing commit helper: add files (dict path->bytes) on top of origin/main without a checkout."""
import subprocess, os, tempfile, re, hashlib, datetime

def git(repo, *a, env=None, inp=None):
    e = dict(os.environ); e.update(env or {})
    r = subprocess.run(['git', '-c', 'core.quotepath=off', '-C', repo, *a], input=inp, capture_output=True, env=e)
    if r.returncode: raise SystemExit('git %s failed: %s' % (a[:2], r.stderr.decode('utf8', 'replace')[:300]))
    return r.stdout

def commit_files(repo, files, msg, author, email, date_iso, slug, parent='origin/main'):
    idx = tempfile.mktemp(suffix='.idx')
    env = {'GIT_INDEX_FILE': idx}
    git(repo, 'read-tree', parent, env=env)
    for p, b in sorted(files.items()):
        sha = git(repo, 'hash-object', '-w', '--stdin', inp=b).decode().strip()
        git(repo, 'update-index', '--add', '--cacheinfo', '100644,%s,%s' % (sha, p), env=env)
    tree = git(repo, 'write-tree', env=env).decode().strip()
    os.remove(idx)
    pc = int(git(repo, 'log', '-1', '--format=%ct', parent).decode())
    now = max(int(datetime.datetime.now().timestamp()), pc)
    cenv = {'GIT_AUTHOR_NAME': author, 'GIT_AUTHOR_EMAIL': email, 'GIT_AUTHOR_DATE': date_iso,
            'GIT_COMMITTER_NAME': 'Lexifina', 'GIT_COMMITTER_EMAIL': '%s-law@lexifina.com' % slug,
            'GIT_COMMITTER_DATE': '%d +0000' % now}
    return git(repo, 'commit-tree', tree, '-p', git(repo, 'rev-parse', parent).decode().strip(), env=cenv, inp=msg.encode()).decode().strip()
import re, difflib
RAW_TEXT = ''
HDR = re.compile(r'^\s*(?:\[[^\]]+\]\s+)?(?:\d+\s+)?Perlembagaan Persekutuan(?:\s+\d+)?(?:\s+\[[^\]]+\])?\s*$')
_RAW = None
def fix_spaced(l):
    global _RAW
    toks = l.split()
    if len(toks) < 8 or sum(len(t) == 1 for t in toks) < 0.7 * len(toks): return l
    if _RAW is None:
        raw = RAW_TEXT
        idx = [i for i, c in enumerate(raw) if not c.isspace()]
        _RAW = (raw, idx, ''.join(raw[i] for i in idx))
    raw, idx, compact = _RAW
    key = ''.join(toks)
    p = compact.find(key)
    if p < 0: return l
    seg = raw[idx[p]: idx[p + len(key) - 1] + 1]
    return re.sub(r'\s+', ' ', seg)

def body_lines(layout_text, first_body_page=18):
    pages = layout_text.split('\f')
    out = []
    for i, p in enumerate(pages):
        if i < first_body_page: continue
        ls = p.split('\n')
        nz = [l for l in ls if l.strip()]
        if len(nz) > 1 and 'Perlembagaan Persekutuan' in nz[0] and nz[1].strip() == 'CATATAN': continue
        # drop header line(s): first non-empty line if it matches HDR
        k = next((j for j, l in enumerate(ls) if l.strip()), None)
        if k is not None and HDR.match(ls[k]): ls = ls[:k] + ls[k+1:]
        elif k is not None and re.match(r'^\s*\[(?:Jadual|Perkara)[^\]]*?\s+Perlembagaan Persekutuan\s+\d+\s*$', ls[k]):
            ls = ls[:k] + ls[k+1:]
            m = next((j for j in range(k, len(ls)) if ls[j].strip()), None)
            if m is not None and re.match(r'^\s*[A-Za-z ]+\]\s*$', ls[m]): ls = ls[:m] + ls[m+1:]
        elif k is not None and re.match(r'^\s*(?:\[[^\]]*\]\s+)?(?:\d+\s+)?Perlembagaan Persekutuan(?:\s+\d+)?\s+\[[^\]]*$', ls[k]):
            m = next((j for j in range(k + 1, len(ls)) if ls[j].strip()), None)
            ls = ls[:k] + ls[k+1:]
            if m is not None and re.match(r'^\s*[A-Za-z ]+\]\s*$', ls[m-1]): ls = ls[:m-1] + ls[m:]
        out += [fix_spaced(l.rstrip()) for l in ls] + ['']
    return out

def key(i):
    m = re.fullmatch(r'(\d+)([a-z]*)', i); return (int(m.group(1)), m.group(2))
art_pat = re.compile(r'^\s*\**(\d{1,3}[a-z]{0,2})\.\s')
L = []; starts = []; sched_start = 0
def init(body, eng_ids):
    """body: list of body lines; eng_ids: article ids (e.g. '15a') of the held English text, in order."""
    global L, starts, sched_start
    L = body
    end = next(i for i, l in enumerate(L) if i > 10000 and l.strip() == 'SENARAI PINDAAN')
    L[:] = L[:end]
    sched_start = next(i for i, l in enumerate(L) if i > 7000 and l.strip() == 'JADUAL')
    starts = []; pos = 0
    for want in eng_ids:
        found = None
        for i in range(pos, sched_start):
            m = art_pat.match(L[i])
            if m and m.group(1) == want:
                found = i; break
        if found is None:
            print('not found', want); continue
        starts.append((want, found)); pos = found + 1
    return starts
ROMAN = re.compile(r'^\s*Bahagian ([IVXL]+[a-z]?)\s*$')
BAB = re.compile(r'^\s*Bab (\d+)\s*[—-]+\s*(.*)$')
def is_caps(l):
    s = l.strip()
    letters = [c for c in s if c.isalpha()]
    return len(letters) >= 3 and all(c.isupper() for c in letters)
def blocks_above(idx):
    """list of (start,end) blocks of nonblank lines ending above idx, nearest first"""
    out = []; j = idx - 1
    while j >= 0:
        while j >= 0 and not L[j].strip(): j -= 1
        if j < 0: break
        e = j
        while j >= 0 and L[j].strip(): j -= 1
        out.append((j + 1, e))
        if len(out) > 6: break
    return out
def classify(lines):
    """split block lines into structural items and heading lines; returns (struct, heading_lines)"""
    struct = []; head = []; i = 0
    while i < len(lines):
        l = lines[i]
        if l.strip() == 'PERLEMBAGAAN PERSEKUTUAN':
            i += 1; continue
        if ROMAN.match(l) or is_caps(l):
            struct.append(l.strip()); i += 1; continue
        m = BAB.match(l)
        if m:
            t = l.strip(); i += 1
            while i < len(lines) and lines[i].strip() and (lines[i].strip()[0].islower() or lines[i].strip() == 'Sabah dan Sarawak'):
                t += ' ' + lines[i].strip(); i += 1
            struct.append(t); continue
        head = [x.strip() for x in lines[i:]]; break
    return struct, head
def article_head(start):
    bl = blocks_above(start)
    struct_all = []; heading = []; h_start = start
    contiguous = bool(L[start - 1].strip()) if start else False
    k = 0
    if bl:
        s, e = bl[0]
        lines = L[s:e + 1]
        struct, head = classify(lines)
        if contiguous:
            cut = max([i for i, x in enumerate(lines) if art_pat.match(x) or x.strip().endswith('(Dimansuhkan).')] + [-1])
            if cut >= 0:
                lines = lines[cut + 1:]; s = s + cut + 1
                struct, head = classify(lines)
                if not lines: contiguous = False
            heading = head; struct_all = struct[:]; h_start = s if lines else start
            k = 1
        else:
            ok = (head and len(head) <= 4 and (head[-1].endswith('dsb.') or not head[-1].endswith(('.', ';', ',', ':'))) and not re.match(r'^\(\d', head[0]) and not re.match(r'^\([a-z]{1,3}\)', head[0]))
            allstruct = (not head) and struct
            if ok or allstruct:
                heading = head if ok else []; struct_all = struct[:]; h_start = s; k = 1
    # climb structural-only blocks
    for s, e in bl[k:]:
        lines = L[s:e + 1]
        struct, head = classify(lines)
        if head or not struct: break
        # must be contiguous-ish: only if previous claimed block start - e <= 2
        if h_start - e > 2: break
        struct_all = struct + struct_all; h_start = s
    return heading, struct_all, h_start
ORD = ['Pertama','Kedua','Ketiga','Keempat','Kelima','Keenam','Ketujuh','Kelapan','Kesembilan','Kesepuluh','Kesebelas','Kedua Belas','Ketiga Belas']
ROMAN_N = {'I':1,'II':2,'III':3,'IV':4,'V':5,'VI':6,'VII':7,'VIII':8,'IX':9,'X':10,'XI':11,'XII':12,'XIII':13,'XIV':14,'XV':15}
CL = re.compile(r'^\s*\*{0,2}\(([0-9]+[a-z]{0,2}|[a-z]{1,3}|[ivx]+|[A-Z])\)|^\s*\*{0,2}\d{1,3}[a-z]{0,2}\.\s')
def reflow(lines):
    """lines -> list of paragraph strings"""
    paras = []; cur = None
    for l in lines:
        if not l.strip():
            cur = None; continue
        t = re.sub(r'\s+', ' ', l.replace('\t', ' ')).strip()
        foot = bool(re.match(r'^\*+(?![\d(*])', t))
        t = re.sub(r'\*+', '', t)
        if foot:
            paras.append(None); cur = True; continue
        if cur is not None and paras[-1] is None: continue
        if cur is not None and not re.match(r'^\(([0-9]+[a-z]{0,2}|[a-z]{1,3}|[ivx]+|[A-Z])\)\s', t) and not re.match(r'^\d{1,3}[a-z]{0,2}\.\s', t):
            if paras[-1].endswith('-') and t[:1].islower(): paras[-1] += t
            else: paras[-1] += ' ' + t
        else:
            paras.append(t); cur = True
    return [p for p in paras if p is not None]
def build():
    files = {}; parts = {}
    arts = []
    hs = {}
    for w, st in starts:
        h, s, hst = article_head(st)
        hs[w] = (h, s, hst)
    order = [w for w, _ in starts]; sd = dict(starts)
    # structure files
    part_no = None; ch_no = 0
    struct_files = {}
    for w in order:
        h, s, hst = hs[w]
        if not s: continue
        i = 0
        while i < len(s):
            x = s[i]
            m = ROMAN.match(x)
            if m:
                part_no = m.group(1); ch_no = 0
                lines = [x]; i += 1
                while i < len(s) and is_caps(s[i]): lines.append(s[i]); i += 1
                n = ROMAN_N.get(part_no.upper().rstrip('a').upper() if part_no[-1].islower() else part_no)
                suf = part_no[-1] if part_no[-1].islower() else ''
                struct_files['part-%02d%s.md' % (ROMAN_N[part_no.rstrip('a')], suf)] = '# %s\n%s\n' % (lines[0].strip(), ' '.join(lines[1:]))
                part_label = part_no; part_slug = 'part-%02d%s' % (ROMAN_N[part_no.rstrip('a')], suf)
                continue
            m = BAB.match(x)
            if m:
                ch_no = int(m.group(1))
                struct_files['%s-chapter-%02d.md' % (part_slug, ch_no)] = '# %s\n' % x
            i += 1
    # articles
    for k, w in enumerate(order):
        st = sd[w]
        end = hs[order[k + 1]][2] if k + 1 < len(order) else sched_start
        body = L[st:end]
        head = ' '.join(hs[w][0]).strip()
        paras = reflow(body)
        title = '# Perkara %s%s' % (w.upper(), '. ' + head if head else '')
        files['art-%03d%s.md' % (int(re.match(r'\d+', w).group()), re.sub(r'^\d+', '', w))] = title + '\n' + '\n'.join(paras) + '\n'
    # schedules
    sl = L[sched_start:]
    sch_pat = [re.compile(r'^\s*\**Jadual ' + o + r'\s*$') for o in ORD]
    pos = 0; idx = []
    for n, p in enumerate(sch_pat):
        j = next(j for j in range(pos, len(sl)) if p.match(sl[j]))
        idx.append(j); pos = j + 1
    for n, j in enumerate(idx):
        e = idx[n + 1] if n + 1 < len(idx) else len(sl)
        paras = reflow(sl[j + 1:e])
        files['sch-%02d.md' % (n + 1)] = '# Jadual %s\n' % ORD[n] + '\n'.join(paras) + '\n'
    files.update(struct_files)
    return files
def words(t): return re.findall(r'\w+', re.sub(r'([a-z,.;:)])([A-Z])', r'\1 \2', t))
def verify(files, raw_path, order):
    pages = raw_path.split('\f')
    keep = []
    for p in pages[18:]:
        nz = [l for l in p.split('\n') if l.strip()]
        if len(nz) > 1 and 'Perlembagaan Persekutuan' in nz[0] and nz[1].strip() == 'CATATAN': continue
        keep.append(p)
    W = words(' '.join(keep))
    pos = 0; ok = 0; bad = []
    for name in order:
        t = files[name]
        body = t.split('\n', 1)[1] if '\n' in t else ''
        A = words(body)
        if not A: ok += 1; continue
        # locate
        k = None
        head = A[1:7] if re.fullmatch(r'\d+[a-zA-Z]*', A[0]) else A[:6]
        for i in range(pos, len(W) - len(head)):
            if W[i:i + len(head)] == head: k = i; break
        if k is None: bad.append((name, 'start')); continue
        win = W[k - 1:k + len(A) * 3 + 400]
        sm = difflib.SequenceMatcher(None, win, A, autojunk=False)
        m = sum(b.size for b in sm.get_matching_blocks())
        if m != len(A):
            # fallback: whitespace-insensitive character comparison inside the window
            a = ''.join(A); w = ''.join(win)
            sm2 = difflib.SequenceMatcher(None, w, a, autojunk=False)
            m = len(A) if sum(b.size for b in sm2.get_matching_blocks()) == len(a) else m
        if m == len(A): ok += 1
        else: bad.append((name, m, len(A)))
        pos = k + 1
    return ok, bad

# ---------------------------------------------------------------- driver
import sys, os, subprocess, tempfile, hashlib, urllib.request, urllib.parse, ssl

BASE = 'constitution'
PDF_URL = ('https://lom.agc.gov.my/ilims/upload/portal/akta/outputaktap/1763521_BM/'
           + urllib.parse.quote('WJW250912 Cetakan naskhah 2025_PP.pdf'))
ACT_URL = ('https://lom.agc.gov.my/ilims/upload/portal/akta/outputaktap/2969198_BM/'
           + urllib.parse.quote('Akta A1767- AKTA PERLEMBAGAAN (PINDAAN) (NO.2) 2025.pdf'))

def fetch(url):
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    return urllib.request.urlopen(req, timeout=240, context=ctx).read()

def pdftotext(pdf_bytes, mode):
    d = tempfile.mkdtemp(); p = os.path.join(d, 'x.pdf'); open(p, 'wb').write(pdf_bytes)
    subprocess.run(['pdftotext', '-enc', 'UTF-8', '-' + mode, p, p + '.txt'], check=True)
    return open(p + '.txt', encoding='utf8').read()

def act_file(layout, raw):
    ls = layout.split('\n')
    k = next(i for i, l in enumerate(ls) if l.strip().startswith('DIPERBUAT'))
    body = []
    for l in ls[k:]:
        if re.match(r'^\s*\d*\s*Undang-Undang Malaysia\s+Akta A1767\s*$', l) or re.match(r'^\s*Perlembagaan \(Pindaan\)\s+\d*\s*$', l): continue
        body.append(l)
    paras = reflow(body)
    text = '# Akta A1767. Akta Perlembagaan (Pindaan) (No. 2) 2025\n' + 'Suatu Akta untuk meminda Perlembagaan Persekutuan.\n' + '\n'.join(paras) + '\n'
    A = words(text.split('\n', 2)[2]); W = words(raw)
    k2 = next(i for i in range(len(W)) if W[i:i + 5] == A[:5])
    sm = difflib.SequenceMatcher(None, W[k2:k2 + len(A) + 300], A, autojunk=False)
    ok = sum(b.size for b in sm.get_matching_blocks()) == len(A)
    return text, ok

README = """# Perlembagaan Persekutuan (bahasa Melayu)

Teks Bahasa Kebangsaan Perlembagaan Persekutuan, cetakan semula sebagaimana pada 30 November 2025; kali terakhir dipinda melalui Akta A1663 (berkuat kuasa 5 Oktober 2022). Diterbitkan oleh Pesuruhjaya Penyemak Undang-Undang, Malaysia, dengan terjemahan oleh Jabatan Peguam Negara; cetakan itu menyatakan bahawa teks ini terjemahan dan bukan perundangan sehingga ditetapkan sahih di bawah Perkara 160B.

Official Malay-language text (translation by the Attorney General's Chambers) of the Federal Constitution as at 30 November 2025; later amendments not reflected: Act A1767 (Arts. 56, 57, 65; in force 2026-10-01) is held as its own Malay text in `akta-a1767.md`, applied to the English text in the parent folder. Current text: `../` (English, with every dated version).

- Source: {url}
- Source SHA-256: {sha}
- Files and numbering as in the parent folder: `art-NNN.md` (one Perkara each, {nart} files), `sch-NN.md` (Jadual 1 to 13), `part-NN.md` and `part-NN-chapter-MM.md` (Bahagian and Bab headings). Perkara headings are the marginal headings of the printed text.
- Left out: the NOTES pages (CATATAN), page footnotes and their asterisk markers; the printed text itself says these are not part of the text.
- Differences from the English files: {diff}
- Act A1767 (Malay): {act_url} (SHA-256 {act_sha}); Royal Assent 9 July 2025, Gazette 18 July 2025.
"""

def main():
    repo = sys.argv[1]
    pdf = fetch(PDF_URL); sha = hashlib.sha256(pdf).hexdigest()
    layout = pdftotext(pdf, 'layout'); raw = pdftotext(pdf, 'raw')
    global RAW_TEXT
    RAW_TEXT = raw
    tree = git(repo, 'ls-tree', '--name-only', 'origin/main', BASE + '/').decode().split('\n')
    eng = [os.path.basename(x) for x in tree if x]
    eng_ids = sorted([re.sub(r'^0+', '', f[4:-3]) for f in eng if f.startswith('art-')], key=key)
    init(body_lines(layout), eng_ids)
    files = build()
    order = ['art-%03d%s.md' % (int(re.match(r'\d+', w).group()), re.sub(r'^\d+', '', w)) for w, _ in starts] + ['sch-%02d.md' % i for i in range(1, 14)]
    ok, bad = verify(files, raw, order)
    print('articles+schedules matching the source: %d/%d' % (ok, len(order)), bad)
    assert ok == len(order) == len(eng_ids) + 13
    eng_set = set(f for f in eng if f.startswith(('art-', 'sch-', 'part-')))
    mine = set(files)
    only_en = sorted(eng_set - mine); only_ms = sorted(mine - eng_set)
    print('only English:', only_en, 'only Malay:', only_ms)
    diff = 'none in articles and schedules (%d articles, 13 schedules)' % len(eng_ids)
    if only_ms or only_en: diff += '; files only in the Malay text: %s; only in the English: %s' % (', '.join(only_ms) or 'none', ', '.join(only_en) or 'none')
    # first commit
    out = {BASE + '/ms/' + k: v.encode('utf8') for k, v in files.items()}
    act_pdf = fetch(ACT_URL); act_sha = hashlib.sha256(act_pdf).hexdigest()
    atext, aok = act_file(pdftotext(act_pdf, 'layout'), pdftotext(act_pdf, 'raw'))
    print('Act A1767 text matches source:', aok); assert aok
    out[BASE + '/ms/README.md'] = README.format(url=PDF_URL, sha=sha, nart=len(eng_ids), diff=diff, act_url=ACT_URL, act_sha=act_sha).encode('utf8')
    out['tools/constitution/append_ms.py'] = open(__file__, 'rb').read()
    msg1 = ('FC (ms): Perlembagaan Persekutuan, cetakan semula sebagaimana pada 30 November 2025\n\n'
            'Teks Bahasa Kebangsaan (terjemahan oleh Jabatan Peguam Negara) of the Federal Constitution, reprint as at 2025-11-30, '
            'in constitution/ms/ beside the English text. Later amendments are not reflected in this reprint.\n\n'
            'Kind: translation-official\nIn-force: 2025-11-30\nSource: %s\nSource-sha256: %s\n' % (PDF_URL, sha))
    c1 = commit_files(repo, out, msg1, 'Pesuruhjaya Penyemak Undang-Undang', 'fc-cetakan-semula-2025-ms@agc.gov.my.invalid', '2025-11-30T12:00:00+0800', 'malaysia')
    msg2 = ('FC (ms): Akta A1767 Akta Perlembagaan (Pindaan) (No. 2) 2025, Perkara 56, 57, 65\n\n'
            'Malay text of the Act, as filed beside the Malay reprint. In force from 2026-10-01, the commencement recorded for the English text of the Act in this repository. '
            'Royal Assent 2025-07-09, Gazette 2025-07-18.\n\n'
            'Kind: amendment\nIn-force: 2026-10-01\nLaw: Act A1767\nEnacted: 2025-07-09\nPublished: 2025-07-18\nAffecting: FC Art. 56, Art. 57, Art. 65\nSource: %s\nSource-sha256: %s\n' % (ACT_URL, act_sha))
    c2 = commit_files(repo, {BASE + '/ms/akta-a1767.md': atext.encode('utf8')}, msg2, 'Akta A1767', 'act-a1767-ms@agc.gov.my.invalid', '2026-10-01T12:00:00+0800', 'malaysia', parent=c1)
    print(c1, c2)
    if '--push' in sys.argv:
        print(git(repo, 'push', 'origin', '%s:refs/heads/main' % c2).decode())

if __name__ == '__main__':
    main()
