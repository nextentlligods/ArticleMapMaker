/**
 * Universal Graph Adapter for ArticleMapMaker.
 * Converts normalized Schema v2.0 Pointer-by-ID JSON (and legacy v1.0 {nodes, links})
 * into D3-ready view data with client-side Graph Budget pruning.
 */
const GraphAdapter = {
  isV2(raw) {
    return Boolean(
      raw &&
      (raw.schema_version === "2.0" ||
        (raw.papers && typeof raw.papers === "object" && !Array.isArray(raw.papers)))
    );
  },

  normalize(raw) {
    if (this.isV2(raw)) {
      return this._normalizeV2(raw);
    }
    return this._normalizeV1(raw);
  },

  _normalizeV2(raw) {
    const papersMap = raw.papers || {};
    const seedIds = Array.isArray(raw.seeds) ? raw.seeds : [];
    const seedSet = new Set(seedIds);

    const clustersObj = raw.clusters || {};
    const clusters = Object.values(clustersObj).sort((a, b) => (a.id || 0) - (b.id || 0));
    const clusterColorMap = new Map();
    clusters.forEach((c) => clusterColorMap.set(c.id, c.color));

    const nodes = Object.values(papersMap).map((p) => {
      const m = p.metrics || {};
      const isSeed = Boolean(p.is_seed || seedSet.has(p.id));
      return {
        id: p.id,
        is_seed: isSeed,
        hop: isSeed ? 0 : (p.hop ?? 1),
        source_files: p.source_files || [],
        label: p.label || p.title || p.id,
        title: p.title || p.label || p.id,
        authors: p.authors_text || (Array.isArray(p.authors) ? p.authors.join(", ") : ""),
        authors_list: Array.isArray(p.authors) ? p.authors : [],
        venue: p.venue || "",
        year: p.year || null,
        doi: p.doi || null,
        arxiv_id: p.arxiv_id || null,
        openalex_id: p.openalex_id || null,
        concepts: p.concepts || [],
        citations: p.citation_count ?? m.citations ?? 0,
        citation_count: p.citation_count ?? m.citations ?? 0,
        in_graph_cited_by_count: p.in_graph_cited_by_count ?? m.in_degree ?? (p.cited_by ? p.cited_by.length : 0),
        degree: m.degree || 0,
        in_degree: m.in_degree || 0,
        out_degree: m.out_degree || 0,
        seed_citation_count: m.seed_citation_count || (p.cited_by_seeds ? p.cited_by_seeds.length : 0),
        cited_by_seeds: p.cited_by_seeds || [],
        pagerank: m.pagerank || 0,
        cluster: m.cluster ?? 0,
        cluster_color: clusterColorMap.get(m.cluster ?? 0) || "#457b9d",
        cites: p.cites || [],
        cited_by: p.cited_by || [],
        coupled_with: p.coupled_with || [],
      };
    });

    const links = [];
    const couplingSeen = new Set();

    nodes.forEach((p) => {
      (p.cites || []).forEach((tgtId) => {
        if (!papersMap[tgtId]) return;
        const tgtIsSeed = Boolean(papersMap[tgtId].is_seed || seedSet.has(tgtId));
        let type = "direct_citation";
        let weight = 2.0;
        if (p.is_seed && tgtIsSeed) {
          type = "seed_citation";
          weight = 3.0;
        } else if (p.is_seed) {
          type = "cites";
          weight = 1.0;
        }
        links.push({ source: p.id, target: tgtId, type, weight });
      });

      (p.coupled_with || []).forEach((c) => {
        const tgtId = c.id;
        if (!papersMap[tgtId] || tgtId === p.id) return;
        const key = p.id < tgtId ? `${p.id}||${tgtId}` : `${tgtId}||${p.id}`;
        if (couplingSeen.has(key)) return;
        couplingSeen.add(key);
        links.push({
          source: p.id,
          target: tgtId,
          type: "bibliographic_coupling",
          weight: c.weight || 0.05,
        });
      });
    });

    return {
      schemaVersion: "2.0",
      meta: raw.meta || {},
      seeds: nodes.filter((n) => n.is_seed),
      nodes,
      links,
      clusters,
    };
  },

  _normalizeV1(raw) {
    const rawNodes = (raw && raw.nodes) || [];
    const rawLinks = (raw && raw.links) || [];
    const clusters = (raw && raw.clusters) || [];
    const clusterColorMap = new Map();
    clusters.forEach((c) => clusterColorMap.set(c.id, c.color));

    const citesMap = new Map();
    const citedByMap = new Map();
    rawNodes.forEach((n) => {
      citesMap.set(n.id, []);
      citedByMap.set(n.id, []);
    });

    rawLinks.forEach((l) => {
      const s = typeof l.source === "object" ? l.source.id : l.source;
      const t = typeof l.target === "object" ? l.target.id : l.target;
      if (l.type === "cites" || l.type === "direct_citation") {
        if (citesMap.has(s)) citesMap.get(s).push(t);
        if (citedByMap.has(t)) citedByMap.get(t).push(s);
      }
    });

    const nodes = rawNodes.map((n) => {
      const isSeed = Boolean(n.is_seed || n.id === "seed" || n.hop === 0);
      const citedBy = citedByMap.get(n.id) || [];
      const citedBySeeds = citedBy.filter((id) => id === "seed");
      return {
        id: n.id,
        is_seed: isSeed,
        hop: isSeed ? 0 : (n.hop ?? 1),
        source_files: n.source_files || [],
        label: n.label || n.title || n.id,
        title: n.title || n.label || n.id,
        authors: n.authors || "",
        venue: n.venue || "",
        year: n.year || null,
        doi: n.doi || null,
        openalex_id: n.openalex_id || null,
        concepts: n.concepts || [],
        citations: n.citations || 0,
        degree: n.degree || 0,
        in_degree: citedBy.length,
        out_degree: (citesMap.get(n.id) || []).length,
        seed_citation_count: citedBySeeds.length,
        cited_by_seeds: citedBySeeds,
        pagerank: n.pagerank || 0,
        cluster: n.cluster ?? 0,
        cluster_color: clusterColorMap.get(n.cluster ?? 0) || "#457b9d",
        cites: citesMap.get(n.id) || [],
        cited_by: citedBy,
        coupled_with: [],
      };
    });

    const links = rawLinks.map((l) => ({
      source: typeof l.source === "object" ? l.source.id : l.source,
      target: typeof l.target === "object" ? l.target.id : l.target,
      type: l.type || "cites",
      weight: l.weight || 1.0,
    }));

    return {
      schemaVersion: "1.0",
      meta: { stats: (raw && raw.stats) || {} },
      seeds: nodes.filter((n) => n.is_seed),
      nodes,
      links,
      clusters,
    };
  },

  /**
   * Build a pruned, D3-ready view subgraph respecting maxNodes/maxEdges budget.
   * Always retains 100% of seeds, then ranks non-seed nodes by co-citation, pagerank, and citations.
   */
  buildViewGraph(normalized, options = {}) {
    const maxNodes = Math.max(1, Number(options.maxNodes) || 300);
    const maxEdges = Math.max(0, Number(options.maxEdges) || 1500);
    const seedFilter = options.seedFilter || "all";
    const onlyShared = Boolean(options.onlyShared);

    let candidateNodes = normalized.nodes;

    // Optional focus on a single seed's neighborhood
    if (seedFilter && seedFilter !== "all") {
      const focusIds = new Set([seedFilter]);
      normalized.links.forEach((l) => {
        if (l.source === seedFilter) focusIds.add(l.target);
        if (l.target === seedFilter) focusIds.add(l.source);
      });
      candidateNodes = candidateNodes.filter((n) => focusIds.has(n.id));
    }

    // Optional shared-only filter (keeps all seeds + papers cited by >= 2 seeds)
    if (onlyShared && normalized.seeds.length >= 2) {
      candidateNodes = candidateNodes.filter(
        (n) => n.is_seed || (n.seed_citation_count || 0) >= 2
      );
    }

    const seedNodes = candidateNodes.filter((n) => n.is_seed);
    const nonSeedNodes = candidateNodes.filter((n) => !n.is_seed);

    const scoreNode = (n) => {
      const hopBonus = n.hop === 1 ? 150 : n.hop === 2 ? 40 : 0;
      return (
        (n.seed_citation_count || 0) * 1000 +
        hopBonus +
        (n.pagerank || 0) * 500 +
        Math.log10((n.citations || 0) + 1) * 10 +
        (n.degree || 0) * 0.5
      );
    };

    nonSeedNodes.sort((a, b) => scoreNode(b) - scoreNode(a));

    const remainingBudget = Math.max(0, maxNodes - seedNodes.length);
    const keptNodes = seedNodes.concat(nonSeedNodes.slice(0, remainingBudget));
    const keptIds = new Set(keptNodes.map((n) => n.id));

    const priorityOrder = {
      seed_citation: 4,
      cites: 3,
      direct_citation: 2,
      bibliographic_coupling: 1,
    };

    const candidateLinks = normalized.links
      .filter((l) => keptIds.has(l.source) && keptIds.has(l.target))
      .sort((a, b) => {
        const pa = priorityOrder[a.type] || 0;
        const pb = priorityOrder[b.type] || 0;
        if (pb !== pa) return pb - pa;
        return (b.weight || 0) - (a.weight || 0);
      });

    const keptLinks = candidateLinks.slice(0, maxEdges).map((l) => ({
      source: l.source,
      target: l.target,
      type: l.type,
      weight: l.weight,
    }));

    return {
      schemaVersion: normalized.schemaVersion,
      meta: normalized.meta,
      seeds: normalized.seeds,
      clusters: normalized.clusters,
      nodes: keptNodes.map((n) => Object.assign({}, n)),
      links: keptLinks,
      totalPapers: normalized.nodes.length,
      totalLinks: normalized.links.length,
      pruned: keptNodes.length < candidateNodes.length || keptLinks.length < candidateLinks.length,
    };
  },
};

if (typeof module !== "undefined" && module.exports) {
  module.exports = GraphAdapter;
}
