"""AsrNaam English name page rebuild (approved by Usman on 11 Dec 2026).

What it changes on every English name page (names/<slug>/index.html that carries a meaning-dict field):
  1. <title>, og/twitter titles: no "Lucky Number"; "in Urdu" only when the page has an Urdu meaning;
     the head phrase of the page's own meaning goes in the title.
  2. Meta, og and twitter descriptions: written from the page's own fields, meaning stated once.
  3. Meaning stated once: the hero line shows only the head phrase; the Islamic answer no longer repeats
     the meaning; the explanation section no longer opens by repeating it; a Source row names its basis.
  4. FAQ: the stock 5 to 8 questions are replaced by 3 questions answered from this name's own facts,
     in the visible list and in the FAQPage JSON-LD (they match word for word).
  5. The stock "Used across Pakistan, the Arab world, Turkey, Malaysia..." claim goes (it lived in the FAQ).
  6. Letter reading: the stock "Synthesis" section and the stock one-line letter callout are removed;
     the letter section is labelled as an Ilm ul Huroof interpretation.
  7. Structured data: Person becomes DefinedTerm; Article description and dateModified are updated.
  8. Stock filler sentences that are identical on hundreds of pages are removed (lists and links stay).
The byline is left alone until Usman gives an editor's name. The <head> links, CSS, scripts, ads,
colour theme and layout stay as they are.

usage (from the repo root):
  python3 redesign/rebuild_en.py slug [slug ...]       report only
  python3 redesign/rebuild_en.py --all --write          rewrite every English name page
This folder is excluded from publishing (.assetsignore)."""
import re, sys, os, json, html as H

TODAY_ISO = '2026-12-11'
TODAY_LONG = '11 December 2026'
IDX = {x['s']: x for x in json.load(open('names/names-index.json', encoding='utf8'))}


class Skip(Exception):
    pass


def tx(x):
    """visible text of an HTML fragment"""
    x = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', x, flags=re.S)
    t = re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()
    return re.sub(r'\s+([,.;:)])', r'\1', re.sub(r'\(\s+', '(', t))


def esc(t):
    return H.escape(t, quote=False)


def attr(t):
    return H.escape(t, quote=True)


def div_end(s, i, tag='div'):
    depth = 0
    for m in re.finditer(r'<%s\b|</%s>' % (tag, tag), s[i:]):
        depth += 1 if not m.group(0).startswith('</') else -1
        if depth == 0:
            return i + m.end()
    raise Skip('unbalanced ' + tag)


def field(s, name):
    m = re.search(r'data-asr-field="%s">(.*?)</dd>' % name, s, re.S)
    return tx(m.group(1)) if m else ''


def head_phrase(m):
    """the head phrase of a meaning: up to the first bracket, semicolon, 'from', or sentence end; <= 48 chars"""
    t = m.strip().rstrip('.')
    t = re.split(r' \(|;| from the | from | of the root |\. |: | - | – ', t)[0].strip().rstrip(',.')
    if len(t) > 48:
        parts = t.split(', ')
        out = parts[0]
        for p in parts[1:]:
            if len(out) + 2 + len(p) > 48:
                break
            out += ', ' + p
        t = out
    if len(t) > 48:
        w = t[:48].rsplit(' ', 1)[0]
        t = w.rstrip(',;:')
    return t[:1].upper() + t[1:]


def jsonld_replace(s, pred, new_obj_fn):
    """replace each JSON-LD script whose body satisfies pred(body) with new_obj_fn(body) (str) or drop if None"""
    out, pos, n = [], 0, 0
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        if pred(m.group(1)):
            new = new_obj_fn(m.group(1))
            out.append(s[pos:m.start()])
            if new is not None:
                out.append('<script type="application/ld+json">' + new + '</script>')
            pos = m.end()
            n += 1
    out.append(s[pos:])
    return ''.join(out), n


def set_meta(s, key, val, prop=False):
    a = 'property' if prop else 'name'
    pat = r'(<meta %s="%s" content=")[^"]*(")' % (a, re.escape(key))
    return re.sub(pat, lambda m: m.group(1) + attr(val) + m.group(2), s, count=1)


