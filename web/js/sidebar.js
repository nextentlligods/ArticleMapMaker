const Sidebar = {
  init() {
    this.sidebar = document.getElementById("sidebar");
    this.emptyState = document.getElementById("sidebar-empty");
    this.content = document.getElementById("sidebar-content");
    this.closeBtn = document.getElementById("btn-close-sidebar");

    if (this.closeBtn) {
      this.closeBtn.addEventListener("click", () => this.clearSelection());
    }
  },

  showPaper(node, allLinks, allNodes, totalSeeds = 1) {
    if (!this.emptyState || !this.content) return;
    this.emptyState.classList.add("hidden");
    this.content.classList.remove("hidden");

    const badge = document.getElementById("paper-hop");
    badge.className = "paper-hop-badge";
    if (node.is_seed) {
      badge.classList.add("seed-badge");
      const srcHint = node.source_files && node.source_files.length ? ` · ${node.source_files[0].split(/[\\/]/).pop()}` : "";
      badge.textContent = `★ Seed Paper (Hop 0)${srcHint}`;
    } else if ((node.seed_citation_count || 0) >= 2) {
      badge.classList.add("shared-badge");
      badge.textContent = `Shared Reference · Cited by ${node.seed_citation_count}/${totalSeeds} Seeds`;
    } else {
      badge.textContent = `Reference (Hop ${node.hop ?? 1})`;
    }

    document.getElementById("paper-title").textContent = node.title || node.label || node.id;
    document.getElementById("paper-authors").textContent = node.authors || "Unknown Authors";
    document.getElementById("paper-venue").textContent = node.venue ? ` • ${node.venue}` : "";
    document.getElementById("paper-year").textContent = node.year ? ` • ${node.year}` : "";
    document.getElementById("paper-cites").textContent = (node.citations || 0).toLocaleString();
    document.getElementById("paper-degree").textContent = node.degree || 0;

    const conceptsEl = document.getElementById("paper-concepts");
    if (conceptsEl) {
      conceptsEl.innerHTML = "";
      (node.concepts || []).slice(0, 6).forEach((c) => {
        const span = document.createElement("span");
        span.className = "concept-tag";
        span.textContent = c;
        conceptsEl.appendChild(span);
      });
    }

    const doiLink = document.getElementById("link-doi");
    if (node.doi) {
      doiLink.href = node.doi.startsWith("http") ? node.doi : `https://doi.org/${node.doi}`;
      doiLink.style.display = "block";
    } else {
      doiLink.style.display = "none";
    }

    const scholarLink = document.getElementById("link-scholar");
    scholarLink.href = `https://scholar.google.com/scholar?q=${encodeURIComponent(node.title || node.label)}`;

    const relList = document.getElementById("relations-list");
    relList.innerHTML = "";
    const nodeById = new Map(allNodes.map((n) => [n.id, n]));
    const neighbors = [];

    allLinks.forEach((l) => {
      const srcId = typeof l.source === "object" ? l.source.id : l.source;
      const tgtId = typeof l.target === "object" ? l.target.id : l.target;
      if (srcId === node.id) {
        const tag =
          l.type === "bibliographic_coupling"
            ? "Coupled"
            : l.type === "seed_citation"
              ? "Seed → Seed"
              : "Cites →";
        neighbors.push({ id: tgtId, tag, priority: l.type === "bibliographic_coupling" ? 1 : 2 });
      } else if (tgtId === node.id) {
        const tag =
          l.type === "bibliographic_coupling"
            ? "Coupled"
            : l.type === "seed_citation"
              ? "Seed ← Seed"
              : "← Cited By";
        neighbors.push({ id: srcId, tag, priority: l.type === "bibliographic_coupling" ? 1 : 3 });
      }
    });

    neighbors.sort((a, b) => b.priority - a.priority);

    const seen = new Set();
    let count = 0;
    for (const nb of neighbors) {
      const key = `${nb.tag}:${nb.id}`;
      if (seen.has(key)) continue;
      seen.add(key);
      const targetNode = nodeById.get(nb.id);
      if (!targetNode) continue;

      const li = document.createElement("li");
      const prefix = targetNode.is_seed ? "★ " : "";
      li.innerHTML = `<span style="opacity:0.65;">[${nb.tag}]</span> <b>${prefix}${targetNode.label || targetNode.title}</b>`;
      li.addEventListener("click", () => {
        Sidebar.showPaper(targetNode, allLinks, allNodes, totalSeeds);
        if (window.highlightNode) window.highlightNode(targetNode.id);
      });
      relList.appendChild(li);
      count += 1;
      if (count >= 30) break;
    }
  },

  clearSelection() {
    if (this.content) this.content.classList.add("hidden");
    if (this.emptyState) this.emptyState.classList.remove("hidden");
    if (window.resetHighlight) window.resetHighlight();
  },
};
