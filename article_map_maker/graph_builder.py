from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import networkx as nx
from networkx.algorithms.community import greedy_modularity_communities

from .config import PipelineConfig
from .enrichment import short_openalex_id
from .models import CanonicalPaper

CLUSTER_COLORS = [
    "#457b9d",
    "#2a9d8f",
    "#e76f51",
    "#9b5de5",
    "#f4a261",
    "#00bbf9",
    "#00f5d4",
    "#f15bb5",
    "#8ac926",
    "#ffca3a",
]


def _make_short_label(paper: CanonicalPaper) -> str:
    first_author = ""
    if paper.authors:
        first_author = paper.authors[0]
    elif paper.authors_text:
        first_author = paper.authors_text.split(",")[0].strip()

    if first_author:
        # Prefer surname or concise author token
        tokens = first_author.split()
        author_short = tokens[-1] if len(tokens) > 1 and len(tokens[-1]) > 2 else tokens[0]
    else:
        words = [w for w in re.split(r"\s+", paper.title or paper.canonical_id) if w]
        author_short = " ".join(words[:3]) if words else paper.canonical_id

    year_str = str(paper.year) if paper.year else "n.d."
    return f"{author_short} ({year_str})"


def compute_bibliographic_coupling_inverted(
    ref_sets: Dict[str, Set[str]],
    threshold: float = 0.05,
    max_per_paper: int = 20,
) -> Dict[str, List[Dict[str, Any]]]:
    """Compute symmetric bibliographic coupling via an inverted index.

    Returns adjacency map `{paper_id: [{"id": other_id, "weight": w}, ...]}` sorted by
    descending weight, strictly symmetric and bounded by `max_per_paper` neighbors per node.
    """
    if max_per_paper == 0:
        return {pid: [] for pid in ref_sets}

    inverted: Dict[str, List[str]] = defaultdict(list)
    for pid, refs in ref_sets.items():
        for ref_id in refs:
            inverted[ref_id].append(pid)

    shared_counts: Dict[Tuple[str, str], int] = defaultdict(int)
    for citing_list in inverted.values():
        n = len(citing_list)
        if n < 2:
            continue
        sorted_list = sorted(citing_list)
        for i in range(n):
            u = sorted_list[i]
            for j in range(i + 1, n):
                v = sorted_list[j]
                shared_counts[(u, v)] += 1

    candidate_edges: List[Tuple[float, str, str]] = []
    for (u, v), inter in shared_counts.items():
        union = len(ref_sets[u]) + len(ref_sets[v]) - inter
        if union <= 0:
            continue
        sim = inter / union
        if sim >= threshold:
            candidate_edges.append((round(sim, 4), u, v))

    # Greedy symmetric capping in descending weight order guarantees symmetry and <= max_per_paper
    candidate_edges.sort(key=lambda item: (-item[0], item[1], item[2]))
    adj: Dict[str, List[Dict[str, Any]]] = {pid: [] for pid in ref_sets}
    for weight, u, v in candidate_edges:
        if len(adj[u]) >= max_per_paper or len(adj[v]) >= max_per_paper:
            continue
        adj[u].append({"id": v, "weight": weight})
        adj[v].append({"id": u, "weight": weight})

    return adj


def _name_cluster(cluster_idx: int, member_ids: Iterable[str], papers: Dict[str, CanonicalPaper]) -> str:
    concept_counts: Counter[str] = Counter()
    venue_counts: Counter[str] = Counter()

    for pid in member_ids:
        p = papers[pid]
        for c in p.concepts:
            c_clean = c.strip()
            if c_clean:
                concept_counts[c_clean] += 1
        if p.venue and p.venue.strip():
            venue_counts[p.venue.strip()] += 1

    if concept_counts:
        top_terms = [term for term, _ in concept_counts.most_common(2)]
        return " / ".join(top_terms)
    if venue_counts:
        top_venues = [v for v, _ in venue_counts.most_common(2)]
        return " / ".join(top_venues)
    return f"Cluster {cluster_idx + 1}"


