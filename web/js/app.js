let normalizedData = null;
let viewGraphData = null;
let currentView = "force";
let networkView = null;
let timelineView = null;
let defaultMaxNodes = 300;
let defaultMaxEdges = 1500;

document.addEventListener("DOMContentLoaded", async () => {
  Sidebar.init();

  window.highlightNode = (id) => {
    if (networkView && currentView === "force") networkView.highlight(id);
  };
  window.resetHighlight = () => {
    if (networkView && currentView === "force") networkView.resetHighlight();
  };

  setupEvents();
  setupDragAndDrop();

  // Check optional server metadata for default view budget
  try {
    const metaRes = await fetch("/api/meta");
    if (metaRes.ok) {
      const meta = await metaRes.json();
      if (meta.web_max_nodes) defaultMaxNodes = meta.web_max_nodes;
      if (meta.web_max_edges) defaultMaxEdges = meta.web_max_edges;
      const slider = document.getElementById("slider-max-nodes");
      const lbl = document.getElementById("lbl-max-nodes");
      if (slider && lbl) {
        slider.max = String(Math.max(800, defaultMaxNodes));
        slider.value = String(defaultMaxNodes);
        lbl.textContent = String(defaultMaxNodes);
      }
    }
  } catch (_) {
    // Running standalone via file:// or without /api/meta
  }

  // Try mounted /api/graph.json first, then legacy data/citation_graph.json
  const loaded = await tryFetchGraph("/api/graph.json") || await tryFetchGraph("data/citation_graph.json");
  if (!loaded) {
    showEmptyState();
  }
});

async function tryFetchGraph(url) {
  try {
    const res = await fetch(url);
    if (!res.ok) return false;
    const raw = await res.json();
    if (!raw || raw.error) return false;
    loadGraphJson(raw);
    return true;
  } catch (_) {
    return false;
  }
}

function showEmptyState() {
  const badge = document.getElementById("dataset-badge");
  if (badge) badge.textContent = "No dataset loaded";
  const prompt = document.getElementById("empty-canvas-prompt");
  if (prompt) prompt.classList.remove("hidden");
}

function loadGraphJson(rawJson) {
  const prompt = document.getElementById("empty-canvas-prompt");
  if (prompt) prompt.classList.add("hidden");

  normalizedData = GraphAdapter.normalize(rawJson);

  // Sync dynamic year slider bounds from dataset
  const years = normalizedData.nodes.map((n) => n.year).filter((y) => typeof y === "number" && y > 1800);
  const minY = years.length ? Math.min(...years) : 1960;
  const maxY = years.length ? Math.max(...years) : new Date().getFullYear();
  const yearSlider = document.getElementById("slider-year");
  const yearLbl = document.getElementById("lbl-year");
  if (yearSlider && yearLbl) {
    yearSlider.min = String(minY);
    yearSlider.max = String(Math.max(minY + 1, maxY));
    yearSlider.value = String(minY);
    yearLbl.textContent = String(minY);
  }

  populateSeedSelector(normalizedData.seeds);
  Sidebar.clearSelection();
  rebuildAndRender();
}

function populateSeedSelector(seeds) {
  const select = document.getElementById("select-seed");
  if (!select) return;
  select.innerHTML = `<option value="all">All Seeds (${seeds.length})</option>`;
  seeds.forEach((s) => {
    const opt = document.createElement("option");
    opt.value = s.id;
    const titleShort = (s.label || s.title || s.id).slice(0, 36);
    opt.textContent = `★ ${titleShort}`;
    select.appendChild(opt);
  });

  const sharedChk = document.getElementById("chk-shared");
  if (sharedChk) {
    sharedChk.checked = false;
    sharedChk.disabled = seeds.length < 2;
  }
}

function getViewOptions() {
  const maxNodes = parseInt(document.getElementById("slider-max-nodes").value, 10) || defaultMaxNodes;
  const seedFilter = document.getElementById("select-seed").value || "all";
  const onlyShared = document.getElementById("chk-shared").checked;
  return {
    maxNodes,
    maxEdges: Math.max(defaultMaxEdges, maxNodes * 5),
    seedFilter,
    onlyShared,
  };
}

function getCurrentFilters() {
  const coupling = document.getElementById("chk-coupling").checked;
  const direct = document.getElementById("chk-direct").checked;
  const minYear = parseInt(document.getElementById("slider-year").value, 10);
  return { coupling, direct, minYear };
}

function rebuildAndRender() {
  if (!normalizedData) return;
  viewGraphData = GraphAdapter.buildViewGraph(normalizedData, getViewOptions());
  updateHeaderBadge(viewGraphData);
  renderLegend(viewGraphData.clusters, viewGraphData.seeds.length);
  switchView(currentView);
}

function updateHeaderBadge(vData) {
  const badge = document.getElementById("dataset-badge");
  if (!badge) return;
  const prunedNote = vData.pruned ? `Showing ${vData.nodes.length} / ${vData.totalPapers}` : `${vData.nodes.length}`;
  badge.textContent = `${prunedNote} papers · ${vData.seeds.length} seed${vData.seeds.length === 1 ? "" : "s"} (v${vData.schemaVersion})`;
}

