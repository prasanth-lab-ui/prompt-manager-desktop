/* ── Utilities ────────────────────────────────────────────────────────────── */

function escHtml(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function timeAgo(ts) {
  if (!ts) return '';
  const diff = Math.floor((Date.now() - new Date(ts)) / 1000);
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return new Date(ts).toLocaleDateString();
}

/* ── Word-level diff highlighting ────────────────────────────────────────── */

function highlightWordChanges(oldText, newText) {
  if (!oldText || !newText) {
    return { left: escHtml(oldText || ''), right: escHtml(newText || '') };
  }
  // Find common prefix length
  let p = 0;
  while (p < oldText.length && p < newText.length && oldText[p] === newText[p]) p++;
  // Find common suffix length
  let os = oldText.length - 1;
  let ns = newText.length - 1;
  while (os >= p && ns >= p && oldText[os] === newText[ns]) { os--; ns--; }

  const prefix = escHtml(oldText.slice(0, p));
  const oldSuffix = escHtml(oldText.slice(os + 1));
  const newSuffix = escHtml(newText.slice(ns + 1));
  const oldMid = oldText.slice(p, os + 1);
  const newMid = newText.slice(p, ns + 1);

  const wrapOld = oldMid ? `<span class="diff-word-change">${escHtml(oldMid)}</span>` : '';
  const wrapNew = newMid ? `<span class="diff-word-change">${escHtml(newMid)}</span>` : '';

  return {
    left: prefix + wrapOld + oldSuffix,
    right: prefix + wrapNew + newSuffix,
  };
}

/* ── Section change detection ─────────────────────────────────────────────── */

function parseSectionChanges(lines) {
  const sectionState = {};
  let leftSection = null;
  let rightSection = null;

  lines.forEach(line => {
    const checkHeader = (text) => {
      if (text && text.startsWith('## ')) return text.slice(3).trim();
      return null;
    };

    const lh = checkHeader(line.left);
    const rh = checkHeader(line.right);
    if (lh) leftSection = lh;
    if (rh) rightSection = rh;

    const section = rightSection || leftSection;
    if (!section) return;

    if (!sectionState[section]) sectionState[section] = 'unchanged';
    if (line.type === 'added') {
      sectionState[section] = leftSection !== rightSection ? 'added' : 'modified';
    } else if (line.type === 'deleted') {
      sectionState[section] = leftSection !== rightSection ? 'deleted' : 'modified';
    } else if (line.type === 'modified') {
      sectionState[section] = 'modified';
    }
  });

  return sectionState;
}

/* ── Synchronized scrolling ───────────────────────────────────────────────── */

function initSyncScroll(leftPanel, rightPanel) {
  let syncing = false;
  leftPanel.addEventListener('scroll', () => {
    if (syncing) return;
    syncing = true;
    requestAnimationFrame(() => {
      rightPanel.scrollTop = leftPanel.scrollTop;
      rightPanel.scrollLeft = leftPanel.scrollLeft;
      syncing = false;
    });
  });
  rightPanel.addEventListener('scroll', () => {
    if (syncing) return;
    syncing = true;
    requestAnimationFrame(() => {
      leftPanel.scrollTop = rightPanel.scrollTop;
      leftPanel.scrollLeft = rightPanel.scrollLeft;
      syncing = false;
    });
  });
}

/* ── Render diff panels ───────────────────────────────────────────────────── */

function renderDiff(lines) {
  const leftPanel = document.getElementById('diff-left');
  const rightPanel = document.getElementById('diff-right');
  if (!leftPanel || !rightPanel) return;

  const leftRows = [];
  const rightRows = [];

  lines.forEach(line => {
    const type = line.type;

    if (type === 'equal') {
      const content = escHtml(line.left || '');
      leftRows.push(diffLineHTML(line.left_line, content, 'equal'));
      rightRows.push(diffLineHTML(line.right_line, content, 'equal'));

    } else if (type === 'added') {
      leftRows.push(diffLineHTML(null, '', 'empty-placeholder'));
      rightRows.push(diffLineHTML(line.right_line, escHtml(line.right || ''), 'added'));

    } else if (type === 'deleted') {
      leftRows.push(diffLineHTML(line.left_line, escHtml(line.left || ''), 'deleted'));
      rightRows.push(diffLineHTML(null, '', 'empty-placeholder'));

    } else if (type === 'modified') {
      if (line.left !== null && line.right !== null) {
        const { left: lHtml, right: rHtml } = highlightWordChanges(line.left, line.right);
        leftRows.push(diffLineHTML(line.left_line, lHtml, 'modified'));
        rightRows.push(diffLineHTML(line.right_line, rHtml, 'modified'));
      } else if (line.left !== null) {
        leftRows.push(diffLineHTML(line.left_line, escHtml(line.left), 'deleted'));
        rightRows.push(diffLineHTML(null, '', 'empty-placeholder'));
      } else {
        leftRows.push(diffLineHTML(null, '', 'empty-placeholder'));
        rightRows.push(diffLineHTML(line.right_line, escHtml(line.right || ''), 'added'));
      }
    }
  });

  leftPanel.innerHTML = `
    <div class="diff-panel-header">OLD — ${escHtml(OLD_HASH)}</div>
    ${leftRows.join('')}`;
  rightPanel.innerHTML = `
    <div class="diff-panel-header">NEW — ${escHtml(NEW_HASH)}</div>
    ${rightRows.join('')}`;

  initSyncScroll(leftPanel, rightPanel);
}

function diffLineHTML(lineNum, content, type) {
  const numStr = lineNum !== null ? String(lineNum) : '';
  return `<div class="diff-line ${type}">
    <span class="diff-line-number">${numStr}</span>
    <span class="diff-line-content">${content}</span>
  </div>`;
}

/* ── Section nav ──────────────────────────────────────────────────────────── */

function buildSectionNav(lines) {
  const nav = document.getElementById('diff-section-nav');
  if (!nav) return;
  const sectionState = parseSectionChanges(lines);
  const entries = Object.entries(sectionState);
  if (entries.length === 0) { nav.style.display = 'none'; return; }

  nav.innerHTML = entries.map(([name, state]) =>
    `<span class="diff-section-badge ${state}" data-section="${escHtml(name)}">${escHtml(name)}</span>`
  ).join('');

  nav.querySelectorAll('.diff-section-badge').forEach(badge => {
    badge.addEventListener('click', () => scrollToSection(badge.dataset.section));
  });
}

function scrollToSection(sectionName) {
  const leftPanel = document.getElementById('diff-left');
  if (!leftPanel) return;
  const lines = leftPanel.querySelectorAll('.diff-line-content');
  for (const line of lines) {
    if (line.textContent.startsWith('## ' + sectionName)) {
      line.closest('.diff-line').scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
  }
}

/* ── diffApp Alpine Component ─────────────────────────────────────────────── */

function diffApp() {
  return {
    slug: SLUG,
    phaseId: PHASE_ID,
    showRollbackModal: false,
    rollbackHash: '',
    rollbackLabel: '',
    rollingBack: false,
    rollbackError: '',

    init() {
      renderDiff(DIFF.lines);
      buildSectionNav(DIFF.lines);
    },

    useVersion(hash, label) {
      this.rollbackHash = hash;
      this.rollbackLabel = label;
      this.rollbackError = '';
      this.showRollbackModal = true;
    },

    async confirmRollback() {
      if (!this.rollbackHash || this.rollbackHash === 'working') return;
      this.rollingBack = true;
      this.rollbackError = '';
      try {
        const res = await fetch(
          `/api/projects/${this.slug}/phases/${this.phaseId}/rollback/${this.rollbackHash}`,
          { method: 'POST' }
        );
        if (!res.ok) {
          const err = await res.json();
          throw new Error(err.detail || 'Rollback failed');
        }
        window.location.href = `/project/${this.slug}/phase/${this.phaseId}/edit`;
      } catch (e) {
        this.rollbackError = e.message;
      } finally {
        this.rollingBack = false;
      }
    },

    get stats() { return DIFF.stats; },
    get oldCommit() { return DIFF.old_commit; },
    get newCommit() { return DIFF.new_commit; },

    timeAgo,
    escHtml,
  };
}
