// ── Constants (mirrors token.js) ──────────────────────────────────────────────
const REVIEW_MODELS = {
  "claude-sonnet-4-6": { input_price_per_mtok: 3.00, output_price_per_mtok: 15.00 },
};
const REVIEW_USD_TO_INR = 84.0;
const API_KEY_STORAGE   = 'pm_claude_api_key';
const REVIEW_CACHE_KEY  = 'pm_review_result';

// ── API key helpers ───────────────────────────────────────────────────────────
function getApiKey()       { return localStorage.getItem(API_KEY_STORAGE) || ''; }
function setApiKey(k)      { localStorage.setItem(API_KEY_STORAGE, k.trim()); }

// ── Cost estimation ───────────────────────────────────────────────────────────
function estimateReviewCost(promptTokens, action) {
  const multipliers = {
    'enhance':   { input: 1.4, output: 1.6 },
    'optimize':  { input: 1.3, output: 0.8 },
    'detail-ui': { input: 1.4, output: 2.2 },
  };
  const m = multipliers[action] || multipliers['enhance'];
  const model = REVIEW_MODELS['claude-sonnet-4-6'];
  const estIn  = promptTokens * m.input;
  const estOut = promptTokens * m.output;
  const usd = (estIn / 1e6) * model.input_price_per_mtok
            + (estOut / 1e6) * model.output_price_per_mtok;
  const inr = usd * REVIEW_USD_TO_INR;
  return {
    usd: usd.toFixed(4),
    inr_low:  (inr * 0.6).toFixed(2),
    inr_high: (inr * 1.5).toFixed(2),
    inr_mid:  inr.toFixed(2),
  };
}

// ── Simple line-diff renderer ─────────────────────────────────────────────────
function escHtml(s) {
  return (s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function computeLineDiff(aLines, bLines) {
  // Returns array of {type: 'equal'|'add'|'remove', line: string} for each side
  const aSet = new Set(aLines);
  const bSet = new Set(bLines);

  // Use LCS via simple DP for small arrays (prompts typically <500 lines)
  const la = aLines.length, lb = bLines.length;
  // Limit for perf
  if (la > 300 || lb > 300) {
    return {
      orig: aLines.map(l => ({ type: bSet.has(l) ? 'equal' : 'remove', line: l })),
      impr: bLines.map(l => ({ type: aSet.has(l) ? 'equal' : 'add',    line: l })),
    };
  }

  // Build LCS table
  const dp = Array.from({ length: la + 1 }, () => new Array(lb + 1).fill(0));
  for (let i = 1; i <= la; i++)
    for (let j = 1; j <= lb; j++)
      dp[i][j] = aLines[i-1] === bLines[j-1]
        ? dp[i-1][j-1] + 1
        : Math.max(dp[i-1][j], dp[i][j-1]);

  // Trace back
  const origOut = [], imprOut = [];
  let i = la, j = lb;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && aLines[i-1] === bLines[j-1]) {
      origOut.unshift({ type: 'equal',  line: aLines[i-1] });
      imprOut.unshift({ type: 'equal',  line: bLines[j-1] });
      i--; j--;
    } else if (j > 0 && (i === 0 || dp[i][j-1] >= dp[i-1][j])) {
      origOut.unshift({ type: 'blank',  line: '' });
      imprOut.unshift({ type: 'add',    line: bLines[j-1] });
      j--;
    } else {
      origOut.unshift({ type: 'remove', line: aLines[i-1] });
      imprOut.unshift({ type: 'blank',  line: '' });
      i--;
    }
  }
  return { orig: origOut, impr: imprOut };
}

function renderDiffPane(lines) {
  return lines.map(({ type, line }) => {
    const cls = type === 'add'    ? ' class="diff-line-added"'
              : type === 'remove' ? ' class="diff-line-removed"'
              : '';
    return `<span${cls}>${escHtml(line)}\n</span>`;
  }).join('');
}

