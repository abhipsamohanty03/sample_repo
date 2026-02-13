// small helper JS for interactivity
document.addEventListener('DOMContentLoaded', ()=>{
  // nothing heavy for demo — placeholder for push notifications, ajax, etc.
  console.log('AyurSutra UI ready');
  // poll for updates every 12 seconds and refresh notifications section if present
  setInterval(()=>{
    fetch('/api/updates').then(r=>r.json()).then(data=>{
      if(!data) return;
      // update notification list
      const notifsEl = document.querySelector('.notifs');
      if(notifsEl && data.notifications){
        notifsEl.innerHTML = data.notifications.map(n=>`<li${n.read==0? ' class="unread"':''}>${n.message} <a href="/notifications/markread/${n.id}">mark read</a></li>`).join('')
      }
      // optionally refresh session lists by reloading the page fragment — simple approach: reload page if sessions changed
      if(data.reload){
        location.reload();
      }
    }).catch(()=>{});
  }, 12000);
});