ORIGIN_OK = re.compile(r'^(Arabic|Persian|Turkish|Urdu|Hebrew|Sanskrit|Kurdish|Berber|Swahili|Pashto|Punjabi|Bengali|Malay|Indonesian|Somali|Hausa|Aramaic|Greek|Latin|Turkic|Mongolian|Indian|Pakistani)$')
GENDER = {'Boy': 'boy', 'Girl': 'girl', 'Unisex': 'unisex', 'Boy and girl': 'unisex'}
STOCK_SENTENCES = [
    # identical on hundreds of pages; the lists and links next to them stay
    r'<p class="spellings-intro">.*?</p>',
    r'<p class="spellings-hook">.*?</p>',
    r'<p class="related-intro">.*?</p>',
    r'<p class="lc-intro"[^>]*>.*?</p>',
    r'<p style="font-size:\.88rem;color:var\(--text-secondary,#6B6B6B\);margin-top:1\.1rem;font-style:italic;">(?:Tap a name|Computed from).*?</p>',
    r'<!-- OBS-CALLOUT:START -->.*?<!-- OBS-CALLOUT:END -->',
    r'<!-- WEAPON 2:[^>]*-->',
    r'<!-- WEAPON 3:[^>]*-->',
]


SENT_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z<"\u2018\u201c(])')
P_RE = re.compile(r'<p(?: [^>]*)?>(.*?)</p>', re.S)
PROSE_CLASSES = {'spellings-intro', 'spellings-hook', 'related-intro', 'lc-intro', 'lede'}
SKIP_P = ('asr-frame', 'asr-byline', 'faq-door', 'asr-answer-islamic')
STOCK = set()      # normalized sentences that sit on more than STOCK_PAGES name pages
STOCK_PAGES = 100


def balanced(h):
    for t in ('em', 'strong', 'a', 'span', 'b', 'i'):
        if len(re.findall(r'<%s\b' % t, h)) != len(re.findall(r'</%s>' % t, h)):
            return False
    return True


def norm_sent(h, name):
    t = tx(h)
    return re.sub(re.escape(name), 'X', t, flags=re.I).lower() if name else t.lower()


def page_name(slug, s):
    m = re.search(r'<span class="rom">(.*?)</span>', s)
    return tx(m.group(1)) if m else IDX.get(slug, {}).get('n') or slug.replace('-', ' ').title()


def main_paras(s):
    """(start, end, inner) of each content paragraph inside <main>, outside the FAQ"""
    a, b = s.find('<main'), s.find('</main>')
    f = s.find('<div class="faq-list', a)
    t0, t1 = s.find('<!-- TRUST:START -->'), s.find('<!-- TRUST:END -->')
    for m in P_RE.finditer(s, a, b):
        tag = s[m.start():s.find('>', m.start()) + 1]
        cm = re.search(r'class="([^"]*)"', tag)
        if cm and cm.group(1) not in PROSE_CLASSES:
            continue      # kickers, labels, language links, the hero, the Islamic answer: page furniture, kept as is
        if any(k in tag for k in SKIP_P) or (f >= 0 and m.start() > f and m.start() < div_end(s, f)):
            continue
        if t0 >= 0 and t0 < m.start() < t1:
            continue      # the reading note and byline
        yield m.start(1), m.end(1), m.group(1)


def collect_stock(slugs):
    from collections import Counter
    df = Counter()
    for slug in slugs:
        s = open('names/%s/index.html' % slug, encoding='utf8').read()
        if 'data-asr-field="meaning-dict"' not in s:
            continue
        name = page_name(slug, s)
        seen = set()
        for _, _, inner in main_paras(s):
            for chunk in SENT_SPLIT.split(inner):
                k = norm_sent(chunk, name)
                if len(k.split()) >= 5:
                    seen.add(k)
        df.update(seen)
    STOCK.update(k for k, n in df.items() if n > STOCK_PAGES)


def strip_stock(s, name):
    """remove stock sentences from content paragraphs; drop paragraphs left empty"""
    out, pos = [], 0
    for a, b, inner in list(main_paras(s)):
        chunks = SENT_SPLIT.split(inner)
        keep = [c for c in chunks if not (norm_sent(c, name) in STOCK and balanced(c))]
        if len(keep) == len(chunks):
            continue
        out.append(s[pos:a])
        out.append(' '.join(keep))
        pos = b
    out.append(s[pos:])
    s = ''.join(out)
    return re.sub(r'<p(?: [^>]*)?>\s*</p>', '', s)


