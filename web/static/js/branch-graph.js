/* ── Branch Graph Visualization Engine ──────────────────────────────────── */

const BranchGraph = (() => {
  const LANE_WIDTH  = 30;
  const NODE_R      = 6;
  const ROW_HEIGHT  = 50;
  const LANE_COLORS = [
    'var(--accent-blue)',
    'var(--accent-purple)',
    'var(--accent-green)',
    'var(--accent-orange)',
    'var(--accent-red)',
  ];

  function _laneColor(idx) {
    return LANE_COLORS[idx % LANE_COLORS.length];
  }

  /* Build graph data from a flat commit list (newest first). */
  function buildGraph(commits) {
    const lanes = {};   // branch -> lane index
    let nextLane = 0;

    // Assign lanes: main always gets lane 0
    commits.forEach(c => {
      if (!(c.branch in lanes)) {
        if (c.branch === 'main') {
          lanes[c.branch] = 0;
          if (nextLane === 0) nextLane = 1;
        } else {
          if (nextLane === 0) nextLane = 1; // reserve 0 for main
          lanes[c.branch] = nextLane++;
        }
      }
    });
    // Ensure main is in lanes even if no commit uses it
    if (!('main' in lanes)) lanes['main'] = 0;

    const totalLanes = Math.max(Object.keys(lanes).length, 1);
    const nodes = commits.map((c, idx) => ({
      hash:            c.hash,
      lane:            lanes[c.branch] ?? 0,
      branch:          c.branch,
      message:         c.message,
      created_at:      c.created_at,
      parent_hash:     c.parent_hash,
      merge_parent:    c.merge_parent_hash,
      is_merge:        !!c.merge_parent_hash,
      tags:            c.tags || [],
      row:             idx,
    }));

    // Build hash→node map for edge lookup
    const nodeMap = {};
    nodes.forEach(n => { nodeMap[n.hash] = n; });

    // Build edges
    const edges = [];
    nodes.forEach(n => {
      if (n.parent_hash && nodeMap[n.parent_hash]) {
        edges.push({ from: n, to: nodeMap[n.parent_hash], is_merge_edge: false });
      }
      if (n.merge_parent && nodeMap[n.merge_parent]) {
        edges.push({ from: n, to: nodeMap[n.merge_parent], is_merge_edge: true });
      }
    });

    return { nodes, edges, lanes, totalLanes, nodeMap };
  }

  /* Render graph into a container element. Returns click handler registrar. */
  function render(container, graphData, currentHead, onNodeClick) {
    const { nodes, edges, lanes, totalLanes } = graphData;
    if (nodes.length === 0) {
      container.innerHTML = '<div class="history-empty"><div class="history-empty-desc">No commits yet.</div></div>';
      return;
    }

    const svgWidth  = totalLanes * LANE_WIDTH + 20;
    const svgHeight = nodes.length * ROW_HEIGHT;

    // Node position helpers
    function nx(lane) { return lane * LANE_WIDTH + LANE_WIDTH / 2 + 10; }
    function ny(row)  { return row * ROW_HEIGHT + ROW_HEIGHT / 2; }

    // Build SVG
    let svg = `<svg width="${svgWidth}" height="${svgHeight}" style="overflow:visible;flex-shrink:0">
      <defs>
        ${LANE_COLORS.map((c, i) => `<marker id="arr${i}" markerWidth="6" markerHeight="6" refX="3" refY="3" orient="auto">
          <circle cx="3" cy="3" r="2" fill="${c}" opacity="0.6"/>
        </marker>`).join('')}
      </defs>`;

    // Draw lane background lines
    Object.entries(lanes).forEach(([branch, lane]) => {
      const x = nx(lane);
      const color = _laneColor(lane);
      const firstRow = nodes.find(n => n.branch === branch)?.row ?? 0;
      const lastRow  = [...nodes].reverse().find(n => n.branch === branch)?.row ?? nodes.length - 1;
      if (firstRow < lastRow) {
        svg += `<line x1="${x}" y1="${ny(firstRow)}" x2="${x}" y2="${ny(lastRow)}"
                      stroke="${color}" stroke-width="1.5" stroke-opacity="0.25" stroke-dasharray="3,3"/>`;
      }
    });

    // Draw edges
    edges.forEach(e => {
      const x1 = nx(e.from.lane), y1 = ny(e.from.row);
      const x2 = nx(e.to.lane),   y2 = ny(e.to.row);
      const color = _laneColor(e.from.lane);
      if (e.from.lane === e.to.lane) {
        svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"
                      stroke="${color}" stroke-width="2" stroke-opacity="0.7"
                      ${e.is_merge_edge ? 'stroke-dasharray="4,3"' : ''}/>`;
      } else {
        const cx1 = x1, cy1 = (y1 + y2) / 2;
        const cx2 = x2, cy2 = (y1 + y2) / 2;
        svg += `<path d="M${x1},${y1} C${cx1},${cy1} ${cx2},${cy2} ${x2},${y2}"
                      stroke="${color}" stroke-width="2" stroke-opacity="0.7" fill="none"
                      ${e.is_merge_edge ? 'stroke-dasharray="4,3"' : ''}/>`;
      }
    });

    // Draw nodes
    nodes.forEach(n => {
      const x = nx(n.lane), y = ny(n.row);
      const color = _laneColor(n.lane);
      const isHead = n.hash === currentHead;
      const r = n.is_merge ? NODE_R + 2 : NODE_R;

      if (isHead) {
        svg += `<circle cx="${x}" cy="${y}" r="${r + 3}" fill="${color}" opacity="0.18"/>`;
      }
      svg += `<circle cx="${x}" cy="${y}" r="${r}"
                      fill="${isHead ? color : 'var(--bg-primary)'}"
                      stroke="${color}" stroke-width="2"
                      class="graph-svg-node" data-hash="${n.hash}"
                      style="cursor:pointer"/>`;

      if (n.tags && n.tags.length) {
        svg += `<circle cx="${x + r}" cy="${y - r}" r="4" fill="var(--accent-orange)" stroke="var(--bg-primary)" stroke-width="1"/>`;
      }
    });

    svg += '</svg>';

    // Build rows HTML
    const rows = nodes.map(n => {
      const color = _laneColor(lanes[n.branch] ?? 0);
      const isHead = n.hash === currentHead;
      const tags = (n.tags || []).map(t =>
        `<span class="tag-badge" style="font-size:10px">🏷 ${escHtml(t)}</span>`
      ).join('');
      const msgClass = n.message && /^(Initial commit|Minor changes|Added |Removed |Modified |Rolled back|Merge )/.test(n.message) ? 'auto-generated' : '';
      const branchLabel = `<span class="branch-label ${n.branch === 'main' ? 'main' : 'feature'}" style="font-size:10px;padding:1px 5px;border-radius:3px;margin-left:4px">${escHtml(n.branch)}</span>`;
      return `
        <div class="graph-node-row${isHead ? ' head-row' : ''}" data-hash="${escHtml(n.hash)}"
             style="height:${ROW_HEIGHT}px;display:flex;align-items:center;padding:0 8px 0 4px;cursor:pointer;transition:background 0.1s"
             onmouseover="this.style.background='var(--bg-secondary)'"
             onmouseout="this.style.background=''"
        >
          <div style="width:${svgWidth}px;flex-shrink:0"></div>
          <div style="display:flex;flex-direction:column;gap:2px;min-width:0">
            <div style="display:flex;align-items:center;gap:6px">
              <span class="commit-hash" style="color:${color}">${escHtml(n.hash)}</span>
              <span class="commit-message ${msgClass}" style="font-size:12px">${escHtml(_trunc(n.message || 'No message', 70))}</span>
              ${isHead ? `<span style="font-size:10px;padding:1px 5px;border-radius:3px;background:rgba(88,166,255,0.15);color:var(--accent-blue)">HEAD</span>` : ''}
              ${branchLabel}
            </div>
            <div style="display:flex;align-items:center;gap:8px">
              <span class="commit-time" style="font-size:11px">${_timeAgo(n.created_at)}</span>
              ${n.is_merge ? '<span style="font-size:10px;color:var(--text-secondary)">⑃ merge</span>' : ''}
              ${tags}
            </div>
          </div>
        </div>`;
    }).join('');

    // Compose: SVG positioned absolutely, rows in normal flow
    container.innerHTML = `
      <div class="graph-timeline" style="position:relative">
        <div style="position:absolute;top:0;left:0;pointer-events:none">${svg}</div>
        <div style="padding-left:${svgWidth}px">${rows}</div>
      </div>`;

    // Wire click handlers
    container.querySelectorAll('.graph-node-row').forEach(el => {
      el.addEventListener('click', () => onNodeClick(el.dataset.hash));
    });
    container.querySelectorAll('.graph-svg-node').forEach(el => {
      el.addEventListener('click', () => onNodeClick(el.dataset.hash));
    });
  }

  function _trunc(s, n) { return s.length > n ? s.slice(0, n) + '…' : s; }

  function _timeAgo(ts) {
    if (!ts) return '';
    const diff = Math.floor((Date.now() - new Date(ts)) / 1000);
    if (diff < 60) return 'just now';
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    return `${Math.floor(diff / 86400)}d ago`;
  }

  return { buildGraph, render };
})();
