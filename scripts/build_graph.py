import os
import json
import re
from typing import List, Dict, Any, Set
import networkx as nx
from networkx.algorithms.community import greedy_modularity_communities

SEED_PAPER = {
    "id": "seed",
    "label": "Seed: Harmonic Phonon Database (2026)",
    "title": "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals",
    "authors": "H. Sahasrabuddhe, J. Zheng, C. Lin, A. Kaplan, T. Mathis, P. Huck, G. Petretto, J. George, N. Marzari, K. Persson, G. Hautier, A. Jain",
    "venue": "ChemRxiv Preprint",
    "year": 2026,
    "citations": 0,
    "hop": 0,
    "doi": "10.26434/chemrxiv.15004632/v1"
}

CLUSTER_PALETTE = [
    {"id": 0, "name": "Seed & Core Phonon Database", "color": "#e63946"},
    {"id": 1, "name": "DFT & Phonon Calculation Software (Phonopy/Pheasy)", "color": "#457b9d"},
    {"id": 2, "name": "High-Throughput Materials Databases (MP/AFLOW)", "color": "#2a9d8f"},
    {"id": 3, "name": "Thermal Transport & Hybrid Perovskites", "color": "#e76f51"},
    {"id": 4, "name": "Machine Learning Potentials & Workflow Tools", "color": "#9b5de5"}
]

def compute_bibliographic_coupling(set_a: Set[str], set_b: Set[str]) -> float:
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a.intersection(set_b))
    union = len(set_a.union(set_b))
    return inter / union if union > 0 else 0.0

def detect_direct_citations(citing_ref: Dict[str, Any], target_ref: Dict[str, Any]) -> bool:
    target_id = target_ref.get("openalex_id")
    if target_id and target_id in citing_ref.get("referenced_works", []):
        return True

    # Fallback: Search author surname and publication year in raw citation text
    authors = target_ref.get("authors", "").split(",")
    first_author = authors[0].strip().split(" ")[0] if authors else ""
    year = str(target_ref.get("year", ""))
    if len(first_author) > 3 and year:
        pattern = rf"\b{re.escape(first_author)}\b.*?\b{re.escape(year)}\b"
        if re.search(pattern, citing_ref.get("raw_text", ""), re.IGNORECASE):
            return True
    return False

def build_citation_graph(enriched_refs: List[Dict[str, Any]]) -> Dict[str, Any]:
    G = nx.Graph()

    # Add Seed paper
    G.add_node("seed", **SEED_PAPER)

    # Add Hop-1 reference nodes
    for r in enriched_refs:
        node_id = f"ref_{r['ref_id']}"
        authors_short = r.get("authors", "").split(",")[0]
        year = r.get("year") or "n.d."
        label = f"[{r['ref_id']}] {authors_short} ({year})"
        G.add_node(
            node_id,
            id=node_id,
            ref_id=r["ref_id"],
            label=label,
            title=r.get("canonical_title") or r.get("title") or r.get("raw_text"),
            authors=r.get("authors", ""),
            venue=r.get("venue", ""),
            year=r.get("year", 2020),
            citations=r.get("citation_count", 0),
            openalex_id=r.get("openalex_id"),
            doi=r.get("doi"),
            concepts=r.get("concepts", []),
            hop=1
        )
        # Hop 0 -> Hop 1 link
        G.add_edge("seed", node_id, weight=1.0, type="cites")

    # Detect Inter-reference citations and Bibliographic coupling
    links = []
    # Seed links
    for r in enriched_refs:
        links.append({
            "source": "seed",
            "target": f"ref_{r['ref_id']}",
            "type": "cites",
            "weight": 1.0
        })

    ref_map = {r["ref_id"]: r for r in enriched_refs}
    ref_ids = sorted(ref_map.keys())

    for i in range(len(ref_ids)):
        for j in range(len(ref_ids)):
            if i == j:
                continue
            id_i = ref_ids[i]
            id_j = ref_ids[j]
            ref_i = ref_map[id_i]
            ref_j = ref_map[id_j]

            # Direct citation: ref_i cites ref_j
            if detect_direct_citations(ref_i, ref_j):
                G.add_edge(f"ref_{id_i}", f"ref_{id_j}", weight=2.0, type="direct_citation")
                links.append({
                    "source": f"ref_{id_i}",
                    "target": f"ref_{id_j}",
                    "type": "direct_citation",
                    "weight": 2.0
                })

            # Bibliographic coupling (symmetric, check once i < j)
            if i < j:
                works_i = set(ref_i.get("referenced_works", []))
                works_j = set(ref_j.get("referenced_works", []))
                sim = compute_bibliographic_coupling(works_i, works_j)
                if sim >= 0.05:  # Significant coupling threshold
                    w = round(sim, 3)
                    G.add_edge(f"ref_{id_i}", f"ref_{id_j}", weight=w, type="bibliographic_coupling")
                    links.append({
                        "source": f"ref_{id_i}",
                        "target": f"ref_{id_j}",
                        "type": "bibliographic_coupling",
                        "weight": w
                    })

    # Compute network metrics
    pagerank_scores = nx.pagerank(G, weight="weight")
    degree_dict = dict(G.degree())

    # Community detection for topic clustering
    try:
        communities = list(greedy_modularity_communities(G))
    except Exception:
        communities = []

    node_cluster = {}
    for cluster_idx, comm in enumerate(communities):
        for node in comm:
            node_cluster[node] = (cluster_idx + 1) % len(CLUSTER_PALETTE)
    node_cluster["seed"] = 0

    nodes_data = []
    for node_id, data in G.nodes(data=True):
        item = dict(data)
        item["degree"] = degree_dict.get(node_id, 0)
        item["pagerank"] = round(pagerank_scores.get(node_id, 0.0), 4)
        item["cluster"] = node_cluster.get(node_id, 0)
        nodes_data.append(item)

    return {
        "nodes": nodes_data,
        "links": links,
        "clusters": CLUSTER_PALETTE,
        "stats": {
            "total_nodes": G.number_of_nodes(),
            "total_edges": len(links),
            "density": round(nx.density(G), 4)
        }
    }

def main():
    in_file = "data/enriched_references.json"
    out_file = "data/citation_graph.json"
    web_out = "web/data/citation_graph.json"
    os.makedirs("data", exist_ok=True)
    os.makedirs("web/data", exist_ok=True)

    if not os.path.exists(in_file):
        raise FileNotFoundError(f"{in_file} not found. Run enrich_metadata.py first.")

    with open(in_file, "r", encoding="utf-8") as f:
        enriched_refs = json.load(f)

    graph_data = build_citation_graph(enriched_refs)

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(graph_data, f, indent=2, ensure_ascii=False)
    with open(web_out, "w", encoding="utf-8") as f:
        json.dump(graph_data, f, indent=2, ensure_ascii=False)

    print(f"Graph built successfully: {graph_data['stats']['total_nodes']} nodes, {graph_data['stats']['total_edges']} edges.")

if __name__ == "__main__":
    main()
