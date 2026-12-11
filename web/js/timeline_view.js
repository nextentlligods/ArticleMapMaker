class TimelineView {
  constructor(svgElement, data) {
    this.svg = d3.select(svgElement);
    this.data = data;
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
    this.svg.selectAll("*").remove();
    const width = this.svg.node().clientWidth || window.innerWidth - 390;
    const height = this.svg.node().clientHeight || window.innerHeight - 56;
    const margin = { top: 50, right: 60, bottom: 65, left: 80 };

    const zoom = d3.zoom()
      .scaleExtent([0.4, 6])
      .on("zoom", (e) => this.g.attr("transform", e.transform));

    this.svg.call(zoom);
    this.g = this.svg.append("g");

    const visibleNodes = this.data.nodes.filter(
      (d) => d.is_seed || !d.year || d.year >= this.activeFilters.minYear
    );
    // O(1) lookup map fixes O(E*N) rendering bottleneck
    const nodeById = new Map(visibleNodes.map((d) => [d.id, d]));

    const validYears = visibleNodes
      .map((d) => d.year)
      .filter((y) => typeof y === "number" && y > 1800);
    const currentYear = new Date().getFullYear();
    const minYear = validYears.length ? Math.min(...validYears) : 1960;
    const maxYear = validYears.length ? Math.max(...validYears, currentYear) : currentYear;

    const xScale = d3.scaleLinear()
      .domain([minYear - 1, maxYear + 1])
      .range([margin.left, width - margin.right]);

    const maxCites = Math.max(...visibleNodes.map((d) => d.citations || 1), 100);
    const yScale = d3.scaleLog()
      .domain([1, maxCites * 1.6])
      .range([height - margin.bottom, margin.top]);

    const xAxis = d3.axisBottom(xScale).tickFormat(d3.format("d")).ticks(10);
    const yAxis = d3.axisLeft(yScale).ticks(5, "~s");

    this.g.append("g")
      .attr("transform", `translate(0, ${height - margin.bottom})`)
      .attr("color", "#475569")
      .call(xAxis);

    this.g.append("g")
      .attr("transform", `translate(${margin.left}, 0)`)
      .attr("color", "#475569")
      .call(yAxis);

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

    const timelineLinks = this.data.links.filter((l) => {
      const srcId = typeof l.source === "object" ? l.source.id : l.source;
      const tgtId = typeof l.target === "object" ? l.target.id : l.target;
      if (!nodeById.has(srcId) || !nodeById.has(tgtId)) return false;
      if (l.type === "direct_citation" && !this.activeFilters.direct) return false;
      return l.type === "seed_citation" || l.type === "cites" || l.type === "direct_citation";
    });

    const getYear = (id) => {
      const n = nodeById.get(id);
      return (n && n.year) || maxYear;
    };
    const getCites = (id) => {
      const n = nodeById.get(id);
      return Math.max(1, (n && n.citations) || 1);
    };

    this.g.append("g")
      .selectAll("line")
      .data(timelineLinks)
      .enter()
      .append("line")
      .attr("class", (d) => `link-${d.type}`)
      .attr("x1", (d) => xScale(getYear(typeof d.source === "object" ? d.source.id : d.source)))
      .attr("y1", (d) => yScale(getCites(typeof d.source === "object" ? d.source.id : d.source)))
      .attr("x2", (d) => xScale(getYear(typeof d.target === "object" ? d.target.id : d.target)))
      .attr("y2", (d) => yScale(getCites(typeof d.target === "object" ? d.target.id : d.target)))
      .style("opacity", 0.4);

    const totalSeeds = (this.data.seeds || []).length;

    const nodeGroup = this.g.append("g")
      .selectAll("g")
      .data(visibleNodes)
      .enter()
      .append("g")
      .attr(
        "transform",
        (d) => `translate(${xScale(d.year || maxYear)}, ${yScale(Math.max(1, d.citations || 1))})`
      );

    nodeGroup.append("circle")
      .attr("class", (d) => {
        if (d.is_seed) return "node-circle is-seed";
        if ((d.seed_citation_count || 0) >= 2) return "node-circle is-shared";
        return "node-circle";
      })
      .attr("r", (d) => (d.is_seed ? 12 : (d.seed_citation_count || 0) >= 2 ? 9 : 6.5))
      .attr("fill", (d) => (d.is_seed ? "#e63946" : d.cluster_color || "#38bdf8"))
      .on("click", (e, d) => {
        Sidebar.showPaper(d, this.data.links, this.data.nodes, totalSeeds);
      });

    nodeGroup.append("text")
      .attr("class", (d) => (d.is_seed ? "node-label is-seed" : "node-label"))
      .attr("dx", 10)
      .attr("dy", 4)
      .text((d) => (d.is_seed ? `★ ${d.label}` : d.label));
  }
}
