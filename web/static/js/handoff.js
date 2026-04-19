// ── Handoff page Alpine component ─────────────────────────────────────────────
function handoffApp(slug, existingHandoffId) {
  return {
    slug,
    handoffId: existingHandoffId || null,

    // Form state
    triggerReason: 'token_limit',
    activePhaseId: '',
    activeTask: '',
    notes: '',
    model: 'claude-sonnet-4-6',
    includeCompleted: true,

    // UI state
    loading: false,
    previewing: false,
    generating: false,
    activeTab: 'transition',
    resumableVersion: 'full',
    view: 'create',   // 'create' | 'result' | 'sessions'

    // Data
    phases: [],
    handoff: null,
    handoffs: [],
    timeline: [],
    preview: null,

    async init() {
      await this.loadPhases();
      await this.loadHandoffs();

      if (this.handoffId) {
        await this.loadHandoff(this.handoffId);
        this.view = 'result';
      }

      // Check URL for sessions view
      if (window.location.pathname.endsWith('/sessions')) {
        await this.loadTimeline();
        this.view = 'sessions';
      }
    },

    async loadPhases() {
      try {
        const r = await fetch(`/api/projects/${this.slug}`);
        const data = await r.json();
        this.phases = data.phases || [];
        if (!this.activePhaseId && this.phases.length) {
          const inProgress = this.phases.find(p => p.status === 'in_progress');
          this.activePhaseId = inProgress ? inProgress.id : '';
        }
      } catch (e) { /* ignore */ }
    },

    async loadHandoffs() {
      try {
        const r = await fetch(`/api/projects/${this.slug}/handoffs`);
        this.handoffs = await r.json();
      } catch (e) { this.handoffs = []; }
    },

    async loadHandoff(id) {
      try {
        const r = await fetch(`/api/projects/${this.slug}/handoff/${id}`);
        this.handoff = await r.json();
        this.handoffId = id;
      } catch (e) { /* ignore */ }
    },

    async loadTimeline() {
      try {
        const r = await fetch(`/api/projects/${this.slug}/sessions/timeline`);
        this.timeline = await r.json();
      } catch (e) { this.timeline = []; }
    },

    async previewHandoff() {
      this.previewing = true;
      try {
        const params = new URLSearchParams({
          active_phase_id: this.activePhaseId || '',
          active_task: this.activeTask || '',
          model: this.model,
          include_completed_summaries: this.includeCompleted,
        });
        const r = await fetch(`/api/projects/${this.slug}/handoff/preview?${params}`);
        this.preview = await r.json();
        this.view = 'preview';
      } catch (e) {
        this.showToast('Preview failed: ' + e.message, 'error');
      } finally {
        this.previewing = false;
      }
    },

    async generateHandoff() {
      this.generating = true;
      try {
        const r = await fetch(`/api/projects/${this.slug}/handoff`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            trigger_reason: this.triggerReason,
            active_phase_id: this.activePhaseId || null,
            active_task: this.activeTask || null,
            notes: this.notes || null,
            model: this.model,
            include_completed_summaries: this.includeCompleted,
          }),
        });
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || 'Generation failed');

        this.handoff = data;
        this.handoffId = data.handoff_id;
        this.view = 'result';
        this.activeTab = 'transition';
        await this.loadHandoffs();

        // Update URL
        history.pushState({}, '', `/project/${this.slug}/handoff/${this.handoffId}`);
        this.showToast('Handoff generated successfully', 'success');
      } catch (e) {
        this.showToast('Error: ' + e.message, 'error');
      } finally {
        this.generating = false;
      }
    },

    // ── Computed helpers ──────────────────────────────────────────────────
    get transitionDoc() {
      if (this.view === 'preview' && this.preview) return this.preview.transition?.document || '';
      if (this.handoff) return this.handoff.transition?.document || this.handoff.transition_doc || '';
      return '';
    },

    get resumableFull() {
      if (this.view === 'preview' && this.preview) return this.preview.resumable_full?.prompt || '';
      if (this.handoff) return this.handoff.resumable_full?.prompt || this.handoff.resumable_prompt || '';
      return '';
    },

    get resumableCompact() {
      if (this.view === 'preview' && this.preview) return this.preview.resumable_compact?.prompt || '';
      if (this.handoff) return this.handoff.resumable_compact?.prompt || '';
      return '';
    },

    get activeResumable() {
      return this.resumableVersion === 'compact' ? this.resumableCompact : this.resumableFull;
    },

    get summaryStats() {
      const src = this.view === 'preview' ? this.preview : this.handoff;
      if (!src) return null;
      const stats = src.transition?.stats || {};
      const full = src.resumable_full || {};
      const compact = src.resumable_compact || {};
      return {
        total: stats.total_phases || '?',
        completed: stats.completed || 0,
        inProgress: stats.in_progress || 0,
        transitionTokens: src.transition?.token_count || src.transition_tokens || 0,
        fullTokens: full.token_count || src.resumable_tokens || 0,
        compactTokens: compact.token_count || 0,
        fullCostInr: full.cost_estimate_inr || 0,
        compactCostInr: compact.cost_estimate_inr || 0,
        reason: src.trigger_reason || this.triggerReason,
        activePhase: src.resumable_full?.active_phase || this.activePhaseId || '—',
      };
    },

    formatReason(r) {
      return {
        token_limit: 'Token limit reached',
        agent_switch: 'Switching agent',
        manual: 'Manual checkpoint',
        session_end: 'Session ended',
      }[r] || r;
    },

    formatDate(ts) {
      if (!ts) return '—';
      try {
        return new Date(ts).toLocaleString('en-IN', {
          month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
        });
      } catch { return ts; }
    },

    // ── Copy/export ───────────────────────────────────────────────────────
    async copyText(text, label) {
      try {
        await navigator.clipboard.writeText(text);
        this.showToast(`${label} copied! Paste into your new agent session.`, 'success');
      } catch (e) {
        this.showToast('Copy failed — please select and copy manually', 'error');
      }
    },

    copyTransition() { this.copyText(this.transitionDoc, 'Transition document'); },
    copyResumableFull() { this.copyText(this.resumableFull, 'Full resumable prompt'); },
    copyResumableCompact() { this.copyText(this.resumableCompact, 'Compact resumable prompt'); },
    copyActiveResumable() { this.copyText(this.activeResumable, 'Resumable prompt'); },

    exportTransition() {
      if (!this.handoffId) return;
      window.open(`/api/projects/${this.slug}/handoff/${this.handoffId}/export/transition.md`);
    },
    exportResumable() {
      if (!this.handoffId) return;
      window.open(`/api/projects/${this.slug}/handoff/${this.handoffId}/export/resumable.md`);
    },

    // ── Toast ─────────────────────────────────────────────────────────────
    toastMsg: '',
    toastType: '',
    toastVisible: false,
    _toastTimer: null,
    showToast(msg, type = 'success') {
      this.toastMsg = msg;
      this.toastType = type;
      this.toastVisible = true;
      clearTimeout(this._toastTimer);
      this._toastTimer = setTimeout(() => { this.toastVisible = false; }, 3000);
    },

    // ── Navigation ────────────────────────────────────────────────────────
    goCreate() {
      this.view = 'create';
      this.preview = null;
      history.pushState({}, '', `/project/${this.slug}/handoff`);
    },

    goSessions() {
      this.view = 'sessions';
      this.loadTimeline();
      history.pushState({}, '', `/project/${this.slug}/sessions`);
    },

    viewHandoff(id) {
      this.loadHandoff(id).then(() => {
        this.view = 'result';
        history.pushState({}, '', `/project/${this.slug}/handoff/${id}`);
      });
    },

    durationLabel(mins) {
      if (mins === null || mins === undefined) return 'ongoing';
      if (mins < 60) return `${mins}m`;
      return `${Math.floor(mins / 60)}h ${mins % 60}m`;
    },
  };
}

