// AsrNaam build-time quality check for the English name pages (names/<slug>/index.html).
//
// Runs before every `npx wrangler deploy` (see "build" in wrangler.jsonc) and stops the deploy
// when a page breaks one of these rules:
//   1. title: no "Lucky Number"; "in Urdu" only when the page has an Urdu meaning
//   2. banned stock or leaked phrases anywhere on the page
//   3. the meaning repeated: the exact meaning text appears more than MAX_MEANING times in the visible page
//   4. high shared text: too much of the page's own prose is made of sentences that appear on many other pages
//   5. no source: every name page names the source of its meaning (data-asr-field="source")
//   6. structured data: every JSON-LD block parses, no Person block, the FAQPage matches the visible FAQ
// No dependencies; needs only Node (which Wrangler already needs).
//
//   node tools/quality-check.mjs            check, exit 1 on any failure
//   node tools/quality-check.mjs --report   also list the most shared sentences
//   node tools/quality-check.mjs aariz ...  check only these pages (the shared-text rule still uses all pages)
// The tools folder is excluded from publishing (.assetsignore).

import fs from 'node:fs';
import path from 'node:path';

const ROOT = process.cwd();
const NAMES = path.join(ROOT, 'names');
const MAX_MEANING = 2;            // answer row, plus at most one more (e.g. a translated gloss that matches)
const SHARED_PAGES = 100;         // a sentence on more than this many name pages counts as stock text
const MAX_SHARED_SHARE = 0.25;    // a page fails when stock sentences make up more than 25% of its prose words
const MIN_SENTENCE_WORDS = 6;
const MIN_WORDS = 120;
const BANNED = [
  /Used across Pakistan, the Arab world, Turkey,? (?:Iran, )?Malaysia/i,
  /max(?:imum)? coverag/i,
  /Same (?:world|sword) quality/i,
  /This name carries deep r[a-z]{0,4}\./,
  /This section is a traditional letter reading \(Ilm ul Huroof\), not a description of any real person/,
];

const unesc = (t) => t.replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
  .replace(/&quot;/g, '"').replace(/&#x27;|&#39;/g, "'").replace(/&ldquo;|&rdquo;/g, '"').replace(/&rsquo;|&lsquo;/g, "'")
  .replace(/&darr;/g, '↓').replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(+n));