// ── Alpine review page component ──────────────────────────────────────────────
function reviewApp() {
  return {
    slug:     typeof SLUG     !== 'undefined' ? SLUG     : '',
    phaseId:  typeof PHASE_ID !== 'undefined' ? PHASE_ID : '',
    result:   null,
    error:    null,
    applying: false,
    sectionSelections: {},
    activeSection: null,
    commitMessage: '',

    init() {
      try {
        const raw = sessionStorage.getItem(REVIEW_CACHE_KEY);
        if (!raw) throw new Error('No review result found. Please start a review from the editor.');
        const cached = JSON.parse(raw);
        if (cached.slug !== this.slug || cached.phaseId !== this.phaseId) {
          throw new Error('Review result is for a different phase. Please re-run the review.');
        }
        this.result = cached.result;
        this._initSelections();
      } catch (e) {
        this.error = e.message;
      }
    },

    _initSelections() {
      const r = this.result;
      if (!r || !r.diff) return;
      r.diff.forEach(s => {
        this.sectionSelections[s.title] = s.status !== 'unchanged';
      });
      if (r.diff.length > 0) this.activeSection = r.diff[0].title;
      const action = r.action;
      const changed = r.diff.filter(s => s.status !== 'unchanged').length;
      this.commitMessage = `AI ${action.replace('_', ' ')}: ${changed} section${changed !== 1 ? 's' : ''} updated`;
    },

    get selectedCount() {
      return Object.values(this.sectionSelections).filter(Boolean).length;
    },
    get totalCount() {
      return Object.keys(this.sectionSelections).length;
    },

    improvedKey() {
      const map = { enhance: 'enhanced', optimize: 'optimized', detail_ui: 'detailed' };
      return map[this.result?.action] || 'improved';
    },
    improvedContent() {
      return this.result ? (this.result[this.improvedKey()] || '') : '';
    },

    actionLabel(action) {
      return { enhance: '🔧 Enhance', optimize: '⚡ Optimize', detail_ui: '🎨 Detail UI' }[action] || action;
    },

    improvedLabel() {
      return { enhance: 'Enhanced', optimize: 'Optimized', detail_ui: 'Detailed' }[this.result?.action] || 'Improved';
    },

    tokenDeltaClass() {
      const d = this.result?.token_delta ?? this.result?.tokens_saved ? -(this.result.tokens_saved) : 0;
      if (d > 0) return 'positive';
      if (d < 0) return 'negative';
      return 'zero';
    },

    tokenDeltaText() {
      if (!this.result) return '';
      const origKey = 'original_tokens';
      const orig = this.result[origKey] || 0;
      if (this.result.action === 'optimize') {
        const saved = this.result.tokens_saved || 0;
        const opt   = this.result.optimized_tokens || 0;
        return `${orig} → ${opt} (−${saved})`;
      }
      const impKey = this.result.action === 'enhance' ? 'enhanced_tokens' : 'detailed_tokens';
      const imp  = this.result[impKey] || 0;
      const delta = imp - orig;
      const sign = delta >= 0 ? '+' : '';
      return `${orig} → ${imp} (${sign}${delta})`;
    },

    activeSectionDiff() {
      if (!this.result || !this.activeSection) return null;
      return this.result.diff.find(s => s.title === this.activeSection) || null;
    },

    renderPane(origContent, imprContent, side) {
      const origLines = (origContent || '').split('\n');
      const imprLines = (imprContent || '').split('\n');
      if (!origContent && side === 'original') {
        return `<span style="color:var(--text-secondary);font-style:italic">(new section)</span>`;
      }
      if (!imprContent && side === 'improved') {
        return `<span style="color:var(--text-secondary);font-style:italic">(removed)</span>`;
      }
      const { orig, impr } = computeLineDiff(origLines, imprLines);
      return side === 'original' ? renderDiffPane(orig) : renderDiffPane(impr);
    },

    selectAll()     { Object.keys(this.sectionSelections).forEach(k => this.sectionSelections[k] = true); },
    deselectAll()   { Object.keys(this.sectionSelections).forEach(k => this.sectionSelections[k] = false); },
    selectModified() {
      this.result.diff.forEach(s => {
        this.sectionSelections[s.title] = s.status !== 'unchanged';
      });
    },

    async _apply(mode) {
      this.applying = true;
      try {
        const body = {
          action:         this.result.action,
          mode,
          commit_message: this.commitMessage || undefined,
          review_id:      this.result.review_id,
        };
        if (mode === 'accept_all') {
          body.improved_content = this.improvedContent();
        } else if (mode === 'accept_sections') {
          body.improved_content = this.improvedContent();
          body.original_content = this.result.original;
          body.selections       = this.sectionSelections;
        }

        const resp = await fetch(
          `/api/projects/${this.slug}/phases/${this.phaseId}/review/apply`,
          {
            method:  'POST',
            headers: { 'Content-Type': 'application/json' },
            body:    JSON.stringify(body),
          }
        );
        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          throw new Error(err.detail || 'Apply failed');
        }
        sessionStorage.removeItem(REVIEW_CACHE_KEY);
        window.location.href = `/project/${this.slug}/phase/${this.phaseId}/edit`;
      } catch (e) {
        this.error = e.message;
        this.applying = false;
      }
    },

    async rejectAll() {
      if (!confirm('Discard all AI suggestions and return to editor?')) return;
      await this._apply('reject');
    },
    async acceptSelected() { await this._apply('accept_sections'); },
    async acceptAll()      { await this._apply('accept_all'); },
  };
}

// ── Editor-side review trigger ────────────────────────────────────────────────
// Called from editor.js when user picks an action.

async function startReviewAction(slug, phaseId, action, config) {
  // config = { instructions, targetReduction, designFramework, apiKey }
  const body = {};
  if (config.instructions)     body.instructions      = config.instructions;
  if (config.targetReduction)  body.target_reduction  = parseInt(config.targetReduction);
  if (config.designFramework)  body.design_framework  = config.designFramework;

  const endpointMap = { enhance: 'enhance', optimize: 'optimize', 'detail-ui': 'detail-ui' };
  const endpoint = endpointMap[action] || action;

  const resp = await fetch(
    `/api/projects/${slug}/phases/${phaseId}/review/${endpoint}`,
    {
      method:  'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Api-Key': config.apiKey,
      },
      body: JSON.stringify(body),
    }
  );

  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.detail || `Review failed (${resp.status})`);
  }

  const result = await resp.json();

  // Cache in sessionStorage so the review page can read it
  sessionStorage.setItem(REVIEW_CACHE_KEY, JSON.stringify({ slug, phaseId, result }));

  // Navigate to review page
  window.location.href = `/project/${slug}/phase/${phaseId}/review`;
}
