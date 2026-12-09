/**
 * MF Pulse mirror: your dashboard, served from Cloudflare instead of straight from GitHub Pages.
 *
 * Why: from some internet connections GitHub Pages (Fastly) stalls or crawls, while Cloudflare is fast. This Worker holds no
 * copy of the site. For every request it asks GitHub Pages (a short hop between data centres), hands the answer to your browser
 * and lets Cloudflare keep it for a short time where it can. GitHub Pages stays the real home, and still works on its own.
 *
 * Set up, no keys and no installs (Cloudflare account is free):
 *   1. dash.cloudflare.com > Workers & Pages > Create > Create Worker > name it "mf-pulse" > Deploy
 *   2. Edit code > delete what is there > paste this whole file > Deploy
 *   3. Open https://mf-pulse.<your-subdomain>.workers.dev
 * Or with wrangler:  cd worker/mirror && npx wrangler deploy
 *
 * The address is fixed below, so this is not an open proxy: GET and HEAD only, and only files of this one site.
 */
const ORIGIN = "https://prnvdas.github.io/mf-pulse";

// seconds Cloudflare and the browser may keep a file: the estimate is written every ~15 minutes, so 30 s is fresh; fonts and icons hardly change
const keepFor = p => p === "/data/latest.json" ? 30 : p.startsWith("/data/") ? 60 : /^\/fonts\/|\.(png|svg|webmanifest)$/.test(p) ? 86400 : 60;

export default {
  async fetch(request) {
    if (request.method !== "GET" && request.method !== "HEAD") return new Response("Method not allowed", { status: 405, headers: { allow: "GET, HEAD" } });
    const path = new URL(request.url).pathname, ttl = keepFor(path);       // the ?t=… cache-busters are left out on purpose
    let up;
    const wait = new AbortController(), timer = setTimeout(() => wait.abort(), 15000);   // only for GitHub's first answer: a long download must not be cut off
    try {
      up = await fetch(ORIGIN + path, {
        method: request.method, signal: wait.signal,
        cf: { cacheTtl: ttl, cacheEverything: true, cacheTtlByStatus: { "200-299": ttl, "404": 5, "500-599": 0 } },
      });
    } catch (e) {
      return new Response("GitHub Pages did not answer", { status: 502, headers: { "cache-control": "no-store" } });   // the page's own service worker then shows its saved copy
    } finally { clearTimeout(timer); }
    const h = new Headers({ "cache-control": up.ok ? "public, max-age=" + ttl : "no-store", "x-content-type-options": "nosniff", "x-mf-mirror": "1" });
    for (const k of ["content-type", "last-modified", "etag"]) if (up.headers.has(k)) h.set(k, up.headers.get(k));
    return new Response(request.method === "HEAD" ? null : up.body, { status: up.status, headers: h });
  },
};
