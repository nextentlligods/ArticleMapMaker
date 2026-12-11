class NetworkView {
  constructor(svgElement, data) {
    this.svg = d3.select(svgElement);
    this.data = data;
    this.simulation = null;
    this.g = null;
    this.activeFilters = {
      coupling: true,
      direct: true,
      minYear: 1950,
    };
  }

  setFilters(filters) {
    this.activeFilters = Object.assign({}, this.activeFilters, filters);
    this.render();
  }

  render() {
    if (this.simulation) {
      this.simulation.stop();
    }
    this.svg.selectAll("*").remove();
    const width = this.svg.node().clientWidth || window.innerWidth - 390;
    const height = this.svg.node().clientHeight || window.innerHeight - 56;

    const zoom = d3.zoom()
      .scaleExtent([0.08, 8])
      .on("zoom", (e) => this.g.attr("transform", e.transform));

    this.svg.call(zoom);
    this.g = this.svg.append("g");

    // Always retain seed nodes regardless of year slider
    const visibleNodes = this.data.nodes
      .filter((d) => d.is_seed || !d.year || d.year >= this.activeFilters.minYear)
      .map((d) => Object.assign({}, d));
    const visibleNodeIds = new Set(visibleNodes.map((d) => d.id));

    const visibleLinks = this.data.links
      .filter((l) => {
        const srcId = typeof l.source === "object" ? l.source.id : l.source;
        const tgtId = typeof l.target === "object" ? l.target.id : l.target;
        if (!visibleNodeIds.has(srcId) || !visibleNodeIds.has(tgtId)) return false;
        if (l.type === "bibliographic_coupling" && !this.activeFilters.coupling) return false;
        if (l.type === "direct_citation" && !this.activeFilters.direct) return false;
        return true;
      })
      .map((l) => ({
        source: typeof l.source === "object" ? l.source.id : l.source,
        target: typeof l.target === "object" ? l.target.id : l.target,
        type: l.type,
        weight: l.weight,
      }));

    this.visibleLinks = visibleLinks;

    this.simulation = d3.forceSimulation(visibleNodes)
      .force(
        "link",
        d3.forceLink(visibleLinks)
          .id((d) => d.id)
          .distance((d) => (d.type === "seed_citation" ? 130 : d.type === "cites" ? 105 : 70))
      )
      .force("charge", d3.forceManyBody().strength(-210))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collision", d3.forceCollide().radius((d) => this.getNodeRadius(d) + 6));

    this.linkElements = this.g.append("g")
      .attr("class", "links")
      .selectAll("line")
      .data(visibleLinks)
      .enter()
      .append("line")
      .attr("class", (d) => `link-${d.type}`);

    const totalSeeds = (this.data.seeds || []).length;

    const nodeGroup = this.g.append("g")
      .attr("class", "nodes")
      .selectAll("g")
      .data(visibleNodes)
      .enter()
      .append("g")
      .call(
        d3.drag()
          .on("start", (e, d) => this.dragStarted(e, d))
          .on("drag", (e, d) => this.dragged(e, d))
          .on("end", (e, d) => this.dragEnded(e, d))
      );

    this.nodeCircles = nodeGroup.append("circle")
      .attr("class", (d) => {
        if (d.is_seed) return "node-circle is-seed";
        if ((d.seed_citation_count || 0) >= 2) return "node-circle is-shared";
        return "node-circle";
      })
      .attr("r", (d) => this.getNodeRadius(d))
      .attr("fill", (d) => this.getNodeColor(d))
      .on("click", (e, d) => {
        e.stopPropagation();
        Sidebar.showPaper(d, this.data.links, this.data.nodes, totalSeeds);
        this.highlight(d.id);
      });

    nodeGroup.append("text")
      .attr("class", (d) => (d.is_seed ? "node-label is-seed" : "node-label"))
      .attr("dx", (d) => this.getNodeRadius(d) + 4)
      .attr("dy", 3)
      .text((d) => (d.is_seed ? `★ ${d.label}` : d.label));

    this.simulation.on("tick", () => {
      this.linkElements
        .attr("x1", (d) => d.source.x)
        .attr("y1", (d) => d.source.y)
        .attr("x2", (d) => d.target.x)
        .attr("y2", (d) => d.target.y);

      nodeGroup.attr("transform", (d) => `translate(${d.x},${d.y})`);
    });
  }

  getNodeRadius(d) {
    if (d.is_seed) return 15;
    const coBoost = Math.min(6, Math.max(0, (d.seed_citation_count || 0) - 1) * 2.5);
    const base = Math.log10((d.citations || 0) + 1) * 2.8;
    return Math.max(5, Math.min(22, base + 5 + coBoost));
  }

  getNodeColor(d) {
    if (d.is_seed) return "#e63946";
    if (d.cluster_color) return d.cluster_color;
    const colors = ["#457b9d", "#2a9d8f", "#e76f51", "#9b5de5", "#f4a261", "#00bbf9", "#8ac926"];
    return colors[Math.abs(d.cluster || 0) % colors.length];
  }

  highlight(nodeId) {
    const connected = new Set([nodeId]);
    (this.visibleLinks || []).forEach((l) => {
      const s = typeof l.source === "object" ? l.source.id : l.source;
      const t = typeof l.target === "object" ? l.target.id : l.target;
      if (s === nodeId) connected.add(t);
      if (t === nodeId) connected.add(s);
    });

    if (this.nodeCircles) {
      this.nodeCircles.style("opacity", (d) => (connected.has(d.id) ? 1.0 : 0.12));
    }
    if (this.linkElements) {
      this.linkElements.style("opacity", (l) => {
        const s = typeof l.source === "object" ? l.source.id : l.source;
        const t = typeof l.target === "object" ? l.target.id : l.target;
        return s === nodeId || t === nodeId ? 1.0 : 0.04;
      });
    }
  }

  resetHighlight() {
    if (this.nodeCircles) this.nodeCircles.style("opacity", 1.0);
    if (this.linkElements) this.linkElements.style("opacity", 0.65);
  }

  dragStarted(e, d) {
    if (!e.active) this.simulation.alphaTarget(0.3).restart();
    d.fx = d.x;
    d.fy = d.y;
  }

  dragged(e, d) {
    d.fx = e.x;
    d.fy = e.y;
  }

  dragEnded(e, d) {
    if (!e.active) this.simulation.alphaTarget(0);
    d.fx = null;
    d.fy = null;
  }
}
