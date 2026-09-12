class TimelineView {
  constructor(svgElement, data) {
    this.svg = d3.select(svgElement);
    this.data = data;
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
    const margin = { top: 50, right: 60, bottom: 65, left: 80 };

    const zoom = d3.zoom()
      .scaleExtent([0.5, 5])
      .on("zoom", (e) => this.g.attr("transform", e.transform));

    this.svg.call(zoom);
    this.g = this.svg.append("g");

    const visibleNodes = this.data.nodes.filter(d => d.id === "seed" || (d.year || 2020) >= this.activeFilters.minYear);
    const visibleNodeIds = new Set(visibleNodes.map(d => d.id));

    const years = visibleNodes.map(d => d.year || 2020);
    const minYear = Math.max(1955, Math.min(...years, 1960));
    const maxYear = 2027;

    const xScale = d3.scaleLinear()
      .domain([minYear - 1, maxYear + 1])
      .range([margin.left, width - margin.right]);

    const maxCites = Math.max(...visibleNodes.map(d => d.citations || 1), 10000);
    const yScale = d3.scaleLog()
      .domain([1, maxCites * 1.5])
      .range([height - margin.bottom, margin.top]);

    // Background Grid
    const xAxis = d3.axisBottom(xScale).tickFormat(d3.format("d")).ticks(12);
    const yAxis = d3.axisLeft(yScale).ticks(5, "~s");

    this.g.append("g")
      .attr("transform", `translate(0, ${height - margin.bottom})`)
      .attr("color", "#475569")
      .call(xAxis);

    this.g.append("g")
      .attr("transform", `translate(${margin.left}, 0)`)
      .attr("color", "#475569")
      .call(yAxis);

    // Labels
    this.g.append("text")
      .attr("x", width / 2)
      .attr("y", height - 20)
      .attr("fill", "#94a3b8")
      .attr("text-anchor", "middle")
      .attr("font-size", "12px")
      .text("Publication Year (Chronological Lineage)");

    this.g.append("text")
      .attr("transform", "rotate(-90)")
      .attr("x", -height / 2)
      .attr("y", 25)
      .attr("fill", "#94a3b8")
      .attr("text-anchor", "middle")
      .attr("font-size", "12px")
      .text("Global Citations (Log Scale)");

    // Directed inter-reference links across time
    const timelineLinks = this.data.links.filter(l => {
      const srcId = typeof l.source === "object" ? l.source.id : l.source;
      const tgtId = typeof l.target === "object" ? l.target.id : l.target;
      if (!visibleNodeIds.has(srcId) || !visibleNodeIds.has(tgtId)) return false;
      return l.type === "direct_citation" || l.type === "cites";
    });

    this.g.append("g")
      .selectAll("line")
      .data(timelineLinks)
      .enter().append("line")
      .attr("class", d => `link-${d.type}`)
      .attr("x1", d => xScale(this.getNodeYear(d.source)))
      .attr("y1", d => yScale(this.getNodeCitations(d.source)))
      .attr("x2", d => xScale(this.getNodeYear(d.target)))
      .attr("y2", d => yScale(this.getNodeCitations(d.target)))
      .style("opacity", 0.45);

    // Nodes
    const nodeGroup = this.g.append("g")
      .selectAll("g")
      .data(visibleNodes)
      .enter().append("g")
      .attr("transform", d => `translate(${xScale(d.year || 2020)}, ${yScale(Math.max(1, d.citations || 1))})`);

    nodeGroup.append("circle")
      .attr("class", "node-circle")
      .attr("r", d => d.id === "seed" ? 14 : 7)
      .attr("fill", d => d.id === "seed" ? "#e63946" : "#38bdf8")
      .on("click", (e, d) => {
        Sidebar.showPaper(d, this.data.links, this.data.nodes);
      });

    nodeGroup.append("text")
      .attr("class", "node-label")
      .attr("dx", 10)
      .attr("dy", 4)
      .text(d => d.label);
  }

  getNodeYear(ref) {
    const id = typeof ref === "object" ? ref.id : ref;
    const n = this.data.nodes.find(item => item.id === id);
    return n ? (n.year || 2020) : 2020;
  }

  getNodeCitations(ref) {
    const id = typeof ref === "object" ? ref.id : ref;
    const n = this.data.nodes.find(item => item.id === id);
    return Math.max(1, n ? (n.citations || 1) : 1);
  }
}