const text = (h) => unesc(h.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<svg[\s\S]*?<\/svg>/g, ' ')
  .replace(/<[^>]+>/g, ' ')).replace(/\s+/g, ' ').replace(/\s+([,.;:)])/g, '$1').replace(/\(\s+/g, '(').trim();
const field = (s, f) => { const m = s.match(new RegExp(`data-asr-field="${f}">([\\s\\S]*?)</dd>`)); return m ? text(m[1]) : ''; };
const count = (hay, needle) => { let n = 0, i = 0; while (needle && (i = hay.indexOf(needle, i)) >= 0) { n++; i += needle.length; } return n; };

// the page's own prose: the article, minus link grids, letter cards and navigation
function prose(s) {
  let a = s.slice(s.indexOf('<main'), s.indexOf('</main>'));
  a = a.replace(/<nav[\s\S]*?<\/nav>/g, ' ')
    // labels, disclaimers, the byline and the reading tool's call to action are page furniture, not prose
    .replace(/<p class="asr-frame">[\s\S]*?<\/p>/g, ' ')
    .replace(/<aside class="asr-trust"[\s\S]*?<\/aside>/g, ' ')
    .replace(/<div class="cta-box">[\s\S]*?<\/div>/g, ' ')
    .replace(/<div class="np-cardmock"[\s\S]*?<\/div>/g, ' ')
    .replace(/<!-- (SHARE-HERO|HERO-RA):START -->[\s\S]*?<!-- \1:END -->/g, ' ')
    .replace(/<div[^>]*class="[^"]*(?:links|grid|tl\b)[^"]*"[^>]*>[\s\S]*?<\/div>/g, ' ')
    .replace(/<!-- INLINE-RA:START -->[\s\S]*?<!-- INLINE-RA:END -->/g, ' ')
    .replace(/<(h[1-6]|p)[^>]*class="[^"]*(?:kicker|section-label|asr-more-lab|title)[^"]*"[^>]*>[\s\S]*?<\/\1>/g, ' ')
    .replace(/<h[1-6][^>]*>[\s\S]*?<\/h[1-6]>/g, ' ')
    .replace(/<a [^>]*class="[^"]*(?:card|letter|chip|btn)[^"]*"[\s\S]*?<\/a>/g, ' ')
    .replace(/<dl[\s\S]*?<\/dl>/g, ' ')
    .replace(/<summary>[\s\S]*?<\/summary>/g, ' ');
  // block ends become sentence ends, so headings and cells never run into the next sentence
  return text(a.replace(/<\/(p|div|li|h[1-6]|section|aside|details|dd|dt|header)>/g, ' \u2029 '));
}
const sentences = (t) => t.split(/(?<=[.!?])\s+|\s*\u2029\s*/).map((x) => x.trim()).filter((x) => x.split(' ').length >= MIN_SENTENCE_WORDS);

const only = process.argv.slice(2).filter((a) => !a.startsWith('--'));
const report = process.argv.includes('--report');
const pages = [];
for (const slug of fs.readdirSync(NAMES).sort()) {
  const p = path.join(NAMES, slug, 'index.html');
  if (!fs.existsSync(p)) continue;
  const s = fs.readFileSync(p, 'utf8');
  if (!s.includes('data-asr-field="meaning-dict"')) continue;
  const name = (s.match(/<span class="rom">([^<]*)<\/span>/) || [])[1] || slug.replace(/-/g, ' ');
  const t = prose(s);
  const norm = (x) => x.split(name).join('X').toLowerCase();
  pages.push({ slug, s, name, t, sents: [...new Set(sentences(t).map(norm))] });
}

const df = new Map();
for (const pg of pages) for (const x of pg.sents) df.set(x, (df.get(x) || 0) + 1);

const failures = [];
const fail = (slug, why) => failures.push(`${slug}: ${why}`);
let checked = 0;
for (const pg of pages) {
  if (only.length && !only.includes(pg.slug)) continue;
  checked++;
  const { slug, s, name, t } = pg;
  const title = text((s.match(/<title>([\s\S]*?)<\/title>/) || [, ''])[1]);
  if (/Lucky Number/i.test(title)) fail(slug, 'title says "Lucky Number"');
  if (/ in Urdu/i.test(title) && !field(s, 'urdu-meaning')) fail(slug, 'title says "in Urdu" but the page has no Urdu meaning');
  if (title.length > 80) fail(slug, `title is ${title.length} characters`);
  const desc = (s.match(/<meta name="description" content="([^"]*)"/) || [, ''])[1];
  if (!desc) fail(slug, 'no meta description');
  for (const re of BANNED) if (re.test(s)) fail(slug, `banned phrase: ${re.source.slice(0, 50)}`);

  const meaning = field(s, 'meaning-dict').replace(/\.$/, '');
  if (!meaning) fail(slug, 'no meaning');
  if ((meaning.match(/\(/g) || []).length !== (meaning.match(/\)/g) || []).length) fail(slug, 'meaning looks cut off (unbalanced brackets)');
  // the answer row states it once; count the rest of the page's own prose (link cards to other names are left out)
  const reps = 1 + count(t, meaning);
  if (meaning.length >= 12 && reps > MAX_MEANING) fail(slug, `meaning repeated ${reps} times`);

  const src = field(s, 'source');
  if (!src) fail(slug, 'no source for the meaning');

  const words = t.replace(/\u2029/g, ' ').split(/\s+/).filter(Boolean).length;
  let shared = 0;
  for (const x of sentences(t)) if ((df.get(x.split(name).join('X').toLowerCase()) || 0) > SHARED_PAGES) shared += x.split(' ').length;
  pg.share = shared / Math.max(words, MIN_WORDS);   // short pages are measured against MIN_WORDS so one stock line cannot fail them
  if (pg.share > MAX_SHARED_SHARE) fail(slug, `${Math.round(pg.share * 100)}% of the prose is stock text`);

  const blocks = [...s.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map((m) => m[1]);
  let faq = null;
  for (const b of blocks) {
    let o;
    try { o = JSON.parse(b); } catch { fail(slug, 'a JSON-LD block does not parse'); continue; }
    if (o['@type'] === 'Person') fail(slug, 'structured data still calls the name a Person');
    if (o['@type'] === 'FAQPage') faq = o;
  }
  if (!faq) fail(slug, 'no FAQPage');
  else {
    const vis = [...s.matchAll(/<details[^>]*><summary>([\s\S]*?)<\/summary>\s*<div class="faq-a">([\s\S]*?)<\/div><\/details>/g)]
      .map((m) => [text(m[1]), text(m[2])]);
    const ld = faq.mainEntity.map((q) => [q.name, q.acceptedAnswer.text]);
    if (ld.length < 3) fail(slug, `only ${ld.length} FAQs`);
    if (JSON.stringify(vis) !== JSON.stringify(ld)) fail(slug, 'FAQPage does not match the visible FAQ');
  }
}

const shares = pages.filter((p) => p.share !== undefined).map((p) => p.share).sort((a, b) => a - b);
const pct = (q) => shares.length ? Math.round(shares[Math.floor(q * (shares.length - 1))] * 100) : 0;
console.log(`AsrNaam quality check: ${checked} English name pages checked; stock-text share median ${pct(0.5)}%, 95th percentile ${pct(0.95)}%`);
if (report) {
  const top = [...df.entries()].filter(([, n]) => n > SHARED_PAGES).sort((a, b) => b[1] - a[1]).slice(0, 25);
  for (const [x, n] of top) console.log(`  ${n} pages: ${x.slice(0, 110)}`);
}
if (failures.length) {
  const byWhy = {};
  for (const f of failures) { const w = f.replace(/^[^:]+: /, '').replace(/\d+/g, 'N'); (byWhy[w] ||= []).push(f.split(':')[0]); }
  for (const [w, ss] of Object.entries(byWhy)) console.log(`FAIL ${ss.length} page(s): ${w}  e.g. ${ss.slice(0, 6).join(', ')}`);
  console.log('Deploy stopped. Fix the pages above, then deploy again.');
  process.exit(1);
}
console.log('PASS');