def build(slug, s):
    if 'data-asr-field="meaning-dict"' not in s:
        raise Skip('not a name page')
    if 'data-rebuild="2026-12"' in s:
        raise Skip('already rebuilt')
    rec = IDX.get(slug, {})
    name = page_name(slug, s)
    s = strip_stock(s, name)
    m = re.search(r'class="asr-answer-script"><span lang="ar" dir="rtl">(.*?)</span>', s) or \
        re.search(r'class="asr-name-hero-arabic"[^>]*>(.*?)</div>', s)
    ar = tx(m.group(1)) if m else rec.get('a', '')
    meaning = field(s, 'meaning-dict').rstrip()
    origin = field(s, 'origin')
    gender = field(s, 'gender')
    urdu = field(s, 'urdu')
    urdu_m = field(s, 'urdu-meaning')
    pron = field(s, 'pronunciation')
    m = re.search(r'<dt>Arabic root</dt><dd[^>]*>(.*?)</dd>', s)
    root = tx(m.group(1)) if m else ''
    mr = re.search(r'<!-- MEAN-ROOT:START -->(.*?)<!-- MEAN-ROOT:END -->', s, re.S)
    root_html = mr.group(1) if mr else ''
    if not root:
        m = re.search(r'<strong>([؀-ۿ](?:[-‑ ][؀-ۿ]){1,4})</strong>', root_html)
        root = m.group(1) if m else ''
    root_txt = tx(re.sub(r'^\s*<div class="prose"><p><strong>[^<]*</strong>\.?', '', root_html))
    root_txt = root_txt.lstrip(',.;: ').strip()
    foreign = re.search(r'\b(Hebrew|Persian|Turkish|Greek|Aramaic|Syriac|Sanskrit|Latin|English|non-Arabic)\b', root_txt)
    not_est = 'not established' in meaning.lower()
    if foreign and origin == 'Arabic':
        origin = ''
    head = head_phrase(meaning) if meaning else name
    fw = head.split(' ', 1)[0]
    head_lc = (fw.lower() + head[len(fw):]) if fw in ('The', 'A', 'An', 'One', 'He', 'She', 'Of', 'Who', 'Light', 'Gift') else head
    gw = GENDER.get(gender, '')
    origin_word = origin if ORIGIN_OK.match(origin or '') else ''

    # verses the page itself already cites (Quran section, explanation, root)
    body = s[s.find('<main'):s.find('</main>')]
    cited = []
    for blk in re.findall(r'<!-- (?:QURANIC|MEAN-DICT|MEAN-ROOT):START -->(.*?)<!-- (?:QURANIC|MEAN-DICT|MEAN-ROOT):END -->', body, re.S):
        for v in re.findall(r'\b(\d{1,3}):(\d{1,3})\b', tx(blk)):
            if 1 <= int(v[0]) <= 114:
                k = '%s:%s' % v
                if k not in cited:
                    cited.append(k)
    has_src_note = 'asr-source-line' in s or 'asr-facts-sources' in s

    # ---------- source line ----------
    if has_src_note:
        source = 'The sources named in the note on this page'
    elif root and cited:
        source = 'Arabic root %s; Quran %s' % (root, ', '.join(cited[:2]))
    elif root:
        source = 'Arabic root %s' % root
    elif cited:
        source = 'Quran %s' % ', '.join(cited[:2])
    elif foreign:
        source = '%s etymology, given under the origin below' % foreign.group(1).replace('non-Arabic', 'Non-Arabic')
    else:
        source = 'Usage in %s naming; no classical Arabic root is recorded' % (origin_word or 'Muslim')

    # ---------- title ----------
    in_urdu = ' in Urdu' if urdu_m else ''
    arp = ' (%s)' % ar if ar else ''
    if not_est:
        title = '%s Name%s: Origin, Urdu Spelling & Pronunciation' % (name, arp)
    else:
        title = '%s Name Meaning%s%s: %s' % (name, in_urdu, arp, head)
        if len(title) > 72:
            title = '%s Name Meaning%s: %s' % (name, arp, head)
        if len(title) > 72:
            title = '%s Name Meaning%s%s: %s Name' % (name, in_urdu, arp, (gw or 'Muslim').title())

    # ---------- description ----------
    if not_est:
        desc = '%s%s: no established meaning or origin in the sources checked. Urdu spelling, pronunciation and the Ilm ul Huroof letter reading.' % (name, arp)
    else:
        kind = ' '.join(x for x in (origin_word, gw) if x)
        lead = '%s%s is %s %s name. Meaning: %s.' % (name, arp, 'an' if kind[:1].lower() in 'aeiou' else 'a', kind, head) if kind \
            else '%s%s means %s.' % (name, arp, head_lc)
        tail_opts = []
        if root:
            tail_opts.append(' Arabic root %s.' % root)
        tail_opts.append(' Urdu spelling, pronunciation and the letter reading.' if urdu else ' Pronunciation and the letter reading.')
        desc = lead
        for t in tail_opts:
            if len(desc) + len(t) <= 160:
                desc += t
    desc = re.sub(r'\s+', ' ', desc).strip()

    # ---------- head ----------
    s = re.sub(r'<title>.*?</title>', '<title>' + esc(title) + '</title>', s, count=1, flags=re.S)
    s = set_meta(s, 'description', desc)
    for k in ('og:title', 'og:image:alt'):
        s = set_meta(s, k, title, prop=True)
    s = set_meta(s, 'og:description', desc, prop=True)
    s = set_meta(s, 'twitter:title', title)
    s = set_meta(s, 'twitter:description', desc)
    s = set_meta(s, 'article:modified_time', TODAY_ISO, prop=True)

    # ---------- hero line: head phrase only ----------
    s = re.sub(r'(<(p|div) class="asr-name-hero-sub">).*?(</\2>)',
               lambda m: m.group(1) + esc(head + ('.' if not head.endswith(('.', '?', '!')) else '')) + m.group(3), s, count=1, flags=re.S)

    # ---------- Source row after Meaning ----------
    if 'data-asr-field="source"' not in s:
        s = re.sub(r'(<div class="r[^"]*"><dt>Meaning</dt><dd data-asr-field="meaning-dict">.*?</dd></div>)',
                   lambda m: m.group(1) + '<div class="r' + (' np-card' if 'np-card' in m.group(1) else '') +
                   '"><dt>Source</dt><dd data-asr-field="source">' + esc(source) + '</dd></div>', s, count=1, flags=re.S)

    # ---------- Islamic answer: drop sentences that repeat the meaning ----------
    def islamic(mo):
        inner = mo.group(2)
        k = inner.find('</strong>')
        lead, rest = (inner[:k + 9], inner[k + 9:]) if k >= 0 else ('', inner)
        if not re.match(r"\s*On the site's editorial reading, yes", rest):
            # a page with its own wording (an unestablished name, a facts page): only drop sentences repeating the meaning
            tok = '\x00M\x00'
            for v in sorted({meaning, meaning.rstrip('.'), esc(meaning), esc(meaning.rstrip('.'))}, key=len, reverse=True):
                if len(v) >= 6:
                    rest = rest.replace(v, tok)
            sents = re.split(r'(?<=[.!?])\s+', rest.strip())
            keep = [x for x in sents if tok not in x and 'claim nothing that belongs to God alone, and this name meets both' not in x]
            return mo.group(1) + lead + ' ' + ' '.join(keep) + '</p>'
        if root:
            basis = '%s is built on the Arabic root %s, is in established Muslim use' % (name, root)
        elif foreign:
            basis = '%s comes from %s, is in established Muslim use' % (name, foreign.group(1).replace('non-Arabic', 'a non-Arabic language'))
        elif origin_word:
            basis = '%s is %s in origin, is in established Muslim use' % (name, origin_word)
        else:
            basis = '%s is in established Muslim use' % name
        return (mo.group(1) + lead + " Yes, in the site's editorial view (not a religious ruling): " + esc(basis) +
                ' and claims nothing that belongs to God alone.</p>')
    s = re.sub(r'(<p class="asr-answer-islamic">)(.*?)</p>', islamic, s, count=1, flags=re.S)

    # ---------- explanation section: do not open by repeating the meaning ----------
    def dict_fix(mo):
        blk = mo.group(1)
        pm = re.search(r'<p>(.*?)</p>', blk, re.S)
        if not pm:
            return mo.group(0)
        p = pm.group(1)
        for v in (meaning, esc(meaning), meaning.rstrip('.'), esc(meaning.rstrip('.'))):
            if v and p.startswith(v):
                rest = p[len(v):].lstrip('.').lstrip()
                if rest:
                    blk = blk[:pm.start()] + '<p>' + rest + '</p>' + blk[pm.end():]
                else:
                    blk = blk[:pm.start()] + blk[pm.end():]
                break
        return '<!-- MEAN-DICT:START -->' + blk + '<!-- MEAN-DICT:END -->'
    s = re.sub(r'<!-- MEAN-DICT:START -->(.*?)<!-- MEAN-DICT:END -->', dict_fix, s, count=1, flags=re.S)
    md = re.search(r'<!-- MEAN-DICT:START -->(.*?)<!-- MEAN-DICT:END -->', s, re.S)
    if md and not tx(md.group(1)):
        # nothing left to explain: drop the whole explanation section and its divider
        s = re.sub(r'(<div class="asr-v2-divider" aria-hidden="true"></div>)?<section class="asr-v2 asr-v2-dict">.*?</section>', '', s, count=1, flags=re.S)

    # ---------- letter reading: drop stock synthesis, label as interpretation ----------
    s = re.sub(r'(?:<div class="asr-v2-divider" aria-hidden="true"></div>\s*)?<section class="asr-v2 asr-v2-synthesis">.*?</section>', '', s, count=1, flags=re.S)
    i = s.find('<div class="np-portrait">')
    if i >= 0:
        s = s[:i] + s[div_end(s, i):]
    s = re.sub(r'<!-- MEAN-SYNTHESIS:START -->.*?<!-- MEAN-SYNTHESIS:END -->', '', s, flags=re.S)
    s = s.replace('<p class="asr-v2-kicker">Section 2 · Ilm ul Huroof</p>', '<p class="asr-v2-kicker">Section 2 · Ilm ul Huroof interpretation</p>', 1)
    s = re.sub(r'(<p class="rd-kicker">01 · Ilm ul Huroof)(</p>)', r'\1 interpretation\2', s, count=1)
    frame = ('<p class="asr-frame"><em>An interpretation from the Ilm ul Huroof tradition, offered for reflection. '
             'It is not the dictionary meaning and not a statement of fact.</em></p>')
    s = s.replace('<!-- MEAN-IUH:START --><div class="prose">', '<!-- MEAN-IUH:START --><div class="prose">' + frame, 1)

    # renumber "Section N ·" kickers inside the layout
    n = [0]

    def renum(mo):
        n[0] += 1
        return '<p class="asr-v2-kicker">Section %d · ' % n[0]
    s = re.sub(r'<p class="asr-v2-kicker">Section \d+ · ', renum, s)

    # ---------- Urdu lead-in that showed the English meaning twice (12 pages) ----------
    if urdu_m and 'class="urdu-lead-in"' in s:
        s = re.sub(r'<p class="urdu-meaning-line"([^>]*?) lang="en" dir="ltr">(<strong>.*?</strong>).*?</p>',
                   lambda m: '<p class="urdu-meaning-line"' + m.group(1) + ' lang="ur" dir="rtl"><strong>' +
                   esc((urdu or ar) + ' کا مطلب:') + '</strong> ' + esc(urdu_m) + '</p>', s, count=1, flags=re.S)
        s = re.sub(r'\s*<p class="urdu-translit-back"[^>]*>.*?</p>', '', s, count=1, flags=re.S)

    # ---------- any other paragraph that restates the meaning ----------
    ms = sorted({meaning, meaning.rstrip('.'), esc(meaning), esc(meaning.rstrip('.'))}, key=len, reverse=True)
    ms = [v for v in ms if len(v) >= 12]

    def unrepeat(inner):
        for v in ms:
            if v not in inner:
                continue
            # "<strong>Aban</strong> (أبان) means: M; an old Arabic name ..." -> "... (أبان) is an old Arabic name ..."
            inner = re.sub(r'\s*means:?\s*' + re.escape(v) + r'\s*[;,]\s*(?=(?:an?|the)\b)', ' is ', inner)
            if v not in inner:
                return inner
            chunks = SENT_SPLIT.split(inner)
            keep = [c for c in chunks if not (v in c and balanced(c))]
            return ' '.join(keep)
        return inner
    out, pos = [], 0
    for a, b, inner in list(main_paras(s)):
        if 'asr-answer-islamic' in s[max(0, a - 40):a]:
            continue
        new = unrepeat(inner)
        if new != inner:
            out.append(s[pos:a]); out.append(new); pos = b
    out.append(s[pos:])
    s = ''.join(out)
    s = re.sub(r'<p(?: [^>]*)?>\s*</p>', '', s)
    s = re.sub(r'<div class="section-label"><span>Meaning</span></div>\s*<div class="prose">\s*</div>', '', s)

    # ---------- stock filler ----------
    for pat in STOCK_SENTENCES:
        s = re.sub(pat, '', s, flags=re.S)

    # ---------- 3 FAQs from this name's own facts ----------
    faqs = []
    quran_ans = ''
    qm = re.search(r'<summary>Is [^<]{1,80} mentioned in the Quran\?</summary>\s*<div class="faq-a">(.*?)(?:<p class="faq-door">.*?</p>\s*)?</div></details>', s, re.S)
    if qm:
        quran_ans = tx(re.sub(r'<p class="faq-door">.*?</p>', '', qm.group(1), flags=re.S))
    # 1. where it comes from
    parts = []
    if origin and not origin.lower().startswith('uncertain') and not (foreign and origin == 'Arabic'):
        parts.append('%s is %s in origin.' % (name, origin))
    elif origin and not (foreign and origin == 'Arabic'):
        parts.append('The origin of %s is %s.' % (name, origin[0].lower() + origin[1:]))
    mr0 = meaning.rstrip('.')
    if len(mr0) >= 12 and mr0 in root_txt:
        root_txt = ' '.join(x for x in re.split(r'(?<=[.!?])\s+', root_txt) if mr0 not in x)
    if root_txt.startswith('From '):
        root_txt = 'It comes f' + root_txt[1:]
    if root_txt:
        parts.append(('Its root is %s. ' % root if root and root not in root_txt else '') + root_txt)
    elif root:
        parts.append('It comes from the Arabic root %s.' % root)
    if parts:
        faqs.append(('Where does the name %s come from?' % name, ' '.join(parts)))
    # 2. Quran
    # only a specific yes with a verse is kept: the stock "the exact form does not appear" answer was not checked
    # against the text and is wrong for some names (Aabid is at 109:4, Aariz at 46:24)
    if quran_ans.startswith('Yes') and re.search(r'\b\d{1,3}:\d{1,3}\b', quran_ans):
        faqs.append(('Is %s mentioned in the Quran?' % name, quran_ans))
    # 3. Urdu writing and pronunciation
    up = []
    if urdu:
        up.append('In Urdu it is written %s.' % urdu)
    if pron:
        up.append('It is pronounced %s.' % pron)
    if up:
        faqs.append(('How is %s written and pronounced in Urdu?' % name if urdu else 'How do you pronounce %s?' % name, ' '.join(up)))
    # 4. gender and other spellings
    variants = []
    for c in re.findall(r'<span class="spelling-chip">(.*?)</span>', s):
        c = tx(c)
        if c and c.lower() != name.lower() and c not in variants:
            variants.append(c)
    if not variants:
        variants = [v.replace('-', ' ').title() for v in rec.get('v', [])][:6]
    gp = []
    if gw:
        gp.append({'boy': '%s is a boy name.', 'girl': '%s is a girl name.',
                   'unisex': '%s is used for both boys and girls.'}[gw] % name)
    if variants:
        gp.append('Other spellings: %s.' % ', '.join(variants[:6]))
    if gp:
        faqs.append(('Is %s a boy or girl name, and how else is it spelled?' % name, ' '.join(gp)))
    if len(faqs) < 3 and urdu and urdu_m:
        faqs.append(('What does %s mean in Urdu?' % name, 'In Urdu, %s is glossed as: %s' % (urdu, urdu_m.rstrip('۔.') + '.')))
    faqs = faqs[:3]
    if len(faqs) < 3:
        raise Skip('only %d facts for FAQs' % len(faqs))

    items = ''.join('<details%s><summary>%s</summary> <div class="faq-a">%s</div></details> ' %
                    (' open' if k == 0 else '', esc(q), esc(a)) for k, (q, a) in enumerate(faqs))
    i = s.find('<div class="faq-list">')
    if i < 0:
        i = s.find('<div class="faq-list ')
    if i < 0:
        raise Skip('no faq-list')
    j = div_end(s, i)
    open_tag = s[i:s.find('>', i) + 1]
    s = s[:i] + open_tag + ' ' + items + '</div>' + s[j:]

    faq_ld = json.dumps({'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
        {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faqs]},
        ensure_ascii=False)
    s, k = jsonld_replace(s, lambda b: '"FAQPage"' in b, lambda b: faq_ld)
    if k != 1:
        raise Skip('FAQPage blocks: %d' % k)

    # ---------- Person -> DefinedTerm ----------
    url = 'https://asrnaam.com/names/%s/' % slug
    dt = {'@context': 'https://schema.org', '@type': 'DefinedTerm', 'name': name}
    if ar:
        dt['alternateName'] = ar
    dt['description'] = meaning if meaning.endswith('.') else meaning + '.'
    dt['inDefinedTermSet'] = {'@type': 'DefinedTermSet', 'name': 'AsrNaam Muslim names', 'url': 'https://asrnaam.com/names/'}
    dt['url'] = url

    def to_dt(b):
        try:
            old = json.loads(b)
            if old.get('inLanguage'):
                dt['inLanguage'] = old['inLanguage']
        except Exception:
            pass
        return json.dumps(dt, ensure_ascii=False)
    s, k = jsonld_replace(s, lambda b: re.search(r'"@type":\s*"Person"', b) is not None, to_dt)
    if k == 0 and '"DefinedTerm"' not in s:
        # pages that had no Person block get the DefinedTerm next to the FAQPage
        s = s.replace('<script type="application/ld+json">' + faq_ld + '</script>',
                      '<script type="application/ld+json">' + faq_ld + '</script>\n<script type="application/ld+json">' + json.dumps(dt, ensure_ascii=False) + '</script>', 1)

    # ---------- Article ----------
    def art(b):
        try:
            o = json.loads(b)
        except Exception:
            return b
        o['description'] = desc
        o['dateModified'] = TODAY_ISO
        return json.dumps(o, ensure_ascii=False)
    s, _ = jsonld_replace(s, lambda b: re.search(r'"@type":\s*"Article"', b) is not None, art)

    # ---------- byline date ----------
    s = re.sub(r'(<p class="asr-byline"[^>]*>.*?Updated <time datetime=")[^"]*(">)[^<]*(</time>)',
               r'\g<1>' + TODAY_ISO + r'\g<2>' + TODAY_LONG + r'\g<3>', s, count=1, flags=re.S)

    s = s.replace('<article class="asr-name-article', '<article data-rebuild="2026-12" class="asr-name-article', 1)
    return s, {'title': title, 'desc': desc, 'source': source, 'faqs': faqs}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    write = '--write' in sys.argv
    if '--all' in sys.argv:
        args = sorted(d for d in os.listdir('names') if os.path.isfile('names/%s/index.html' % d))
    collect_stock(sorted(d for d in os.listdir('names') if os.path.isfile('names/%s/index.html' % d)))
    print('stock sentences found:', len(STOCK))
    done, skipped = 0, {}
    for slug in args:
        p = 'names/%s/index.html' % slug
        s = open(p, encoding='utf8').read()
        try:
            new, info = build(slug, s)
        except Skip as e:
            skipped[slug] = str(e)
            continue
        done += 1
        if write:
            open(p, 'w', encoding='utf8').write(new)
        elif len(args) <= 10:
            print(slug, json.dumps(info, ensure_ascii=False, indent=1))
    reasons = {}
    for k, v in skipped.items():
        reasons.setdefault(v, []).append(k)
    print('rebuilt' if write else 'would rebuild', done)
    for r, ks in reasons.items():
        print('skipped (%s): %d %s' % (r, len(ks), ks[:12]))


if __name__ == '__main__':
    main()
