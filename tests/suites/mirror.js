// The Cloudflare mirror (worker/mirror/mirror.js), run with a pretend GitHub Pages: which address it asks for, how long files may be kept,
// what it passes on, and that it refuses everything else. No browser needed.
const fs = require('fs'), path = require('path');
let n = 0, fail = 0; const ok = (c, name, d) => { n++; if (!c) { fail++; console.log('FAIL', name, d === undefined ? '' : d); } };
(async () => {
  const src = fs.readFileSync(path.join(__dirname, '..', '..', 'worker', 'mirror', 'mirror.js'), 'utf8');
  const mirror = (await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'))).default;
  const seen = []; let reply = () => new Response('hello', { status: 200, headers: { 'content-type': 'text/html', 'content-encoding': 'gzip', 'set-cookie': 'a=b', etag: '"x"' } });
  global.fetch = async (url, init) => { seen.push({ url, init }); return reply(); };
  const get = (p, m = 'GET') => mirror.fetch(new Request('https://mirror.example' + p, { method: m }));
  const ORG = 'https://prnvdas.github.io/mf-pulse';

  let r = await get('/'); ok(seen.at(-1).url === ORG + '/' && r.status === 200 && await r.text() === 'hello', 'the home page comes from the site root');
  ok(r.headers.get('content-type') === 'text/html' && r.headers.get('etag') === '"x"' && r.headers.get('x-mf-mirror') === '1', 'type and etag are passed on, and the mirror says so');
  ok(!r.headers.has('set-cookie') && !r.headers.has('content-encoding'), 'cookies and the old encoding are not passed on');
  for (const [p, ttl] of [['/data/latest.json?t=1733700000000', 30], ['/data/config.json', 60], ['/index.html', 60], ['/sw.js', 60], ['/fonts/os-latin.woff2', 86400], ['/icon-192.png', 86400]]) {
    r = await get(p); const s = seen.at(-1);
    ok(s.url === ORG + p.split('?')[0], 'address for ' + p, s.url); ok(s.init.cf.cacheTtl === ttl && s.init.cf.cacheEverything, 'keep ' + p + ' for ' + ttl + ' s', JSON.stringify(s.init.cf));
    ok(r.headers.get('cache-control') === 'public, max-age=' + ttl, 'browser keeps ' + p + ' for the same time', r.headers.get('cache-control'));
  }
  ok(seen.at(-1).init.cf.cacheTtlByStatus['500-599'] === 0, 'errors are never kept');
  // it can only ever ask for this one site
  for (const p of ['/../../etc/passwd', '//evil.example/x', '/..%2f..%2fx']) { await get(p); ok(seen.at(-1).url.startsWith(ORG + '/') && new URL(seen.at(-1).url).host === 'prnvdas.github.io', 'stays on the site for ' + p, seen.at(-1).url); }
  for (const m of ['POST', 'PUT', 'DELETE']) { const k = seen.length; r = await get('/data/latest.json', m); ok(r.status === 405 && r.headers.get('allow') === 'GET, HEAD' && seen.length === k, m + ' is refused without asking GitHub'); }
  r = await get('/index.html', 'HEAD'); ok(r.status === 200 && (await r.text()) === '' && seen.at(-1).init.method === 'HEAD', 'HEAD works and sends no body');
  reply = () => new Response('missing', { status: 404 }); r = await get('/nope'); ok(r.status === 404 && r.headers.get('cache-control') === 'no-store', 'a missing file stays missing and is not kept by the browser');
  reply = () => { throw new TypeError('network'); }; r = await get('/'); ok(r.status === 502 && r.headers.get('cache-control') === 'no-store', 'GitHub not answering gives a clear 502, so the page can use its saved copy');
  // waiting for GitHub is limited to 15 s, and only the wait: the timer is cleared as soon as GitHub has answered
  const st = global.setTimeout; global.setTimeout = (f, ms, ...a) => st(f, ms === 15000 ? 0 : ms, ...a);
  global.fetch = (url, init) => new Promise((_, rej) => init.signal.addEventListener('abort', () => rej(new Error('aborted'))));
  r = await get('/'); ok(r.status === 502, 'a GitHub that never answers is given up on (here after 0 s instead of 15)');
  global.setTimeout = st; let sig; global.fetch = async (url, init) => { sig = init.signal; return new Response('x'); };
  r = await get('/'); await new Promise(res => st(res, 20)); ok(r.status === 200 && sig.aborted === false, 'the time limit is switched off once GitHub has answered');
  console.log(`${n - fail}/${n} passed`); process.exit(fail ? 1 : 0);
})().catch(e => { console.log('FAIL crashed', e && e.stack || e); process.exit(1); });
