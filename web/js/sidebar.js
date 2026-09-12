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

  showPaper(node, allLinks, allNodes) {
    if (!this.emptyState || !this.content) return;
    this.emptyState.classList.add("hidden");
    this.content.classList.remove("hidden");

    document.getElementById("paper-hop").textContent = node.id === "seed" ? "★ Seed Preprint Paper (Hop 0)" : `Hop 1 Reference [${node.ref_id || ""}]`;
    document.getElementById("paper-title").textContent = node.title || node.label;
    document.getElementById("paper-authors").textContent = node.authors || "Unknown Authors";
    document.getElementById("paper-venue").textContent = node.venue ? ` • ${node.venue}` : "";
    document.getElementById("paper-year").textContent = node.year ? ` • ${node.year}` : "";
    document.getElementById("paper-cites").textContent = (node.citations || 0).toLocaleString();
    document.getElementById("paper-degree").textContent = node.degree || 0;

    const doiLink = document.getElementById("link-doi");
    if (node.doi) {
      doiLink.href = node.doi.startsWith("http") ? node.doi : `https://doi.org/${node.doi}`;
      doiLink.style.display = "block";
    } else {
      doiLink.style.display = "none";
    }

    const scholarLink = document.getElementById("link-scholar");
    scholarLink.href = `https://scholar.google.com/scholar?q=${encodeURIComponent(node.title || node.label)}`;

    // Related papers in this graph
    const relList = document.getElementById("relations-list");
    relList.innerHTML = "";
    const neighbors = [];

    allLinks.forEach(l => {
      const srcId = typeof l.source === "object" ? l.source.id : l.source;
      const tgtId = typeof l.target === "object" ? l.target.id : l.target;
      if (srcId === node.id) {
        neighbors.push({ id: tgtId, rel: l.type });
      } else if (tgtId === node.id) {
        neighbors.push({ id: srcId, rel: l.type });
      }
    });

    neighbors.slice(0, 20).forEach(nb => {
      const targetNode = allNodes.find(n => n.id === nb.id);
      if (targetNode) {
        const li = document.createElement("li");
        const relName = nb.rel === "direct_citation" ? "Direct Citation" : (nb.rel === "cites" ? "Seed Citation" : "Bibliographic Coupling");
        li.innerHTML = `<span style="opacity:0.65;">[${relName}]</span> <b>${targetNode.label || targetNode.title}</b>`;
        li.addEventListener("click", () => {
          Sidebar.showPaper(targetNode, allLinks, allNodes);
          if (window.highlightNode) window.highlightNode(targetNode.id);
        });
        relList.appendChild(li);
      }
    });
  },

  clearSelection() {
    if (this.content) this.content.classList.add("hidden");
    if (this.emptyState) this.emptyState.classList.remove("hidden");
    if (window.resetHighlight) window.resetHighlight();
  }
};