function renderLegend(clusters, seedCount) {
  const panel = document.getElementById("legend-panel");
  if (!panel) return;
  panel.innerHTML = "<h4 style='margin-bottom:6px;font-size:0.82rem;'>Legend &amp; Clusters</h4>";

  const seedItem = document.createElement("div");
  seedItem.className = "legend-item";
  seedItem.innerHTML = `<span class="legend-color legend-seed"></span><span>Seed Paper (${seedCount})</span>`;
  panel.appendChild(seedItem);

  if (seedCount >= 2) {
    const sharedItem = document.createElement("div");
    sharedItem.className = "legend-item";
    sharedItem.innerHTML = `<span class="legend-color legend-shared"></span><span>Shared Co-Cited Ref (2+ Seeds)</span>`;
    panel.appendChild(sharedItem);
  }

  (clusters || []).slice(0, 8).forEach((c) => {
    const div = document.createElement("div");
    div.className = "legend-item";
    div.innerHTML = `<span class="legend-color" style="background:${c.color}"></span><span>${c.name}</span>`;
    panel.appendChild(div);
  });
}

function switchView(viewType) {
  currentView = viewType;
  if (!viewGraphData) return;
  const svg = document.getElementById("viz-svg");
  const filters = getCurrentFilters();

  if (viewType === "force") {
    document.getElementById("btn-force").classList.add("active");
    document.getElementById("btn-timeline").classList.remove("active");
    networkView = new NetworkView(svg, viewGraphData);
    networkView.setFilters(filters);
  } else {
    document.getElementById("btn-timeline").classList.add("active");
    document.getElementById("btn-force").classList.remove("active");
    timelineView = new TimelineView(svg, viewGraphData);
    timelineView.setFilters(filters);
  }
}

function applyFilters() {
  if (!viewGraphData) return;
  const filters = getCurrentFilters();
  if (currentView === "force" && networkView) {
    networkView.setFilters(filters);
  } else if (currentView === "timeline" && timelineView) {
    timelineView.setFilters(filters);
  }
}

function handleFileSelection(file) {
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (ev) => {
    try {
      const parsed = JSON.parse(ev.target.result);
      loadGraphJson(parsed);
    } catch (err) {
      alert(`Failed to parse JSON file: ${err.message}`);
    }
  };
  reader.readAsText(file, "utf-8");
}

function setupDragAndDrop() {
  const dropZone = document.getElementById("drop-zone");
  const overlay = document.getElementById("drop-overlay");
  if (!dropZone || !overlay) return;

  ["dragenter", "dragover"].forEach((evt) => {
    dropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      overlay.classList.remove("hidden");
    });
  });

  ["dragleave", "drop"].forEach((evt) => {
    dropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (evt === "drop" || e.target === overlay) {
        overlay.classList.add("hidden");
      }
    });
  });

  dropZone.addEventListener("drop", (e) => {
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) handleFileSelection(file);
  });
}

function setupEvents() {
  const fileInput = document.getElementById("file-input");
  const triggerPicker = () => fileInput && fileInput.click();
  document.getElementById("btn-load-json").addEventListener("click", triggerPicker);
  const emptyLoadBtn = document.getElementById("btn-empty-load");
  if (emptyLoadBtn) emptyLoadBtn.addEventListener("click", triggerPicker);
  if (fileInput) {
    fileInput.addEventListener("change", (e) => {
      const f = e.target.files && e.target.files[0];
      if (f) handleFileSelection(f);
      e.target.value = "";
    });
  }

  document.getElementById("btn-force").addEventListener("click", () => switchView("force"));
  document.getElementById("btn-timeline").addEventListener("click", () => switchView("timeline"));
  document.getElementById("btn-reset").addEventListener("click", () => rebuildAndRender());

  document.getElementById("select-seed").addEventListener("change", rebuildAndRender);
  document.getElementById("chk-shared").addEventListener("change", rebuildAndRender);

  const budgetSlider = document.getElementById("slider-max-nodes");
  const budgetLbl = document.getElementById("lbl-max-nodes");
  budgetSlider.addEventListener("input", (e) => {
    budgetLbl.textContent = e.target.value;
  });
  budgetSlider.addEventListener("change", rebuildAndRender);

  document.getElementById("chk-coupling").addEventListener("change", applyFilters);
  document.getElementById("chk-direct").addEventListener("change", applyFilters);

  const slider = document.getElementById("slider-year");
  const lbl = document.getElementById("lbl-year");
  slider.addEventListener("input", (e) => {
    lbl.textContent = e.target.value;
    applyFilters();
  });

  document.getElementById("search-input").addEventListener("input", (e) => {
    if (!viewGraphData) return;
    const q = e.target.value.toLowerCase().trim();
    if (!q) {
      if (networkView) networkView.resetHighlight();
      return;
    }
    const match = viewGraphData.nodes.find((n) =>
      (n.title && n.title.toLowerCase().includes(q)) ||
      (n.authors && n.authors.toLowerCase().includes(q)) ||
      (n.label && n.label.toLowerCase().includes(q)) ||
      (n.doi && n.doi.toLowerCase().includes(q)) ||
      (n.concepts && n.concepts.some((c) => c.toLowerCase().includes(q)))
    );
    if (match) {
      if (networkView && currentView === "force") networkView.highlight(match.id);
      Sidebar.showPaper(match, viewGraphData.links, viewGraphData.nodes, viewGraphData.seeds.length);
    }
  });

  document.getElementById("btn-export-svg").addEventListener("click", () => {
    const svgEl = document.getElementById("viz-svg");
    const serializer = new XMLSerializer();
    let source = serializer.serializeToString(svgEl);
    if (!source.match(/^<svg[^>]+xmlns="http\:\/\/www\.w3\.org\/2000\/svg"/)) {
      source = source.replace(/^<svg/, '<svg xmlns="http://www.w3.org/2000/svg"');
    }
    const blob = new Blob([source], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "literature_citation_network.svg";
    a.click();
    URL.revokeObjectURL(url);
  });
}
