// Cloudflare Worker: the public Face site (pricing, payment return pages, display page).
// Static pages are served from the bundled assets; this script adds security headers
// and a tiny /config endpoint so the display page finds the API without hard-coding it.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/config") {
      return Response.json({ api: env.API_BASE }, { headers: { "Cache-Control": "max-age=300" } });
    }
    const res = await env.ASSETS.fetch(request);
    const headers = new Headers(res.headers);
    headers.set("Content-Security-Policy",
      `default-src 'self'; connect-src 'self' ${env.API_BASE} wss:; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'`);
    headers.set("X-Content-Type-Options", "nosniff");
    headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
    headers.set("Permissions-Policy", "camera=(self), microphone=()");
    return new Response(res.body, { status: res.status, headers });
  },
};
