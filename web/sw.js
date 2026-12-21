// SmartBet – service worker: ειδοποιήσεις push
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('push', e => {
  let d = {}; try { d = e.data.json(); } catch (x) { d = { title: 'SmartBet', body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'SmartBet', { body: d.body || '', tag: d.tag || undefined, renotify: true, icon: 'icon180.png', badge: 'icon180.png' }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then(L => { for (const c of L) { if ('focus' in c) return c.focus(); } return self.clients.openWindow('./'); }));
});
