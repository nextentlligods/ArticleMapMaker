from __future__ import annotations

import functools
import http.server
import json
import os
import socketserver
import urllib.parse
import webbrowser
from typing import Optional


def _default_web_dir() -> str:
    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.abspath(os.path.join(pkg_dir, "..", "web"))


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


class DecoupledViewerHandler(http.server.SimpleHTTPRequestHandler):
    """Serves static viewer assets from web/ and exposes the selected graph JSON at /api/graph.json."""

    def __init__(
        self,
        *args,
        directory: Optional[str] = None,
        graph_path: Optional[str] = None,
        web_max_nodes: int = 300,
        web_max_edges: int = 1500,
        **kwargs,
    ) -> None:
        self._graph_path = graph_path
        self._web_max_nodes = web_max_nodes
        self._web_max_edges = web_max_edges
        super().__init__(*args, directory=directory, **kwargs)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/graph.json":
            self._serve_graph_json()
            return
        if parsed.path == "/api/meta":
            self._serve_meta_json()
            return
        super().do_GET()

    def _serve_meta_json(self) -> None:
        has_graph = bool(self._graph_path and os.path.isfile(self._graph_path))
        payload = {
            "has_graph": has_graph,
            "graph_file": os.path.basename(self._graph_path) if has_graph and self._graph_path else None,
            "web_max_nodes": self._web_max_nodes,
            "web_max_edges": self._web_max_edges,
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_graph_json(self) -> None:
        if not self._graph_path or not os.path.isfile(self._graph_path):
            body = json.dumps({"error": "No graph JSON configured. Load a local JSON file in the UI."}).encode("utf-8")
            self.send_response(404)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        with open(self._graph_path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def create_viewer_server(
    port: int = 8000,
    graph_path: Optional[str] = None,
    web_dir: Optional[str] = None,
    web_max_nodes: int = 300,
    web_max_edges: int = 1500,
) -> ReusableTCPServer:
    target_web_dir = web_dir or _default_web_dir()
    resolved_graph = os.path.abspath(graph_path) if graph_path else None
    handler = functools.partial(
        DecoupledViewerHandler,
        directory=target_web_dir,
        graph_path=resolved_graph,
        web_max_nodes=web_max_nodes,
        web_max_edges=web_max_edges,
    )
    return ReusableTCPServer(("127.0.0.1", port), handler)


def serve_viewer(
    port: int = 8000,
    graph_path: Optional[str] = None,
    web_dir: Optional[str] = None,
    open_browser: bool = True,
    web_max_nodes: int = 300,
    web_max_edges: int = 1500,
) -> None:
    """Start the optional generic web visualizer serving an arbitrary exported JSON file."""
    with create_viewer_server(
        port=port,
        graph_path=graph_path,
        web_dir=web_dir,
        web_max_nodes=web_max_nodes,
        web_max_edges=web_max_edges,
    ) as httpd:
        url = f"http://localhost:{port}"
        print(f"\nServing Generic Literature Graph Viewer at {url}")
        if graph_path:
            print(f"Mounted JSON dataset: {os.path.abspath(graph_path)}")
        else:
            print("No dataset mounted; drag and drop any literature_graph.json into the browser.")
        print("Press Ctrl+C to stop.")
        if open_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")