def assemble_pointer_graph(
    papers: Dict[str, CanonicalPaper],
    seed_ids: Sequence[str],
    seed_to_ref_pairs: Sequence[Tuple[str, str]],
    config: PipelineConfig,
    input_count: int = 0,
    succeeded_inputs: int = 0,
    failed_inputs: Optional[List[Dict[str, Any]]] = None,
    warnings: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Assemble the normalized schema v2.0 Pointer-by-ID adjacency JSON graph."""
    valid_ids = set(papers.keys())
    ordered_seeds = [sid for sid in seed_ids if sid in valid_ids]
    seed_set = set(ordered_seeds)

    # Index short OpenAlex ID -> canonical paper ID for fast O(1) inter-paper direct citation detection
    oid_to_cid: Dict[str, str] = {}
    for cid, p in papers.items():
        sid = short_openalex_id(p.openalex_id) or (cid if cid.startswith("W") else None)
        if sid:
            oid_to_cid[sid] = cid

    cites_sets: Dict[str, Set[str]] = {cid: set() for cid in valid_ids}
    cited_by_sets: Dict[str, Set[str]] = {cid: set() for cid in valid_ids}

    def add_citation(src: str, tgt: str) -> None:
        if src == tgt or src not in valid_ids or tgt not in valid_ids:
            return
        cites_sets[src].add(tgt)
        cited_by_sets[tgt].add(src)

    # 1. Add seed -> reference (and seed -> seed) citations extracted from inputs
    for src, tgt in seed_to_ref_pairs:
        add_citation(src, tgt)

    # 2. Add inter-paper direct citations from OpenAlex referenced_works
    for cid, p in papers.items():
        for rw in p.referenced_works:
            rw_short = short_openalex_id(rw) or rw
            target_cid = oid_to_cid.get(rw_short)
            if target_cid:
                add_citation(cid, target_cid)

    # 3. Compute symmetric bibliographic coupling via inverted index
    ref_sets_for_coupling: Dict[str, Set[str]] = {}
    for cid, p in papers.items():
        refs = set()
        for rw in p.referenced_works:
            refs.add(short_openalex_id(rw) or rw)
        # Include local outgoing citations so offline multi-seed graphs still capture seed coupling
        refs.update(cites_sets[cid])
        ref_sets_for_coupling[cid] = refs

    coupled_map = compute_bibliographic_coupling_inverted(
        ref_sets_for_coupling,
        threshold=config.coupling_threshold,
        max_per_paper=config.max_coupled_per_paper,
    )

    # 4. Build NetworkX graph for PageRank, degree, density, and modularity communities
    G = nx.Graph()
    for cid in valid_ids:
        G.add_node(cid)

    direct_edge_count = 0
    seed_to_seed_edges = 0
    for src, targets in cites_sets.items():
        for tgt in targets:
            direct_edge_count += 1
            if src in seed_set and tgt in seed_set:
                seed_to_seed_edges += 1
            weight = 2.0 if (src not in seed_set or tgt in seed_set) else 1.0
            if G.has_edge(src, tgt):
                G[src][tgt]["weight"] = max(G[src][tgt]["weight"], weight)
            else:
                G.add_edge(src, tgt, weight=weight)

    coupling_edge_pairs: Set[Tuple[str, str]] = set()
    for u, neighbors in coupled_map.items():
        for item in neighbors:
            v = item["id"]
            w = item["weight"]
            edge_key = (u, v) if u < v else (v, u)
            coupling_edge_pairs.add(edge_key)
            if not G.has_edge(u, v):
                G.add_edge(u, v, weight=w)

    pagerank_scores = nx.pagerank(G, weight="weight") if G.number_of_nodes() > 0 else {}
    degree_dict = dict(G.degree())
    density = round(nx.density(G), 4) if G.number_of_nodes() > 1 else 0.0

    # Dynamic modularity clustering
    try:
        communities = list(greedy_modularity_communities(G)) if G.number_of_edges() > 0 else []
    except Exception:
        communities = []

    if not communities and valid_ids:
        communities = [set(valid_ids)]

    node_cluster: Dict[str, int] = {}
    clusters_dict: Dict[str, Dict[str, Any]] = {}
    # Sort communities by descending size for deterministic cluster IDs
    sorted_comms = sorted([sorted(list(c)) for c in communities], key=lambda members: (-len(members), members[0]))

    for idx, members in enumerate(sorted_comms):
        for m in members:
            node_cluster[m] = idx
        clusters_dict[str(idx)] = {
            "id": idx,
            "name": _name_cluster(idx, members, papers),
            "color": CLUSTER_COLORS[idx % len(CLUSTER_COLORS)],
            "paper_ids": members,
        }

    # Ensure every isolated node has a cluster assignment
    for cid in sorted(valid_ids):
        if cid not in node_cluster:
            idx = len(clusters_dict)
            node_cluster[cid] = idx
            clusters_dict[str(idx)] = {
                "id": idx,
                "name": _name_cluster(idx, [cid], papers),
                "color": CLUSTER_COLORS[idx % len(CLUSTER_COLORS)],
                "paper_ids": [cid],
            }

    # 5. Serialize normalized papers map with strict pointer invariants
    papers_out: Dict[str, Dict[str, Any]] = {}
    shared_ref_count = 0
    hop_counts: Counter[int] = Counter()

    for cid in sorted(valid_ids):
        p = papers[cid]
        cites_list = sorted(cites_sets[cid])
        cited_by_list = sorted(cited_by_sets[cid])
        cited_by_seeds = sorted(s for s in cited_by_list if s in seed_set)
        if not p.is_seed and len(cited_by_seeds) >= 2:
            shared_ref_count += 1

        hop_val = 0 if p.is_seed else int(p.hop)
        hop_counts[hop_val] += 1
        global_cites = int(p.citation_count or 0)

        papers_out[cid] = {
            "id": cid,
            "is_seed": bool(p.is_seed),
            "hop": hop_val,
            "source_files": list(p.source_files),
            "label": _make_short_label(p),
            "title": p.title or cid,
            "authors": list(p.authors),
            "authors_text": p.authors_text,
            "venue": p.venue,
            "year": p.year,
            "doi": p.doi,
            "arxiv_id": p.arxiv_id,
            "openalex_id": p.openalex_id,
            "citation_count": global_cites,
            "in_graph_cited_by_count": len(cited_by_list),
            "concepts": list(p.concepts),
            "cites": cites_list,
            "cited_by": cited_by_list,
            "cited_by_seeds": cited_by_seeds,
            "coupled_with": coupled_map.get(cid, []),
            "metrics": {
                "citations": global_cites,
                "citation_count": global_cites,
                "degree": int(degree_dict.get(cid, 0)),
                "in_degree": len(cited_by_list),
                "out_degree": len(cites_list),
                "seed_citation_count": len(cited_by_seeds),
                "pagerank": round(float(pagerank_scores.get(cid, 0.0)), 6),
                "cluster": int(node_cluster.get(cid, 0)),
            },
        }

    return {
        "schema_version": "2.0",
        "meta": {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "generator": "ArticleMapMaker/2.0",
            "config": {
                "online_lookup": config.online_lookup,
                "fail_fast": config.fail_fast,
                "citation_depth": config.citation_depth,
                "max_expanded_papers": config.max_expanded_papers,
                "max_refs_per_expansion": config.max_refs_per_expansion,
                "soft_limit": config.soft_limit,
                "max_papers": config.max_papers,
                "coupling_threshold": config.coupling_threshold,
                "max_coupled_per_paper": config.max_coupled_per_paper,
                "web_max_nodes": config.web_max_nodes,
                "web_max_edges": config.web_max_edges,
            },
            "input_count": input_count or len(ordered_seeds),
            "succeeded_inputs": succeeded_inputs or len(ordered_seeds),
            "failed_inputs": list(failed_inputs or []),
            "warnings": list(warnings or []),
            "stats": {
                "total_papers": len(papers_out),
                "total_seeds": len(ordered_seeds),
                "max_hop": max(hop_counts.keys()) if hop_counts else 0,
                "papers_by_hop": {str(h): hop_counts[h] for h in sorted(hop_counts.keys())},
                "shared_references": shared_ref_count,
                "direct_citation_edges": direct_edge_count,
                "seed_to_seed_edges": seed_to_seed_edges,
                "coupling_edges": len(coupling_edge_pairs),
                "density": density,
            },
        },
        "seeds": ordered_seeds,
        "clusters": clusters_dict,
        "papers": papers_out,
    }