// ── Quick handoff modal (used from editor) ────────────────────────────────────
function quickHandoffModal(slug, phaseId, phaseName) {
  return {
    slug,
    phaseId,
    phaseName,
    activeTask: '',
    loading: false,
    show: true,

    async generateAndCopy() {
      this.loading = true;
      try {
        const r = await fetch(`/api/projects/${this.slug}/handoff`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            trigger_reason: 'token_limit',
            active_phase_id: this.phaseId,
            active_task: this.activeTask || null,
            model: 'claude-sonnet-4-6',
          }),
        });
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || 'Failed');

        const prompt = data.resumable_full?.prompt || '';
        await navigator.clipboard.writeText(prompt);
        this.show = false;
        showHandoffToast('Resumable prompt copied! Paste into your new agent.');
      } catch (e) {
        alert('Error: ' + e.message);
      } finally {
        this.loading = false;
      }
    },

    openFullHandoff() {
      window.location.href = `/project/${this.slug}/handoff`;
    },
  };
}

function showHandoffToast(msg) {
  const el = document.createElement('div');
  el.className = 'handoff-toast success';
  el.textContent = '✓ ' + msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

// ── Quick resume button (project detail) ──────────────────────────────────────
async function quickResume(slug) {
  try {
    const r = await fetch(`/api/projects/${slug}/resume`);
    const data = await r.json();
    await navigator.clipboard.writeText(data.prompt || '');
    showHandoffToast('Resume prompt copied! Paste into your new agent.');
  } catch (e) {
    alert('Failed to generate resume prompt: ' + e.message);
  }
}
