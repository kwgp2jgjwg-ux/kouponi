// SmartBet – service worker: ειδοποιήσεις push
self.addEventListener('install', e => self.skipWaiting());
// νέο sw.js: ό,τι παράθυρο της εφαρμογής έμεινε ανοιχτό με παλιά έκδοση ξαναφορτώνει μία φορά (όχι η σελίδα ελέγχου)
self.addEventListener('activate', e => e.waitUntil(self.clients.claim().then(() => self.clients.matchAll({ type: 'window' })).then(L => { L.filter(c => {
  const u = new URL(c.url); return c.frameType === 'top-level' && /\/(index\.html|v3\.html)?$/.test(u.pathname) && !/check=1/.test(u.search);
}).forEach(c => { c.navigate(c.url).catch(() => {}); }); })));   // χωρίς αναμονή: αλλιώς η σελίδα περιμένει το sw και το sw τη σελίδα
self.addEventListener('push', e => {
  let d = {}; try { d = e.data.json(); } catch (x) { d = { title: 'SmartBet', body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'SmartBet', { body: d.body || '', tag: d.tag || undefined, renotify: true, icon: 'icon180.png', badge: 'icon180.png', data: { url: d.url || '' } }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  // με «url» (π.χ. η πρωινή ειδοποίηση): ανοίγει κατευθείαν εκείνο το παράθυρο, και όταν η εφαρμογή είναι ήδη ανοιχτή
  const u = (e.notification.data && e.notification.data.url) || '';
  // Το iPhone μπορεί να έχει την εφαρμογή παγωμένη ή κλειστή και να χαθεί το μήνυμα ή η διεύθυνση: ο προορισμός γράφεται πρώτα εδώ
  // και η εφαρμογή τον διαβάζει μόλις φανεί (goCheck στο v3.html)
  const keep = u ? caches.open('sb-go').then(c => c.put('./__go', new Response(JSON.stringify({ u, t: Date.now() })))).catch(() => {}) : Promise.resolve();
  e.waitUntil(keep.then(() => self.clients.matchAll({ type: 'window', includeUncontrolled: true })).then(L => {
    for (const c of L) { if ('focus' in c) { if (u) c.postMessage({ open: u }); return c.focus(); } }
    return self.clients.openWindow(u ? './' + u.replace(/^\.?\//, '') : './');
  }));
});
