// Light/dark toggle. The first choice follows the device; after that the saved choice wins.
var themeBtn = document.getElementById('theme-toggle');
if (themeBtn) themeBtn.addEventListener('click', function () {
  var next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  try { localStorage.setItem('theme', next); } catch (e) {}
});
// Staff sidebar: open/close the drawer on phones.
var menuBtn = document.getElementById('menu-btn'), scrim = document.getElementById('scrim');
if (menuBtn) menuBtn.addEventListener('click', function () { document.body.classList.add('nav-open'); });
if (scrim) scrim.addEventListener('click', function () { document.body.classList.remove('nav-open'); });
