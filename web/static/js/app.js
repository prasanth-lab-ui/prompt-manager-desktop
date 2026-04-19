// HTMX: render project list links in sidebar
document.body.addEventListener('htmx:afterSwap', function (evt) {
  if (evt.target.id === 'project-nav') {
    renderProjectNav(evt.detail.xhr.responseText);
  }
});

document.body.addEventListener('htmx:beforeRequest', function (evt) {
  if (evt.target.id === 'project-nav') {
    // Intercept htmx GET /api/projects and render link list
    evt.preventDefault();
    fetch('/api/projects')
      .then(r => r.json())
      .then(projects => {
        const nav = document.getElementById('project-nav');
        if (!nav) return;
        if (projects.length === 0) {
          nav.innerHTML = '<div class="loading-dots" style="font-size:12px">No projects</div>';
          return;
        }
        const current = window.location.pathname;
        nav.innerHTML = projects.map(p => {
          const href = `/project/${p.slug}`;
          const active = current === href ? ' active' : '';
          return `<a href="${href}" class="${active}">${escHtml(p.name)}</a>`;
        }).join('');
      })
      .catch(() => {});
  }
});

function escHtml(str) {
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
