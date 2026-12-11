import json
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
import pytest

from article_map_maker.server import create_viewer_server


def test_decoupled_viewer_server_serves_mounted_graph_and_generic_html(tmp_path):
    sample_graph = {
        "schema_version": "2.0",
        "meta": {"stats": {"total_papers": 2, "total_seeds": 1}},
        "seeds": ["W1"],
        "clusters": {"0": {"id": 0, "name": "General CS", "color": "#457b9d", "paper_ids": ["W1", "W2"]}},
        "papers": {
            "W1": {"id": "W1", "is_seed": True, "title": "Seed 1", "cites": ["W2"], "cited_by": [], "cited_by_seeds": [], "coupled_with": [], "metrics": {"citations": 10, "cluster": 0}},
            "W2": {"id": "W2", "is_seed": False, "title": "Ref 1", "cites": [], "cited_by": ["W1"], "cited_by_seeds": ["W1"], "coupled_with": [], "metrics": {"citations": 200, "cluster": 0, "seed_citation_count": 1}},
        },
    }
    graph_file = tmp_path / "custom_survey.json"
    graph_file.write_text(json.dumps(sample_graph), encoding="utf-8")

    server = create_viewer_server(port=0, graph_path=str(graph_file), web_max_nodes=250, web_max_edges=1200)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
            assert "ArticleMapMaker" in html
            assert "PhononCiteNet" not in html
            assert "graph_adapter.js" in html

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=5) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            assert meta["has_graph"] is True
            assert meta["graph_file"] == "custom_survey.json"
            assert meta["web_max_nodes"] == 250

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/graph.json", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            assert data["schema_version"] == "2.0"
            assert "W1" in data["papers"]
    finally:
        server.shutdown()
        server.server_close()


def test_decoupled_viewer_server_without_mounted_graph_returns_404_on_api():
    server = create_viewer_server(port=0, graph_path=None)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=5) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            assert meta["has_graph"] is False

        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/graph.json", timeout=5)
        assert exc_info.value.code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_js_graph_adapter_v2_pruning_and_v1_compat():
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js not available in PATH")

    js_script = r"""
const assert = require("assert");
const GraphAdapter = require("./web/js/graph_adapter.js");

const v2 = {
  schema_version: "2.0",
  meta: { stats: { total_papers: 5, total_seeds: 2 } },
  seeds: ["S1", "S2"],
  clusters: { "0": { id: 0, name: "Cluster A", color: "#457b9d", paper_ids: ["S1", "S2", "R_SHARED", "R_HIGH", "R_LOW"] } },
  papers: {
    S1: { id: "S1", is_seed: true, title: "Seed 1", cites: ["S2", "R_SHARED", "R_HIGH", "R_LOW"], cited_by: [], cited_by_seeds: [], coupled_with: [], metrics: { citations: 0, pagerank: 0.1, degree: 4, cluster: 0, seed_citation_count: 0 } },
    S2: { id: "S2", is_seed: true, title: "Seed 2", cites: ["R_SHARED"], cited_by: ["S1"], cited_by_seeds: ["S1"], coupled_with: [], metrics: { citations: 5, pagerank: 0.1, degree: 2, cluster: 0, seed_citation_count: 1 } },
    R_SHARED: { id: "R_SHARED", is_seed: false, title: "Shared Ref", cites: [], cited_by: ["S1", "S2"], cited_by_seeds: ["S1", "S2"], coupled_with: [{ id: "R_HIGH", weight: 0.25 }], metrics: { citations: 10, pagerank: 0.2, degree: 3, cluster: 0, seed_citation_count: 2 } },
    R_HIGH: { id: "R_HIGH", is_seed: false, title: "High Cited Ref", cites: [], cited_by: ["S1"], cited_by_seeds: ["S1"], coupled_with: [{ id: "R_SHARED", weight: 0.25 }], metrics: { citations: 5000, pagerank: 0.3, degree: 2, cluster: 0, seed_citation_count: 1 } },
    R_LOW: { id: "R_LOW", is_seed: false, title: "Low Cited Ref", cites: [], cited_by: ["S1"], cited_by_seeds: ["S1"], coupled_with: [], metrics: { citations: 1, pagerank: 0.01, degree: 1, cluster: 0, seed_citation_count: 1 } }
  }
};

const norm = GraphAdapter.normalize(v2);
assert.strictEqual(norm.schemaVersion, "2.0");
assert.strictEqual(norm.seeds.length, 2);
assert.strictEqual(norm.nodes.length, 5);

// Budget pruning to 3 nodes must retain both seeds + R_SHARED (highest co-citation priority)
const pruned = GraphAdapter.buildViewGraph(norm, { maxNodes: 3, maxEdges: 10 });
const keptIds = new Set(pruned.nodes.map(n => n.id));
assert.strictEqual(pruned.nodes.length, 3);
assert(keptIds.has("S1"));
assert(keptIds.has("S2"));
assert(keptIds.has("R_SHARED"));
assert.strictEqual(pruned.pruned, true);
assert(pruned.links.some(l => l.type === "seed_citation"));

// Shared-only filter keeps S1, S2, R_SHARED
const sharedView = GraphAdapter.buildViewGraph(norm, { maxNodes: 300, onlyShared: true });
assert.strictEqual(sharedView.nodes.length, 3);

// Legacy v1 compatibility
const v1 = {
  nodes: [{ id: "seed", title: "Old Seed", hop: 0, citations: 0, cluster: 0 }, { id: "ref_1", title: "Old Ref", hop: 1, citations: 50, cluster: 0 }],
  links: [{ source: "seed", target: "ref_1", type: "cites", weight: 1.0 }],
  clusters: [{ id: 0, name: "Legacy", color: "#457b9d" }]
};
const normV1 = GraphAdapter.normalize(v1);
assert.strictEqual(normV1.schemaVersion, "1.0");
assert.strictEqual(normV1.seeds.length, 1);
console.log("ADAPTER_OK");
"""
    proc = subprocess.run([node_bin, "-e", js_script], capture_output=True, text=True, check=True)
    assert "ADAPTER_OK" in proc.stdout
