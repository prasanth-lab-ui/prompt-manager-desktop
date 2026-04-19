/* ─────────────────────────────────────────────────────────────────────────
   Prompt Manager — Editor JS
   All functions are exposed on the global `Editor` object.
   Alpine component `editorApp()` is defined at the bottom.
───────────────────────────────────────────────────────────────────────────── */

const Editor = (() => {
  // DOM refs (set on init)
  let _textarea = null;
  let _lineNums = null;
  let _preview = null;
  let _nav = null;
  let _swatches = null;
  let _wordCountEl = null;
  let _sectionCountEl = null;
  let _onChangeCallback = null;

  let _previewTimer = null;
  let _autoSaveTimer = null;
  let _currentSectionTitle = null;
  let _dragSrcIdx = null;
  let _sections = [];

  // ── Utilities ─────────────────────────────────────────────────────────

  function escHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function wordCount(text) {
    return text.trim() ? text.trim().split(/\s+/).length : 0;
  }

  // ── Section Parsing ────────────────────────────────────────────────────

  function parseSections(content) {
    const lines = content.split('\n');
    const sections = [];
    let current = null;
    lines.forEach((line, idx) => {
      if (line.startsWith('## ')) {
        if (current) { current.lineEnd = idx - 1; sections.push(current); }
        current = { title: line.slice(3).trim(), content: '', lineStart: idx, lineEnd: idx };
      } else if (current) {
        current.content += line + '\n';
        current.lineEnd = idx;
      }
    });
    if (current) sections.push(current);
    return sections;
  }

  // ── Color Extraction ───────────────────────────────────────────────────

  function extractColors(content) {
    const colors = [];
    const uiMatch = content.match(/## UI Details\n([\s\S]*?)(?=\n## |\n# |$)/);
    if (!uiMatch) return colors;
    const hexRe = /^[-*]\s+([^:]+):\s*(#[0-9A-Fa-f]{3,8})(?:\s+\(([^)]*)\))?/gm;
    let m;
    while ((m = hexRe.exec(uiMatch[1])) !== null) {
      colors.push({ label: m[1].trim(), hex: m[2], description: m[3] || '' });
    }
    return colors;
  }

  // ── Markdown Renderer ──────────────────────────────────────────────────

  function _renderTables(html) {
    return html.replace(
      /^(\|[^\n]+\|\n)([ \t]*\|[-: |]+\|\n)((?:[ \t]*\|[^\n]+\|\n?)+)/gm,
      (_, headerRow, _sep, body) => {
        const parseRow = row =>
          row.trim().split('|').slice(1, -1).map(c => c.trim());
        const headers = parseRow(headerRow);
        const rows = body.trim().split('\n').map(parseRow);
        const th = headers.map(h => `<th>${h}</th>`).join('');
        const tbody = rows.map(r =>
          `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`
        ).join('');
        return `<table class="md-table"><thead><tr>${th}</tr></thead><tbody>${tbody}</tbody></table>\n`;
      }
    );
  }

  function _renderLists(html) {
    html = html.replace(/((?:^[ \t]*[-*+] .+$\n?)+)/gm, match => {
      const items = match.trim().split('\n').map(l =>
        `<li>${l.replace(/^[ \t]*[-*+] /, '')}</li>`
      ).join('');
      return `<ul class="md-ul">${items}</ul>\n`;
    });
    html = html.replace(/((?:^[ \t]*\d+\. .+$\n?)+)/gm, match => {
      const items = match.trim().split('\n').map(l =>
        `<li>${l.replace(/^[ \t]*\d+\. /, '')}</li>`
      ).join('');
      return `<ol class="md-ol">${items}</ol>\n`;
    });
    return html;
  }

  function renderMarkdown(md) {
    if (!md) return '<p class="md-empty">Nothing to preview yet.</p>';
    const ph = [];

    // 1. Stash fenced code blocks before any escaping
    let out = md.replace(/```([\w-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
      ph.push(`<pre class="md-codeblock"><code class="${lang ? 'lang-' + lang : ''}">${escHtml(code.trimEnd())}</code></pre>`);
      return `%%PH${ph.length - 1}%%`;
    });

    // 2. Escape HTML in remaining text
    out = escHtml(out);

    // 3. Stash inline code (backtick content is already HTML-escaped)
    out = out.replace(/`([^`\n]+)`/g, (_, code) => {
      ph.push(`<code class="md-code">${code}</code>`);
      return `%%PH${ph.length - 1}%%`;
    });

    // 4. Style HTML comments
    out = out.replace(
      /&lt;!--([\s\S]*?)--&gt;/g,
      '<span class="md-comment">&lt;!--$1--&gt;</span>'
    );

    // 5. Headers
    out = out.replace(/^###### (.+)$/gm, '<h6>$1</h6>');
    out = out.replace(/^##### (.+)$/gm, '<h5>$1</h5>');
    out = out.replace(/^#### (.+)$/gm, '<h4>$1</h4>');
    out = out.replace(/^### (.+)$/gm, '<h3>$1</h3>');
    out = out.replace(/^## (.+)$/gm, '<h2>$1</h2>');
    out = out.replace(/^# (.+)$/gm, '<h1>$1</h1>');

    // 6. Emphasis
    out = out.replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>');
    out = out.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    out = out.replace(/\*([^*\n]+)\*/g, '<em>$1</em>');
    out = out.replace(/~~(.+?)~~/g, '<del>$1</del>');

    // 7. HR
    out = out.replace(/^(---+|\*\*\*+)$/gm, '<hr>');

    // 8. Links
    out = out.replace(
      /\[([^\]]+)\]\(([^)]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener">$1</a>'
    );

    // 9. Tables & lists
    out = _renderTables(out);
    out = _renderLists(out);

    // 10. Paragraphs
    out = out.split(/\n{2,}/).map(block => {
      block = block.trim();
      if (!block) return '';
      if (/^%%PH\d+%%$/.test(block)) return block;
      if (/^<(h[1-6]|ul|ol|pre|hr|table)/.test(block)) return block;
      return '<p>' + block.replace(/\n/g, '<br>') + '</p>';
    }).filter(Boolean).join('\n');

    // 11. Restore placeholders
    out = out.replace(/%%PH(\d+)%%/g, (_, i) => ph[+i] ?? '');

    return out;
  }

  // ── Line Numbers ───────────────────────────────────────────────────────

  function updateLineNumbers() {
    if (!_textarea || !_lineNums) return;
    const count = (_textarea.value.match(/\n/g) || []).length + 1;
    const nums = [];
    for (let i = 1; i <= count; i++) nums.push(i);
    _lineNums.innerHTML = nums.join('<br>');
    _lineNums.scrollTop = _textarea.scrollTop;
  }

  // ── Section Navigator ──────────────────────────────────────────────────

  function updateNavigator(sections) {
    if (!_nav) return;
    _sections = sections;
    if (sections.length === 0) {
      _nav.innerHTML = '<div style="padding:8px 12px;font-size:11px;color:var(--text-secondary)">No ## sections found</div>';
      return;
    }
    _nav.innerHTML = sections.map((s, i) =>
      `<div class="nav-section-item" data-line="${s.lineStart}" data-idx="${i}" title="${escHtml(s.title)}">
        <span class="nav-drag-handle">⠿</span>
        <span class="nav-section-label">${escHtml(s.title)}</span>
      </div>`
    ).join('');

    _nav.querySelectorAll('.nav-section-item').forEach(item => {
      item.addEventListener('click', () => {
        scrollToLine(parseInt(item.dataset.line));
      });
    });

    setupSectionDnD();
  }

  function highlightCurrentSection() {
    if (!_textarea || !_nav) return;
    const cursorLine = _textarea.value
      .substring(0, _textarea.selectionStart)
      .split('\n').length - 1;

    let active = null;
    for (const s of _sections) {
      if (cursorLine >= s.lineStart && cursorLine <= s.lineEnd) {
        active = s.title;
        break;
      }
    }

    if (active !== _currentSectionTitle) {
      _currentSectionTitle = active;
      _nav.querySelectorAll('.nav-section-item').forEach(el => {
        el.classList.toggle('active', el.querySelector('.nav-section-label').textContent === active);
      });
    }
  }

  // ── Section Drag-and-Drop Reorder ──────────────────────────────────────

  function setupSectionDnD() {
    const items = _nav.querySelectorAll('.nav-section-item');

    items.forEach((item, idx) => {
      item.setAttribute('draggable', 'true');

      item.addEventListener('dragstart', e => {
        _dragSrcIdx = idx;
        e.dataTransfer.effectAllowed = 'move';
        item.classList.add('dragging');
      });

      item.addEventListener('dragend', () => {
        item.classList.remove('dragging');
        items.forEach(i => i.classList.remove('drag-over'));
        _dragSrcIdx = null;
      });

      item.addEventListener('dragover', e => {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        items.forEach(i => i.classList.remove('drag-over'));
        item.classList.add('drag-over');
      });

      item.addEventListener('drop', e => {
        e.preventDefault();
        if (_dragSrcIdx !== null && _dragSrcIdx !== idx) {
          const newContent = reorderSectionsInText(_textarea.value, _dragSrcIdx, idx);
          _textarea.value = newContent;
          onContentChange(true);
        }
        _dragSrcIdx = null;
      });
    });
  }

  function reorderSectionsInText(content, fromIdx, toIdx) {
    const lines = content.split('\n');
    const sections = parseSections(content);
    if (fromIdx >= sections.length || toIdx >= sections.length) return content;

    const firstSectionLine = sections.length > 0 ? sections[0].lineStart : lines.length;
    const preamble = lines.slice(0, firstSectionLine).join('\n').trimEnd();

    const blocks = sections.map(s =>
      lines.slice(s.lineStart, s.lineEnd + 1).join('\n').trimEnd()
    );

    const reordered = [...blocks];
    const [removed] = reordered.splice(fromIdx, 1);
    reordered.splice(toIdx, 0, removed);

    return (preamble ? preamble + '\n\n' : '') + reordered.join('\n\n') + '\n';
  }

  // ── Color Swatches ─────────────────────────────────────────────────────

  function updateColorSwatches(colors) {
    if (!_swatches) return;
    if (colors.length === 0) {
      _swatches.innerHTML = '';
      return;
    }
    _swatches.innerHTML = colors.map(c =>
      `<div class="swatch-row" data-hex="${escHtml(c.hex)}" title="Click to copy">
        <div class="swatch-circle" style="background:${escHtml(c.hex)}"></div>
        <div class="swatch-info">
          <div class="swatch-label">${escHtml(c.label)}</div>
          <div class="swatch-hex">${escHtml(c.hex)}</div>
          ${c.description ? `<div class="swatch-desc">${escHtml(c.description)}</div>` : ''}
        </div>
        <span class="swatch-copy">copy</span>
      </div>`
    ).join('');

    _swatches.querySelectorAll('.swatch-row').forEach(row => {
      row.addEventListener('click', () => {
        const hex = row.dataset.hex;
        navigator.clipboard.writeText(hex).then(() => {
          const copyEl = row.querySelector('.swatch-copy');
          copyEl.textContent = 'copied!';
          copyEl.classList.add('swatch-copied');
          setTimeout(() => {
            copyEl.textContent = 'copy';
            copyEl.classList.remove('swatch-copied');
          }, 1500);
        });
      });
    });
  }

  // ── Preview ────────────────────────────────────────────────────────────

  function updatePreview(content) {
    if (!_preview) return;
    _preview.innerHTML = renderMarkdown(content);
  }

  // ── Status Bar ─────────────────────────────────────────────────────────

  function updateStatusBar(sections) {
    if (_wordCountEl) {
      const wc = wordCount(_textarea?.value || '');
      _wordCountEl.textContent = wc + ' word' + (wc !== 1 ? 's' : '');
    }
    if (_sectionCountEl) {
      const sc = sections.length;
      _sectionCountEl.textContent = sc + ' section' + (sc !== 1 ? 's' : '');
    }
  }

  // ── Scroll to Line ─────────────────────────────────────────────────────

  function scrollToLine(lineNum) {
    if (!_textarea) return;
    const lineHeight = 21;
    const paddingTop = 12;
    const targetScroll = lineNum * lineHeight + paddingTop - _textarea.clientHeight / 4;
    _textarea.scrollTop = Math.max(0, targetScroll);
    if (_lineNums) _lineNums.scrollTop = _textarea.scrollTop;

    // Move cursor to that line
    const lines = _textarea.value.split('\n');
    let pos = 0;
    for (let i = 0; i < lineNum && i < lines.length; i++) {
      pos += lines[i].length + 1;
    }
    _textarea.setSelectionRange(pos, pos);
    _textarea.focus();
  }

  // ── Keyboard Handlers ──────────────────────────────────────────────────

  function handleTab(e) {
    if (e.key !== 'Tab') return;
    e.preventDefault();
    const s = _textarea.selectionStart;
    const end = _textarea.selectionEnd;
    _textarea.value =
      _textarea.value.substring(0, s) + '  ' + _textarea.value.substring(end);
    _textarea.selectionStart = _textarea.selectionEnd = s + 2;
    onContentChange(false);
  }

  function handleBold(e) {
    if (!((e.ctrlKey || e.metaKey) && e.key === 'b')) return;
    e.preventDefault();
    const s = _textarea.selectionStart;
    const end = _textarea.selectionEnd;
    const selected = _textarea.value.substring(s, end);
    const wrapped = `**${selected || 'bold text'}**`;
    _textarea.value =
      _textarea.value.substring(0, s) + wrapped + _textarea.value.substring(end);
    if (selected) {
      _textarea.setSelectionRange(s, s + wrapped.length);
    } else {
      _textarea.setSelectionRange(s + 2, s + wrapped.length - 2);
    }
    onContentChange(false);
  }

  function handleAutoIndent(e) {
    if (e.key !== 'Enter') return;
    const s = _textarea.selectionStart;
    const val = _textarea.value;
    const lineStart = val.lastIndexOf('\n', s - 1) + 1;
    const currentLine = val.substring(lineStart, s);
    const listMatch = currentLine.match(/^(\s*)([-*+]|\d+\.)\s+/);
    if (!listMatch) return;
    e.preventDefault();
    const prefix = listMatch[0];
    _textarea.value = val.substring(0, s) + '\n' + prefix + val.substring(s);
    _textarea.selectionStart = _textarea.selectionEnd = s + 1 + prefix.length;
    onContentChange(false);
  }

  // ── Master Update ──────────────────────────────────────────────────────

  function onContentChange(immediate = false) {
    updateLineNumbers();
    const content = _textarea.value;
    const sections = parseSections(content);
    const colors = extractColors(content);

    updateNavigator(sections);
    updateColorSwatches(colors);
    updateStatusBar(sections);

    // Debounced preview
    clearTimeout(_previewTimer);
    _previewTimer = setTimeout(() => updatePreview(content), immediate ? 0 : 300);

    if (_onChangeCallback) {
      _onChangeCallback({
        wordCount: wordCount(content),
        sectionCount: sections.length,
        colorCount: colors.length,
        isEmpty: wordCount(content) < 15,
      });
    }

    // Live token count update
    if (typeof onEditorInput === 'function') {
      onEditorInput(content);
    }

    // Auto-save: 30 s of inactivity
    clearTimeout(_autoSaveTimer);
    _autoSaveTimer = setTimeout(() => {
      document.dispatchEvent(new CustomEvent('editor:autosave'));
    }, 30000);
  }

  // ── Public API ─────────────────────────────────────────────────────────

  function setup(textarea, onChange) {
    _textarea = textarea;
    _lineNums = document.getElementById('line-numbers');
    _preview = document.getElementById('preview-content');
    _nav = document.getElementById('section-nav');
    _swatches = document.getElementById('color-swatches');
    _wordCountEl = document.getElementById('word-count-el');
    _sectionCountEl = document.getElementById('section-count-el');
    _onChangeCallback = onChange;

    _textarea.addEventListener('input', () => onContentChange(false));
    _textarea.addEventListener('keydown', e => {
      handleTab(e);
      handleBold(e);
      handleAutoIndent(e);
      if ((e.ctrlKey || e.metaKey) && e.key === 's') {
        e.preventDefault();
        document.dispatchEvent(new CustomEvent('editor:save'));
      }
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'P') {
        e.preventDefault();
        document.dispatchEvent(new CustomEvent('editor:togglePreview'));
      }
    });
    _textarea.addEventListener('click', highlightCurrentSection);
    _textarea.addEventListener('keyup', highlightCurrentSection);
    _textarea.addEventListener('scroll', () => {
      if (_lineNums) _lineNums.scrollTop = _textarea.scrollTop;
    });
  }

  function setContent(text) {
    if (!_textarea) return;
    _textarea.value = text;
    onContentChange(true);
  }

  function getContent() {
    return _textarea ? _textarea.value : '';
  }

  return { setup, setContent, getContent, parseSections, extractColors, renderMarkdown, scrollToLine, wordCount };
})();

// ── Alpine Component ────────────────────────────────────────────────────────

function _truncate(s, n) { return s.length > n ? s.slice(0, n) + '…' : s; }

function _timeAgo(ts) {
  if (!ts) return '';
  const diff = Math.floor((Date.now() - new Date(ts)) / 1000);
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

function editorApp() {
  return {
    // State
    slug: '',
    phaseId: '',
    phaseStatus: '',
    isDirty: false,
    saving: false,
    saveError: '',
    commitModal: false,
    commitMessage: '',
    activeTab: 'preview',
    colorCount: 0,
    isEmpty: true,
    lastSaved: null,
    previewHidden: false,

    // Version info
    headHash: '',
    headMessage: '',
    commitCount: 0,
    headContent: null,
    isUncommitted: false,
    _uncommittedTimer: null,
    _quickHistoryLoaded: false,

    // Handoff modal
    showQuickHandoff: false,

    // Branch state
    currentBranch: 'main',
    editorBranches: [],
    branchDropdownOpen: false,
    showNewBranchInline: false,
    newBranchName: '',
    mergeInProgress: false,
    mergeState: {},

    // Review state
    reviewDropdownOpen: false,
    reviewModal: false,
    reviewLoading: false,
    reviewAction: 'enhance',
    reviewInstructions: '',
    reviewTargetReduction: '',
    reviewDesignFramework: '',
    reviewApiKey: '',
    reviewApiKeyInput: '',
    reviewError: '',
    reviewCostEstimate: '',
    reviewHistoryItems: [],
    reviewTotalCostInr: '0.00',
    _reviewAbortController: null,

    get lastSavedText() {
      if (!this.lastSaved) return 'Not saved';
      const diff = Math.round((Date.now() - this.lastSaved) / 1000);
      if (diff < 10) return 'Saved just now';
      if (diff < 60) return `Saved ${diff}s ago`;
      if (diff < 3600) return `Saved ${Math.round(diff / 60)}m ago`;
      return 'Saved';
    },

    get isLocked() { return this.phaseStatus === 'locked'; },
    get isCompleted() { return this.phaseStatus === 'completed'; },

    init() {
      this.slug = SLUG;
      this.phaseId = PHASE_ID;
      this.phaseStatus = PHASE_STATUS_INIT;

      const textarea = document.getElementById('editor-textarea');
      Editor.setup(textarea, ({ wordCount, sectionCount, colorCount, isEmpty }) => {
        this.colorCount = colorCount;
        this.isEmpty = isEmpty;
        this.isDirty = true;
        this._checkUncommitted();
        this.$nextTick(() => {});
      });

      if (PROMPT_RAW) {
        Editor.setContent(PROMPT_RAW);
        this.isEmpty = Editor.wordCount(PROMPT_RAW) < 15;
        this.isDirty = false;
      }

      // Load version info and branches
      this.loadVersionInfo();
      this.loadEditorBranches();
      this.checkMergeState();

      // Load review API key from localStorage
      this.reviewApiKey = getApiKey();

      // Initialize token counter
      if (typeof initTokenCounter === 'function') {
        initTokenCounter(SLUG, PHASE_ID);
      }

      // Listen for keyboard save shortcut
      document.addEventListener('editor:save', () => {
        if (!this.isLocked) this.saveOnly();
      });

      // Listen for auto-save
      document.addEventListener('editor:autosave', () => {
        if (!this.isLocked && this.isDirty) this.saveOnly();
      });

      // Listen for preview toggle
      document.addEventListener('editor:togglePreview', () => {
        this.previewHidden = !this.previewHidden;
        document.querySelector('.preview-panel')?.classList.toggle('hidden', this.previewHidden);
      });

      // Ctrl+Shift+S → Save & Commit
      document.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'S') {
          e.preventDefault();
          if (!this.isLocked) this.openCommitModal();
        }
      });

      // Tick lastSavedText every 10 s to keep the "X min ago" fresh
      setInterval(() => { this.$nextTick(() => {}); }, 10000);
    },

    async loadVersionInfo() {
      try {
        const res = await fetch(`/api/projects/${this.slug}/phases/${this.phaseId}/commits?limit=1`);
        if (!res.ok) return;
        const data = await res.json();
        this.commitCount = data.total_count;
        this.headHash = data.current_head || '';
        if (data.commits.length > 0) {
          const msg = data.commits[0].message || '';
          this.headMessage = msg.length > 40 ? msg.slice(0, 40) + '…' : msg;
        }
        if (this.headHash) {
          const cr = await fetch(`/api/projects/${this.slug}/commits/${this.headHash}/content`);
          if (cr.ok) {
            const cd = await cr.json();
            this.headContent = cd.content;
            this._checkUncommitted();
          }
        }
      } catch (_) {}
    },

    _checkUncommitted() {
      clearTimeout(this._uncommittedTimer);
      this._uncommittedTimer = setTimeout(() => {
        if (this.headContent === null) {
          this.isUncommitted = false;
        } else {
          this.isUncommitted = Editor.getContent() !== this.headContent;
        }
      }, 800);
    },

    async loadQuickHistory() {
      if (this._quickHistoryLoaded) return;
      const container = document.getElementById('quick-history-list');
      if (!container) return;
      try {
        const res = await fetch(`/api/projects/${this.slug}/phases/${this.phaseId}/commits?limit=5`);
        if (!res.ok) return;
        const data = await res.json();
        if (data.commits.length === 0) {
          container.innerHTML = '<div style="padding:12px;font-size:12px;color:var(--text-secondary)">No commits yet.</div>';
          return;
        }
        container.innerHTML = data.commits.map(c => `
          <div class="quick-history-item">
            <span class="commit-hash" style="font-size:11px">${c.hash}</span>
            <span class="quick-history-msg" title="${(c.message||'').replace(/"/g,'&quot;')}">${_truncate(c.message || 'No message', 38)}</span>
            <span class="quick-history-time">${_timeAgo(c.created_at)}</span>
          </div>`).join('');
        this._quickHistoryLoaded = true;
      } catch (_) {}
    },

    async saveOnly() {
      await this._doSave(null, false);
    },

    openCommitModal() {
      this.branchDropdownOpen = false;
      this.commitMessage = '';
      this.saveError = '';
      this.commitModal = true;
      this.$nextTick(() => {
        document.querySelector('.modal input[type=text]')?.focus();
      });
    },

    async saveWithCommit() {
      await this._doSave(this.commitMessage.trim() || null, true);
      this.commitModal = false;
    },

    async _doSave(commitMessage, shouldCommit = false) {
      this.saving = true;
      this.saveError = '';
      try {
        const body = {
          content: Editor.getContent(),
          should_commit: shouldCommit,
        };
        if (commitMessage) body.commit_message = commitMessage;

        const res = await fetch(`/api/projects/${this.slug}/phases/${this.phaseId}/prompt`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });

        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || 'Save failed');
        }

        const data = await res.json();
        this.phaseStatus = data.phase_status;
        this.lastSaved = Date.now();
        this.isDirty = false;

        // Update version info if a commit was created
        if (data.commit) {
          this.commitCount += (this.headHash ? 1 : 1);
          this.headHash = data.commit.hash;
          const msg = data.commit.message || '';
          this.headMessage = msg.length > 40 ? msg.slice(0, 40) + '…' : msg;
          this.headContent = Editor.getContent();
          this.isUncommitted = false;
          this._quickHistoryLoaded = false;
          if (this.activeTab === 'history') this.loadQuickHistory();
        }

        // Refresh full token count after save (recalculates context + deps)
        if (typeof loadFullTokenCount === 'function') {
          loadFullTokenCount();
        }
      } catch (e) {
        this.saveError = e.message;
      } finally {
        this.saving = false;
      }
    },

    async applyTemplate(templateType) {
      if (!templateType || this.isLocked) return;
      const res = await fetch(
        `/api/projects/${this.slug}/phases/${this.phaseId}/prompt/template`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ template_type: templateType }),
        }
      );
      if (res.ok) {
        const data = await res.json();
        Editor.setContent(data.raw);
        this.isDirty = true;
        this.isEmpty = false;
      }
    },

    async injectContext() {
      if (this.isLocked) return;
      const res = await fetch(
        `/api/projects/${this.slug}/phases/${this.phaseId}/prompt/inject-context`,
        { method: 'POST' }
      );
      if (res.ok) {
        const data = await res.json();
        Editor.setContent(data.raw);
        this.isDirty = true;
      }
    },

    async reopenPhase() {
      const res = await fetch(
        `/api/projects/${this.slug}/phases/${this.phaseId}/status`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ status: 'in_progress' }),
        }
      );
      if (res.ok) this.phaseStatus = 'in_progress';
    },

    async loadEditorBranches() {
      try {
        const res = await fetch(`/api/projects/${this.slug}/phases/${this.phaseId}/branches`);
        if (!res.ok) return;
        const branches = await res.json();
        this.editorBranches = branches;
        const current = branches.find(b => b.is_current);
        if (current) this.currentBranch = current.name;
      } catch (_) {}
    },

    async switchBranch(branchName) {
      if (branchName === this.currentBranch) { this.branchDropdownOpen = false; return; }
      if (this.isDirty) {
        if (!confirm(`Switch to branch "${branchName}"?\n\nUnsaved changes will be lost. Commit first to keep them.`)) return;
      }
      try {
        const res = await fetch(
          `/api/projects/${this.slug}/phases/${this.phaseId}/branches/${encodeURIComponent(branchName)}/switch`,
          { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ force: true }) }
        );
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === 'switched') {
          this.branchDropdownOpen = false;
          // Reload page to get fresh content
          window.location.reload();
        }
      } catch (_) {}
    },

    async createEditorBranch() {
      if (!this.newBranchName.trim()) return;
      try {
        const res = await fetch(`/api/projects/${this.slug}/branches`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: this.newBranchName.trim(),
            phase_id: this.phaseId,
            from_branch: this.currentBranch,
          }),
        });
        if (!res.ok) {
          const err = await res.json();
          alert(err.detail || 'Failed to create branch');
          return;
        }
        const br = await res.json();
        this.showNewBranchInline = false;
        this.newBranchName = '';
        await this.loadEditorBranches();
        await this.switchBranch(br.name);
      } catch (_) {}
    },

    async checkMergeState() {
      try {
        const res = await fetch(`/api/projects/${this.slug}/phases/${this.phaseId}/merge/state`);
        if (!res.ok) return;
        const state = await res.json();
        if (state && state.status === 'in_progress') {
          this.mergeInProgress = true;
          this.mergeState = state;
        }
      } catch (_) {}
    },

    async abortEditorMerge() {
      if (!confirm('Abort the in-progress merge?')) return;
      try {
        await fetch(`/api/projects/${this.slug}/phases/${this.phaseId}/merge/abort`, { method: 'POST' });
        this.mergeInProgress = false;
        this.mergeState = {};
      } catch (_) {}
    },

    // ── Review methods ──────────────────────────────────────────────────────

    openReviewModal(action) {
      this.reviewAction = action;
      this.reviewInstructions = '';
      this.reviewTargetReduction = '';
      this.reviewDesignFramework = '';
      this.reviewError = '';
      this.reviewApiKey = getApiKey();
      this.reviewApiKeyInput = '';
      this.reviewModal = true;

      // Estimate cost from current prompt token count (reads DOM element set by token.js)
      const promptTokEl = document.getElementById('token-prompt-count');
      const promptTokText = promptTokEl ? promptTokEl.textContent : '';
      const promptTok = parseInt(promptTokText.replace(/[^0-9]/g, '')) || 0;
      if (promptTok > 0 && typeof estimateReviewCost === 'function') {
        const est = estimateReviewCost(promptTok, action);
        this.reviewCostEstimate = `${est.inr_low}–${est.inr_high}`;
      } else {
        this.reviewCostEstimate = '';
      }
    },

    reviewInstructionsPlaceholder() {
      return {
        enhance:   'e.g. Focus on error handling and accessibility',
        optimize:  'e.g. Preserve all color values and layout specs',
        'detail-ui': 'e.g. Use Material 3 color system, dark theme',
      }[this.reviewAction] || '';
    },

    async startReview() {
      const apiKey = this.reviewApiKey || this.reviewApiKeyInput.trim();
      if (!apiKey) {
        this.reviewError = 'Please enter your Claude API key.';
        return;
      }
      if (this.reviewApiKeyInput.trim()) {
        setApiKey(this.reviewApiKeyInput.trim());
        this.reviewApiKey = this.reviewApiKeyInput.trim();
      }

      this.reviewModal   = false;
      this.reviewLoading = true;
      this.reviewError   = '';

      const config = {
        apiKey:          apiKey,
        instructions:    this.reviewInstructions.trim() || null,
        targetReduction: this.reviewTargetReduction || null,
        designFramework: this.reviewDesignFramework.trim() || null,
      };

      try {
        await startReviewAction(this.slug, this.phaseId, this.reviewAction, config);
        // startReviewAction navigates away on success; if we reach here something went wrong
      } catch (e) {
        this.reviewLoading = false;
        this.reviewModal   = true;
        this.reviewError   = e.message;
      }
    },

    cancelReview() {
      if (this._reviewAbortController) {
        this._reviewAbortController.abort();
        this._reviewAbortController = null;
      }
      this.reviewLoading = false;
    },

    async loadReviewHistory() {
      try {
        const res = await fetch(
          `/api/projects/${this.slug}/review/history?phase_id=${this.phaseId}`
        );
        if (!res.ok) return;
        const items = await res.json();
        this.reviewHistoryItems = items;
        const total = items.reduce((s, i) => s + (i.cost_usd || 0), 0);
        this.reviewTotalCostInr = (total * 84).toFixed(2);
      } catch (_) {}
    },

    formatReviewTime(isoStr) {
      if (!isoStr) return '';
      const diff = Math.round((Date.now() - new Date(isoStr)) / 1000);
      if (diff < 60)  return `${diff}s ago`;
      if (diff < 3600) return `${Math.round(diff / 60)}m ago`;
      if (diff < 86400) return `${Math.round(diff / 3600)}h ago`;
      return `${Math.round(diff / 86400)}d ago`;
    },
  };
}
