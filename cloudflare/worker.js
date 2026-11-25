// bom.best/313-studio: passes the path to the app on Vercel, where every push to main still deploys. It stores nothing.
// Deploy: see README.md here.
const PATH = '/313-studio';

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === PATH) return new Response(null, { status: 308, headers: { location: `${PATH}/${url.search}` } });
    if (!url.pathname.startsWith(`${PATH}/`)) return new Response('Not found', { status: 404 });   // "/313-studio-x" matches the route too
    if (request.method !== 'GET' && request.method !== 'HEAD') return new Response('Not allowed', { status: 405 });

    const target = new URL(env.ORIGIN);
    target.pathname = url.pathname.slice(PATH.length);
    target.search = url.search;
    const headers = new Headers(request.headers);
    for (const name of ['cookie', 'authorization']) headers.delete(name);       // the rest of bom.best's are not for Vercel
    const answer = await fetch(target, { method: request.method, headers, redirect: 'manual', cache: 'no-store' });

    const response = new Response(answer.body, answer);
    // The zone keeps files for hours. After an update the offline copy could then be half old, so every file is asked for again.
    response.headers.set('cache-control', 'public, max-age=0, must-revalidate');
    response.headers.delete('set-cookie');
    response.headers.delete('access-control-allow-origin');
    const location = response.headers.get('location');
    if (location) {
      const to = new URL(location, target);
      if (to.origin === target.origin) response.headers.set('location', PATH + to.pathname + to.search + to.hash);
    }
    if (url.pathname === `${PATH}/sw.js`) response.headers.set('service-worker-allowed', PATH);
    return response;
  },
};
