/* ── Utilities ────────────────────────────────────────────────────────────── */

function escHtml(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/* ── mergeApp Alpine Component ────────────────────────────────────────────── */

function mergeApp() {
  return {
    slug: SLUG,
    phaseId: PHASE_ID,
    phaseName: PHASE_NAME,

    // Branch selection form
    branches: INIT_BRANCHES || [],
    formSource: SOURCE_BRANCH || '',
    formTarget: TARGET_BRANCH || 'main',
    previewing: false,

    // Merge state
    mergeStarted: false,
    mergeComplete: false,
    loading: false,
    completing: false,
    errorMsg: '',
    showAbortConfirm: false,

    sourceBranch: SOURCE_BRANCH || '',
    targetBranch: TARGET_BRANCH || 'main',
    preview: null,

    // Conflicts
    conflicts: [],
    conflictCount: 0,
    autoResolvedCount: 0,
    currentConflictIdx: 0,
    resolutions: {},           // { conflict_id: content }
    currentResolutionText: '',

    // Merge commit message
    commitMessage: '',

    // Auto-save timer
    _saveTimer: null,

    init() {
      if (INIT_BRANCHES && INIT_BRANCHES.length) {
        this.branches = INIT_BRANCHES;
      }
      if (SOURCE_BRANCH) {
        this.sourceBranch = SOURCE_BRANCH;
        this.formSource = SOURCE_BRANCH;
      }
      if (TARGET_BRANCH) {
        this.targetBranch = TARGET_BRANCH;
        this.formTarget = TARGET_BRANCH;
      }

      if (INIT_PREVIEW) {
        this._applyPreview(INIT_PREVIEW);
      } else if (SOURCE_BRANCH && TARGET_BRANCH) {
        this.loadPreview();
      } else {
        // Check for in-progress merge state
        this._loadMergeState();
      }

      this.commitMessage = this.sourceBranch && this.targetBranch
        ? `Merge '${this.sourceBranch}' into '${this.targetBranch}'`
        : '';
    },

    async _loadMergeState() {
      try {
        const url = this.phaseId
          ? `/api/projects/${this.slug}/phases/${this.phaseId}/merge/state`
          : `/api/projects/${this.slug}/merge/state`;
        const res = await fetch(url);
        if (!res.ok) return;
        const state = await res.json();
        if (state.status === 'in_progress') {
          this.sourceBranch = state.source_branch;
          this.targetBranch = state.target_branch;
          this.commitMessage = `Merge '${state.source_branch}' into '${state.target_branch}'`;
          // Re-load preview to get fresh conflict data
          await this.loadPreview();
          // Restore previous resolutions from state
          const savedConflicts = state.conflicts || [];
          savedConflicts.forEach(c => {
            if (c.resolved && c.resolution) {
              this.resolutions[c.id] = c.resolution;
            }
          });
          this._renderCurrentConflict();
        }
      } catch (_) {}
    },

    async loadPreview() {
      this.previewing = true;
      this.errorMsg = '';
      const src = this.formSource || this.sourceBranch;
      const tgt = this.formTarget || this.targetBranch;
      if (!src || !tgt || src === tgt) {
        this.errorMsg = 'Source and target branches must be different';
        this.previewing = false;
        return;
      }
      try {
        const url = this.phaseId
          ? `/api/projects/${this.slug}/phases/${this.phaseId}/merge/preview?source=${encodeURIComponent(src)}&target=${encodeURIComponent(tgt)}`
          : `/api/projects/${this.slug}/merge/preview?source=${encodeURIComponent(src)}&target=${encodeURIComponent(tgt)}`;
        const res = await fetch(url);
        if (!res.ok) {
          const err = await res.json();
          throw new Error(err.detail || 'Preview failed');
        }
        const data = await res.json();
        this.sourceBranch = src;
        this.targetBranch = tgt;
        this.commitMessage = `Merge '${src}' into '${tgt}'`;
        this._applyPreview(data);
      } catch (e) {
        this.errorMsg = e.message;
      } finally {
        this.previewing = false;
      }
    },

    _applyPreview(data) {
      this.preview = data;
      this.conflicts = data.conflicts || [];
      this.conflictCount = data.conflict_count || 0;
      this.autoResolvedCount = data.auto_resolved_count || 0;
      this.mergeStarted = true;
      this.resolutions = {};
      this.currentConflictIdx = 0;
      this.currentResolutionText = '';

      this.$nextTick(() => {
        if (this.conflictCount > 0) {
          this._renderCurrentConflict();
        }
      });
    },

    // ── Conflict Navigation ────────────────────────────────────────────────

    get currentConflictId() {
      return this.conflicts[this.currentConflictIdx]?.id;
    },

    get pendingCount() {
      return this.conflicts.filter(c => this.resolutions[c.id] === undefined).length;
    },

    get canComplete() {
      return this.pendingCount === 0;
    },

    goToConflict(idx) {
      this._saveCurrentResolution();
      this.currentConflictIdx = idx;
      const c = this.conflicts[idx];
      this.currentResolutionText = this.resolutions[c.id] ?? c.target_content ?? '';
      this.$nextTick(() => this._renderCurrentConflict());
    },

    nextConflict() {
      if (this.currentConflictIdx < this.conflictCount - 1) {
        this.goToConflict(this.currentConflictIdx + 1);
      }
    },

    prevConflict() {
      if (this.currentConflictIdx > 0) {
        this.goToConflict(this.currentConflictIdx - 1);
      }
    },

    _saveCurrentResolution() {
      const c = this.conflicts[this.currentConflictIdx];
      if (!c) return;
      if (this.currentResolutionText.trim()) {
        this.resolutions[c.id] = this.currentResolutionText;
      }
    },

    // ── Three-pane Rendering ──────────────────────────────────────────────

    _renderCurrentConflict() {
      const c = this.conflicts[this.currentConflictIdx];
      if (!c) return;

      this._renderPane('pane-source-content', c.source_content, 'conflict-source');
      this._renderPane('pane-base-content',   c.base_content,   'conflict-base');
      this._renderPane('pane-target-content', c.target_content, 'conflict-target');

      // Set current resolution text
      this.currentResolutionText = this.resolutions[c.id] ?? c.target_content ?? '';
    },

    _renderPane(containerId, content, lineClass) {
      const el = document.getElementById(containerId);
      if (!el) return;
      const lines = (content || '').split('\n');
      el.innerHTML = lines.map((line, i) =>
        `<div class="merge-line ${lineClass}">
           <span class="merge-line-num">${i + 1}</span>
           <span class="merge-line-text">${escHtml(line)}</span>
         </div>`
      ).join('');
    },

    // ── Quick Actions ─────────────────────────────────────────────────────

    acceptSource() {
      const c = this.conflicts[this.currentConflictIdx];
      if (!c) return;
      this.currentResolutionText = c.source_content;
      this.resolutions[c.id] = c.source_content;
      this._scheduleAutoSave();
    },

    acceptTarget() {
      const c = this.conflicts[this.currentConflictIdx];
      if (!c) return;
      this.currentResolutionText = c.target_content;
      this.resolutions[c.id] = c.target_content;
      this._scheduleAutoSave();
    },

    acceptBoth() {
      const c = this.conflicts[this.currentConflictIdx];
      if (!c) return;
      const combined = (c.source_content || '') + (c.target_content || '');
      this.currentResolutionText = combined;
      this.resolutions[c.id] = combined;
      this._scheduleAutoSave();
    },

    clearResult() {
      this.currentResolutionText = '';
      const c = this.conflicts[this.currentConflictIdx];
      if (c) delete this.resolutions[c.id];
    },

    onResultInput() {
      const c = this.conflicts[this.currentConflictIdx];
      if (!c) return;
      if (this.currentResolutionText.trim()) {
        this.resolutions[c.id] = this.currentResolutionText;
      } else {
        delete this.resolutions[c.id];
      }
      this._scheduleAutoSave();
    },

    // ── Auto-save ─────────────────────────────────────────────────────────

    _scheduleAutoSave() {
      clearTimeout(this._saveTimer);
      this._saveTimer = setTimeout(() => this._persistResolutions(), 5000);
    },

    async _persistResolutions() {
      if (!this.mergeStarted || this.mergeComplete) return;
      try {
        const updatedConflicts = this.conflicts.map(c => ({
          ...c,
          resolved: this.resolutions[c.id] !== undefined,
          resolution: this.resolutions[c.id] ?? null,
        }));
        const url = this.phaseId
          ? `/api/projects/${this.slug}/phases/${this.phaseId}/merge/resolve`
          : `/api/projects/${this.slug}/merge/resolve`;
        await fetch(url, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            source_branch: this.sourceBranch,
            target_branch: this.targetBranch,
            conflicts: updatedConflicts,
            resolved_content: null,
          }),
        });
      } catch (_) {}
    },

    // ── Complete Merge ────────────────────────────────────────────────────

    async completeMerge() {
      this._saveCurrentResolution();
      this.completing = true;
      this.errorMsg = '';
      try {
        let resolvedContent = null;

        if (this.conflictCount > 0) {
          // Build full resolved content by substituting resolutions into merged content
          resolvedContent = this._buildResolvedContent();
          if (resolvedContent === null) {
            throw new Error('Some conflicts are still unresolved');
          }
        }

        const url = this.phaseId
          ? `/api/projects/${this.slug}/phases/${this.phaseId}/merge`
          : `/api/projects/${this.slug}/merge`;

        const res = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            source_branch: this.sourceBranch,
            target_branch: this.targetBranch,
            resolved_content: resolvedContent,
            message: this.commitMessage.trim() || null,
          }),
        });

        if (!res.ok) {
          const err = await res.json();
          throw new Error(err.detail || 'Merge failed');
        }

        this.mergeComplete = true;
      } catch (e) {
        this.errorMsg = e.message;
      } finally {
        this.completing = false;
      }
    },

    _buildResolvedContent() {
      // Start with the auto-merged content from preview
      let content = this.preview?.merged_content || '';

      // Replace conflict markers with resolutions
      for (const c of this.conflicts) {
        if (this.resolutions[c.id] === undefined) return null;

        const marker = `<<<<<<< SOURCE\n${c.source_content}=======\n${c.target_content}>>>>>>> TARGET\n`;
        const resolution = this.resolutions[c.id];
        content = content.replace(marker, resolution);
      }
      return content;
    },

    // ── Abort ─────────────────────────────────────────────────────────────

    async abortMerge() {
      try {
        const url = this.phaseId
          ? `/api/projects/${this.slug}/phases/${this.phaseId}/merge/abort`
          : `/api/projects/${this.slug}/merge/abort`;
        await fetch(url, { method: 'POST' });
      } catch (_) {}
      this.showAbortConfirm = false;
      const back = this.phaseId
        ? `/project/${this.slug}/phase/${this.phaseId}/history`
        : `/project/${this.slug}`;
      window.location.href = back;
    },
  };
}
