let rawGraphData = null;
let currentView = "force";
let networkView = null;
let timelineView = null;

document.addEventListener("DOMContentLoaded", async () => {
  Sidebar.init();

  window.highlightNode = (id) => {
    if (networkView && currentView === "force") networkView.highlight(id);
  };
  window.resetHighlight = () => {
    if (networkView && currentView === "force") networkView.resetHighlight();
  };

  try {
    const res = await fetch("data/citation_graph.json");
    rawGraphData = await res.json();
  } catch (err) {
    console.warn("Could not load local data/citation_graph.json, using fallback sample", err);
    rawGraphData = {
      nodes: [{ id: "seed", label: "Preprint Seed (2026)", title: "Phonon Database", year: 2026, citations: 0, hop: 0, cluster: 0 }],
      links: [],
      clusters: [{ id: 0, name: "Core", color: "#e63946" }]
    };
  }

  renderLegend(rawGraphData.clusters);
  setupEvents();
  switchView("force");
});

function renderLegend(clusters) {
  const panel = document.getElementById("legend-panel");
  if (!panel || !clusters) return;
  panel.innerHTML = "<h4 style='margin-bottom:6px;font-size:0.85rem;'>Research Clusters</h4>";
  clusters.forEach(c => {
    const div = document.createElement("div");
    div.className = "legend-item";
    div.innerHTML = `<span class="legend-color" style="background:${c.color}"></span><span>${c.name}</span>`;
    panel.appendChild(div);
  });
}

function switchView(viewType) {
  currentView = viewType;
  const svg = document.getElementById("viz-svg");
  const filters = getCurrentFilters();

  if (viewType === "force") {
    document.getElementById("btn-force").classList.add("active");
    document.getElementById("btn-timeline").classList.remove("active");
    networkView = new NetworkView(svg, rawGraphData);
    networkView.setFilters(filters);
  } else {
    document.getElementById("btn-timeline").classList.add("active");
    document.getElementById("btn-force").classList.remove("active");
    timelineView = new TimelineView(svg, rawGraphData);
    timelineView.setFilters(filters);
  }
}

function getCurrentFilters() {
  const coupling = document.getElementById("chk-coupling").checked;
  const direct = document.getElementById("chk-direct").checked;
  const minYear = parseInt(document.getElementById("slider-year").value, 10);
  return { coupling, direct, minYear };
}

function applyFilters() {
  const filters = getCurrentFilters();
  if (currentView === "force" && networkView) {
    networkView.setFilters(filters);
  } else if (currentView === "timeline" && timelineView) {
    timelineView.setFilters(filters);
  }
}

function setupEvents() {
  document.getElementById("btn-force").addEventListener("click", () => switchView("force"));
  document.getElementById("btn-timeline").addEventListener("click", () => switchView("timeline"));
  document.getElementById("btn-reset").addEventListener("click", () => switchView(currentView));

  document.getElementById("chk-coupling").addEventListener("change", applyFilters);
  document.getElementById("chk-direct").addEventListener("change", applyFilters);

  const slider = document.getElementById("slider-year");
  const lbl = document.getElementById("lbl-year");
  slider.addEventListener("input", (e) => {
    lbl.textContent = e.target.value;
    applyFilters();
  });

  document.getElementById("search-input").addEventListener("input", (e) => {
    const q = e.target.value.toLowerCase().trim();
    if (!q) {
      if (networkView) networkView.resetHighlight();
      return;
    }
    const match = rawGraphData.nodes.find(n =>
      (n.title && n.title.toLowerCase().includes(q)) ||
      (n.authors && n.authors.toLowerCase().includes(q)) ||
      (n.label && n.label.toLowerCase().includes(q)) ||
      (n.concepts && n.concepts.some(c => c.toLowerCase().includes(q)))
    );
    if (match && networkView) {
      networkView.highlight(match.id);
      Sidebar.showPaper(match, rawGraphData.links, rawGraphData.nodes);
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
    a.download = "phonon_citation_network.svg";
    a.click();
    URL.revokeObjectURL(url);
  });
}
