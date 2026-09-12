class NetworkView {
  constructor(svgElement, data) {
    this.svg = d3.select(svgElement);
    this.data = data;
    this.simulation = null;
    this.g = null;
    this.activeFilters = {
      coupling: true,
      direct: true,
      minYear: 1960
    };
  }

  setFilters(filters) {
    this.activeFilters = Object.assign({}, this.activeFilters, filters);
    this.render();
  }

  render() {
    this.svg.selectAll("*").remove();
    const width = this.svg.node().clientWidth || window.innerWidth - 380;
    const height = this.svg.node().clientHeight || window.innerHeight - 56;

    const zoom = d3.zoom()
      .scaleExtent([0.1, 8])
      .on("zoom", (e) => this.g.attr("transform", e.transform));

    this.svg.call(zoom);
    this.g = this.svg.append("g");

    // Filter nodes by year
    const visibleNodes = this.data.nodes.filter(d => d.id === "seed" || (d.year || 2020) >= this.activeFilters.minYear);
    const visibleNodeIds = new Set(visibleNodes.map(d => d.id));

    // Filter links by edge type and visible nodes
    const visibleLinks = this.data.links.filter(l => {
      const srcId = typeof l.source === "object" ? l.source.id : l.source;
      const tgtId = typeof l.target === "object" ? l.target.id : l.target;
      if (!visibleNodeIds.has(srcId) || !visibleNodeIds.has(tgtId)) return false;
      if (l.type === "bibliographic_coupling" && !this.activeFilters.coupling) return false;
      if (l.type === "direct_citation" && !this.activeFilters.direct) return false;
      return true;
    }).map(l => Object.assign({}, l));

    // Force simulation
    this.simulation = d3.forceSimulation(visibleNodes)
      .force("link", d3.forceLink(visibleLinks).id(d => d.id).distance(d => d.type === "cites" ? 110 : 70))
      .force("charge", d3.forceManyBody().strength(-220))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collision", d3.forceCollide().radius(d => this.getNodeRadius(d) + 6));

    // Links
    this.linkElements = this.g.append("g")
      .attr("class", "links")
      .selectAll("line")
      .data(visibleLinks)
      .enter().append("line")
      .attr("class", d => `link-${d.type}`);

    // Nodes
    const nodeGroup = this.g.append("g")
      .attr("class", "nodes")
      .selectAll("g")
      .data(visibleNodes)
      .enter().append("g")
      .call(d3.drag()
        .on("start", (e, d) => this.dragStarted(e, d))
        .on("drag", (e, d) => this.dragged(e, d))
        .on("end", (e, d) => this.dragEnded(e, d)));

    this.nodeCircles = nodeGroup.append("circle")
      .attr("class", "node-circle")
      .attr("r", d => this.getNodeRadius(d))
      .attr("fill", d => this.getNodeColor(d))
      .on("click", (e, d) => {
        e.stopPropagation();
        Sidebar.showPaper(d, this.data.links, this.data.nodes);
        this.highlight(d.id);
      });

    nodeGroup.append("text")
      .attr("class", "node-label")
      .attr("dx", d => this.getNodeRadius(d) + 4)
      .attr("dy", 3)
      .text(d => d.id === "seed" ? "★ SEED PREPRINT (2026)" : d.label);

    this.simulation.on("tick", () => {
      this.linkElements
        .attr("x1", d => d.source.x)
        .attr("y1", d => d.source.y)
        .attr("x2", d => d.target.x)
        .attr("y2", d => d.target.y);

      nodeGroup.attr("transform", d => `translate(${d.x},${d.y})`);
    });
  }

  getNodeRadius(d) {
    if (d.id === "seed") return 15;
    const base = Math.log10((d.citations || 0) + 1) * 3;
    return Math.max(5, Math.min(22, base + 5));
  }

  getNodeColor(d) {
    if (d.id === "seed") return "#e63946";
    const colors = ["#457b9d", "#2a9d8f", "#e76f51", "#9b5de5", "#f4a261"];
    return colors[d.cluster % colors.length];
  }

  highlight(nodeId) {
    const connected = new Set([nodeId]);
    this.data.links.forEach(l => {
      const s = l.source.id || l.source;
      const t = l.target.id || l.target;
      if (s === nodeId) connected.add(t);
      if (t === nodeId) connected.add(s);
    });

    this.nodeCircles.style("opacity", d => connected.has(d.id) ? 1.0 : 0.12);
    this.linkElements.style("opacity", l => {
      const s = l.source.id || l.source;
      const t = l.target.id || l.target;
      return (s === nodeId || t === nodeId) ? 1.0 : 0.04;
    });
  }

  resetHighlight() {
    if (this.nodeCircles) this.nodeCircles.style("opacity", 1.0);
    if (this.linkElements) this.linkElements.style("opacity", 0.7);
  }

  dragStarted(e, d) {
    if (!e.active) this.simulation.alphaTarget(0.3).restart();
    d.fx = d.x; d.fy = d.y;
  }
  dragged(e, d) { d.fx = e.x; d.fy = e.y; }
  dragEnded(e, d) {
    if (!e.active) this.simulation.alphaTarget(0);
    d.fx = null; d.fy = null;
  }
}
