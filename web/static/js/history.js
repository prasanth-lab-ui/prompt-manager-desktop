/* ── Utilities ────────────────────────────────────────────────────────────── */

function timeAgo(ts) {
  if (!ts) return '';
  const diff = Math.floor((Date.now() - new Date(ts)) / 1000);
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  if (diff < 86400 * 30) return `${Math.floor(diff / 86400)}d ago`;
  return new Date(ts).toLocaleDateString();
}

function escHtml(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/* ── historyApp Alpine Component ─────────────────────────────────────────── */

function historyApp() {
  return {
    // Data
    slug: SLUG,
    phaseId: PHASE_ID,
    commits: [],
    totalCount: 0,
    hasMore: false,
    currentHead: null,
    loading: false,
    offset: 0,
    branch: 'main',

    // Branches
    branches: [],
    branchDropdownOpen: false,
    showNewBranchForm: false,
    newBranchName: '',
    newBranchError: '',
    creatingBranch: false,
    switchingBranch: false,

    // Merge dialog
    showMergeDialog: false,
    mergeSource: '',
    mergeTarget: 'main',

    // View state
    viewMode: 'list',
    compareMode: false,
    compareSelection: [],
    selectedCommit: null,

    // Detail panel state
    showContentModal: false,
    contentModalText: '',
    contentModalHash: '',
    showRollbackModal: false,
    rollbackTarget: null,
    rollingBack: false,
    rollbackError: '',
    showTagForm: false,
    tagInput: '',
    tagMsgInput: '',
    tagError: '',
    tagSubmitting: false,

    // Relative time ticker
    _ticker: null,

    init() {
      this.loadBranches();
      this.loadHistory();
      this._ticker = setInterval(() => this.$forceUpdate && this.$forceUpdate(), 30000);
    },

    destroy() { clearInterval(this._ticker); },

    // ── Branch management ─────────────────────────────────────────────────

    async loadBranches() {
      try {
        const res = await fetch(`/api/projects/${this.slug}/phases/${this.phaseId}/branches`);
        if (res.ok) {
          this.branches = await res.json();
          const current = this.branches.find(b => b.is_current);
          if (current) this.branch = current.name;
        }
      } catch (_) {}
    },

    async switchBranch(branchName) {
      if (branchName === this.branch) { this.branchDropdownOpen = false; return; }
      this.switchingBranch = true;
      try {
        const res = await fetch(
          `/api/projects/${this.slug}/phases/${this.phaseId}/branches/${encodeURIComponent(branchName)}/switch`,
          { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ force: false }) }
        );
        const data = await res.json();
        if (data.status === 'uncommitted_changes') {
          if (!confirm(data.message + '\n\nForce switch and discard changes?')) {
            return;
          }
          await fetch(
            `/api/projects/${this.slug}/phases/${this.phaseId}/branches/${encodeURIComponent(branchName)}/switch`,
            { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ force: true }) }
          );
        }
        this.branch = branchName;
        this.branchDropdownOpen = false;
        this.offset = 0;
        this.commits = [];
        await this.loadBranches();
        await this.loadHistory();
      } catch (_) {} finally {
        this.switchingBranch = false;
      }
    },

    async createBranch() {
      this.newBranchError = '';
      if (!this.newBranchName.trim()) return;
      this.creatingBranch = true;
      try {
        const res = await fetch(`/api/projects/${this.slug}/branches`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: this.newBranchName.trim(), phase_id: this.phaseId, from_branch: this.branch }),
        });
        if (!res.ok) {
          const err = await res.json();
          throw new Error(err.detail || 'Failed to create branch');
        }
        const br = await res.json();
        this.showNewBranchForm = false;
        this.newBranchName = '';
        await this.loadBranches();
        // Auto-switch to new branch
        await this.switchBranch(br.name);
      } catch (e) {
        this.newBranchError = e.message;
      } finally {
        this.creatingBranch = false;
      }
    },

    async deleteBranchPrompt(branchName) {
      if (!confirm(`Delete branch "${branchName}"?`)) return;
      try {
        const res = await fetch(
          `/api/projects/${this.slug}/phases/${this.phaseId}/branches/${encodeURIComponent(branchName)}`,
          { method: 'DELETE' }
        );
        if (res.status === 409) {
          const data = await res.json();
          if (confirm(data.detail?.message + '\n\nForce delete?')) {
            await fetch(
              `/api/projects/${this.slug}/phases/${this.phaseId}/branches/${encodeURIComponent(branchName)}?force=true`,
              { method: 'DELETE' }
            );
          }
        }
        await this.loadBranches();
      } catch (_) {}
    },

    navigateToMerge() {
      if (!this.mergeSource || !this.mergeTarget || this.mergeSource === this.mergeTarget) return;
      window.location.href = `/project/${this.slug}/phase/${this.phaseId}/merge?source=${encodeURIComponent(this.mergeSource)}&target=${encodeURIComponent(this.mergeTarget)}`;
    },

    // ── History loading ───────────────────────────────────────────────────

    async loadHistory(append = false) {
      this.loading = true;
      try {
        const res = await fetch(
          `/api/projects/${this.slug}/phases/${this.phaseId}/commits?branch=${this.branch}&limit=50&offset=${this.offset}`
        );
        if (!res.ok) return;
        const data = await res.json();
        if (append) {
          this.commits = [...this.commits, ...data.commits];
        } else {
          this.commits = data.commits;
        }
        this.totalCount = data.total_count;
        this.hasMore = data.has_more;
        this.currentHead = data.current_head;
        this.$nextTick(() => this._renderView());
      } finally {
        this.loading = false;
      }
    },

    async loadMore() {
      this.offset += 50;
      await this.loadHistory(true);
    },

    // ── View rendering ─────────────────────────────────────────────────────

    _renderView() {
      if (this.viewMode === 'list') {
        this._renderListView();
      } else {
        this._renderGraphView();
      }
    },

    switchView(mode) {
      this.viewMode = mode;
      this.$nextTick(() => this._renderView());
    },

    _renderListView() {
      const container = document.getElementById('commit-timeline');
      if (!container) return;
      if (this.commits.length === 0) {
        container.innerHTML = `
          <div class="history-empty">
            <div class="history-empty-icon">📂</div>
            <div class="history-empty-title">No commits yet</div>
            <div class="history-empty-desc">Save & Commit a prompt to start tracking history.</div>
          </div>`;
        return;
      }
      container.innerHTML = this.commits.map((c, idx) => this._commitNodeHTML(c, idx)).join('');
      container.querySelectorAll('.commit-node').forEach(el => {
        const hash = el.dataset.hash;
        el.addEventListener('click', (e) => {
          if (e.target.closest('.commit-compare-check') || e.target.closest('.tag-delete')) return;
          this.selectCommit(hash);
        });
      });
      container.querySelectorAll('.commit-compare-check').forEach(cb => {
        cb.addEventListener('change', () => this.toggleCompareSelect(cb.dataset.hash));
      });
      container.querySelectorAll('.tag-delete').forEach(btn => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          this.deleteTag(btn.dataset.tag);
        });
      });
    },

    _commitNodeHTML(c, idx) {
      const isHead = c.hash === this.currentHead;
      const isTagged = c.tags && c.tags.length > 0;
      const isSelected = this.selectedCommit && this.selectedCommit.hash === c.hash;
      const isChecked = this.compareSelection.includes(c.hash);
      const isMerge = !!c.merge_parent_hash;

      const dotClass = isHead ? 'head' : isTagged ? 'tagged' : '';
      const msgClass = c.message && this._looksAutoGenerated(c.message) ? 'auto-generated' : '';
      const nodeClass = [isSelected ? 'selected' : '', isChecked ? 'compare-checked' : ''].filter(Boolean).join(' ');

      const tags = (c.tags || []).map(t =>
        `<span class="tag-badge">🏷 ${escHtml(t)}<span class="tag-delete" data-tag="${escHtml(t)}">✕</span></span>`
      ).join('');

      const checkEl = `<input type="checkbox" class="commit-compare-check" data-hash="${escHtml(c.hash)}" ${isChecked ? 'checked' : ''}>`;

      const branchBadge = c.branch && c.branch !== 'main'
        ? `<span class="branch-name" style="font-size:10px;margin-left:4px">${escHtml(c.branch)}</span>`
        : '';

      const mergeBadge = isMerge
        ? `<span style="font-size:10px;color:var(--accent-purple);margin-left:4px">⑃ merge</span>`
        : '';

      return `
        <div class="commit-node ${nodeClass}" data-hash="${escHtml(c.hash)}">
          <div class="commit-dot ${dotClass}"></div>
          ${checkEl}
          <div class="commit-row">
            <div class="commit-main">
              <div class="commit-hash-msg">
                <span class="commit-hash">${escHtml(c.hash)}</span>
                <span class="commit-message ${msgClass}" title="${escHtml(c.message || '')}">${escHtml(this._truncate(c.message || 'No message', 80))}</span>
                ${isHead ? '<span class="branch-name" style="font-size:10px">HEAD</span>' : ''}
                ${branchBadge}
                ${mergeBadge}
              </div>
              <div class="commit-meta">
                <span class="commit-time">${timeAgo(c.created_at)}</span>
                ${c.token_count ? `<span class="commit-tokens">${c.token_count} tk</span>` : ''}
                ${tags}
              </div>
            </div>
          </div>
        </div>`;
    },

    _renderGraphView() {
      const container = document.getElementById('commit-timeline');
      if (!container) return;
      if (this.commits.length === 0) {
        container.innerHTML = `<div class="history-empty"><div class="history-empty-desc">No commits yet.</div></div>`;
        return;
      }
      const graphData = BranchGraph.buildGraph(this.commits);
      BranchGraph.render(container, graphData, this.currentHead, (hash) => this.selectCommit(hash));
    },

    // ── Selection & Compare ───────────────────────────────────────────────

    selectCommit(hash) {
      const commit = this.commits.find(c => c.hash === hash);
      if (!commit) return;
      this.selectedCommit = commit;
      this.showTagForm = false;
      this.tagInput = '';
      this.tagError = '';
      this.$nextTick(() => this._renderView());
    },

    toggleCompareMode() {
      this.compareMode = !this.compareMode;
      if (!this.compareMode) this.compareSelection = [];
      this.$nextTick(() => this._renderView());
    },

    toggleCompareSelect(hash) {
      const idx = this.compareSelection.indexOf(hash);
      if (idx >= 0) {
        this.compareSelection.splice(idx, 1);
      } else {
        if (this.compareSelection.length >= 2) this.compareSelection.shift();
        this.compareSelection.push(hash);
      }
      this.$nextTick(() => this._renderView());
    },

    compareSelected() {
      if (this.compareSelection.length < 2) return;
      const [a, b] = this.compareSelection;
      const idxA = this.commits.findIndex(c => c.hash === a);
      const idxB = this.commits.findIndex(c => c.hash === b);
      const [oldHash, newHash] = idxA > idxB ? [a, b] : [b, a];
      window.location.href = `/project/${this.slug}/diff?old=${oldHash}&new=${newHash}&phase_id=${this.phaseId}`;
    },

    // ── Commit actions ────────────────────────────────────────────────────

    diffWithPrevious() {
      if (!this.selectedCommit) return;
      if (!this.selectedCommit.parent_hash) return alert('This is the initial commit — no previous version.');
      window.location.href = `/project/${this.slug}/diff?old=${this.selectedCommit.parent_hash}&new=${this.selectedCommit.hash}&phase_id=${this.phaseId}`;
    },

    diffWithCurrent() {
      if (!this.selectedCommit) return;
      window.location.href = `/project/${this.slug}/diff?old=${this.selectedCommit.hash}&new=working&phase_id=${this.phaseId}`;
    },

    async viewContent() {
      if (!this.selectedCommit) return;
      try {
        const res = await fetch(`/api/projects/${this.slug}/commits/${this.selectedCommit.hash}/content`);
        if (!res.ok) return;
        const data = await res.json();
        this.contentModalText = data.content;
        this.contentModalHash = this.selectedCommit.hash;
        this.showContentModal = true;
      } catch (_) {}
    },

    showRollback() {
      if (!this.selectedCommit) return;
      this.rollbackTarget = this.selectedCommit;
      this.rollbackError = '';
      this.showRollbackModal = true;
    },

    async confirmRollback() {
      if (!this.rollbackTarget) return;
      this.rollingBack = true;
      this.rollbackError = '';
      try {
        const res = await fetch(
          `/api/projects/${this.slug}/phases/${this.phaseId}/rollback/${this.rollbackTarget.hash}`,
          { method: 'POST' }
        );
        if (!res.ok) {
          const err = await res.json();
          throw new Error(err.detail || 'Rollback failed');
        }
        this.showRollbackModal = false;
        window.location.href = `/project/${this.slug}/phase/${this.phaseId}/edit`;
      } catch (e) {
        this.rollbackError = e.message;
      } finally {
        this.rollingBack = false;
      }
    },

    // ── Tags ──────────────────────────────────────────────────────────────

    async submitTag() {
      if (!this.tagInput.trim() || !this.selectedCommit) return;
      this.tagSubmitting = true;
      this.tagError = '';
      try {
        const res = await fetch(`/api/projects/${this.slug}/tags`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            commit_hash: this.selectedCommit.hash,
            name: this.tagInput.trim(),
            message: this.tagMsgInput.trim() || null,
          }),
        });
        if (!res.ok) {
          const err = await res.json();
          throw new Error(err.detail || 'Tag creation failed');
        }
        this.offset = 0;
        this.showTagForm = false;
        this.tagInput = '';
        this.tagMsgInput = '';
        await this.loadHistory();
        const updated = this.commits.find(c => c.hash === this.selectedCommit.hash);
        if (updated) this.selectedCommit = updated;
      } catch (e) {
        this.tagError = e.message;
      } finally {
        this.tagSubmitting = false;
      }
    },

    async deleteTag(tagName) {
      if (!confirm(`Delete tag "${tagName}"?`)) return;
      await fetch(`/api/projects/${this.slug}/tags/${encodeURIComponent(tagName)}`, { method: 'DELETE' });
      this.offset = 0;
      await this.loadHistory();
      if (this.selectedCommit) {
        const updated = this.commits.find(c => c.hash === this.selectedCommit.hash);
        if (updated) this.selectedCommit = updated;
      }
    },

    // ── Helpers ───────────────────────────────────────────────────────────

    _truncate(s, n) { return s.length > n ? s.slice(0, n) + '…' : s; },

    _looksAutoGenerated(msg) {
      return /^(Initial commit|Minor changes|Added |Removed |Modified |Rolled back|Merge )/.test(msg);
    },

    get selectedCommitTags() {
      return this.selectedCommit ? (this.selectedCommit.tags || []) : [];
    },

    get canCompare() {
      return this.compareSelection.length === 2;
    },

    get currentBranchInfo() {
      return this.branches.find(b => b.name === this.branch) || { name: this.branch, commit_count: 0 };
    },

    timeAgo,
  };
}
