import argparse
import os
import sys
from typing import Optional

from article_map_maker.config import load_config
from article_map_maker.pipeline import build_literature_graph, discover_seed_inputs
from article_map_maker.server import serve_viewer
from scripts.build_graph import main as graph_main
from scripts.enrich_metadata import main as enrich_main
from scripts.extract_references import main as extract_main

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def resolve_pdf_path(pdf_path: Optional[str] = None) -> str:
    """Legacy single-PDF resolver preserved for v1 compatibility."""
    if pdf_path and os.path.exists(pdf_path):
        return pdf_path

    default_name = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
    if pdf_path:
        alt = os.path.join("..", "任务", "A - Strongly Relative", pdf_path)
        if os.path.exists(alt):
            return alt

    if os.path.exists(default_name):
        return default_name

    sibling_default = os.path.join("..", "任务", "A - Strongly Relative", default_name)
    if os.path.exists(sibling_default):
        return sibling_default

    pdfs = [f for f in os.listdir(".") if f.endswith(".pdf")]
    if pdfs:
        return pdfs[0]

    return default_name


def run_entire_pipeline(
    pdf_path: Optional[str] = None,
    dry_run: bool = False,
    skip_enrich: bool = False,
) -> bool:
    """Legacy single-PDF v1 pipeline preserved for backward compatibility."""
    resolved_pdf = resolve_pdf_path(pdf_path)
    if not os.path.exists(resolved_pdf):
        print(f"Error: Source PDF '{resolved_pdf}' not found. Please pass --pdf <path_to_pdf>")
        return False

    if dry_run:
        return True

    print(f">>> Stage 1: Extracting references from PDF: {resolved_pdf}...")
    extract_main(pdf_path=resolved_pdf)

    if not skip_enrich:
        print(">>> Stage 2: Enriching metadata via academic APIs (OpenAlex)...")
        enrich_main()
    else:
        print(">>> Stage 2: Skipping enrichment as requested.")

    print(">>> Stage 3: Building citation graph and clustering...")
    graph_main()

    print(">>> Pipeline completed successfully.")
    return True


def start_server(
    port: int = 8000,
    graph_path: Optional[str] = None,
    open_browser: bool = True,
    web_max_nodes: int = 300,
    web_max_edges: int = 1500,
) -> None:
    """Start the optional decoupled generic web viewer."""
    target_graph = graph_path
    if not target_graph:
        # Fallback to default output or legacy web/data/citation_graph.json if present
        for candidate in (
            "output/literature_graph.json",
            os.path.join("web", "data", "citation_graph.json"),
        ):
            if os.path.isfile(candidate):
                target_graph = candidate
                break

    serve_viewer(
        port=port,
        graph_path=target_graph,
        open_browser=open_browser,
        web_max_nodes=web_max_nodes,
        web_max_edges=web_max_edges,
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ArticleMapMaker v2.0 — Multi-Document Decoupled Literature Graph Engine"
    )

    # Multi-document v2 inputs (default: pure JSON output, no web server launched)
    parser.add_argument(
        "--pdfs",
        nargs="+",
        default=None,
        help="One or more academic PDF file paths (multi-document v2 mode)",
    )
    parser.add_argument(
        "--pdf-dir",
        type=str,
        default=None,
        help="Directory containing academic PDF files to ingest",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Recursively scan --pdf-dir for PDF files",
    )
    parser.add_argument(
        "--doi",
        nargs="+",
        default=None,
        help="One or more seed DOIs (requires online lookup or local cache)",
    )
    parser.add_argument(
        "--arxiv",
        nargs="+",
        default=None,
        help="One or more seed arXiv IDs (requires online lookup or local cache)",
    )

    # Configuration & explicit boolean switches
    parser.add_argument("--config", type=str, default=None, help="Path to JSON configuration file")
    online_group = parser.add_mutually_exclusive_group()
    online_group.add_argument(
        "--online",
        dest="online_lookup",
        action="store_true",
        default=None,
        help="Enable OpenAlex online lookup (overrides config)",
    )
    online_group.add_argument(
        "--offline",
        dest="online_lookup",
        action="store_false",
        default=None,
        help="Disable OpenAlex online lookup; pure offline mode (overrides config)",
    )

    ff_group = parser.add_mutually_exclusive_group()
    ff_group.add_argument(
        "--fail-fast",
        dest="fail_fast",
        action="store_true",
        default=None,
        help="Abort immediately if any single input fails (overrides config)",
    )
    ff_group.add_argument(
        "--no-fail-fast",
        dest="fail_fast",
        action="store_false",
        default=None,
        help="Skip failed inputs and record them in meta.failed_inputs (overrides config)",
    )

    parser.add_argument(
        "--max-papers",
        type=int,
        default=None,
        help="Maximum allowed seed inputs (default 50)",
    )
    parser.add_argument(
        "--depth",
        "--citation-depth",
        dest="citation_depth",
        type=int,
        default=None,
        help="Citation expansion hop depth: 1 = direct refs (default), 2 = refs of refs, etc.",
    )
    parser.add_argument(
        "--max-expanded-papers",
        type=int,
        default=None,
        help="Hard cap on total newly expanded hop-2+ papers (default 500)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help="Output path for normalized pointer-by-ID JSON (default: output/literature_graph.json)",
    )

    # Optional decoupled web viewer
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Launch optional generic static web viewer",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="Path to an exported literature graph JSON to mount when using --serve",
    )
    parser.add_argument("--port", type=int, default=8000, help="Web server port (default: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser on --serve")

    # Legacy v1 flags (preserved for full backward compatibility)
    parser.add_argument("--pdf", type=str, default=None, help="Single PDF path (v1 compatible or v2 with --output)")
    parser.add_argument("--all", action="store_true", help="[Legacy v1] Run v1 single-PDF pipeline and start server")
    parser.add_argument("--extract", action="store_true", help="[Legacy v1] Extract references from single PDF")
    parser.add_argument("--enrich", action="store_true", help="[Legacy v1] Enrich references via APIs")
    parser.add_argument("--graph", action="store_true", help="[Legacy v1] Build legacy v1 graph")
    parser.add_argument("--skip-enrich", action="store_true", help="[Legacy v1] Skip API enrichment")

    return parser


def _is_v2_data_mode(args: argparse.Namespace) -> bool:
    if any([args.pdfs, args.pdf_dir, args.doi, args.arxiv]):
        return True
    # Using --pdf alongside v2 options (--output, --config, --offline, --fail-fast, --max-papers)
    if args.pdf and not any([args.all, args.extract, args.enrich, args.graph]):
        return True
    return False


def main(argv: Optional[list] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    # Multi-document decoupled v2 mode (default: pure JSON data output, web viewer strictly optional)
    if _is_v2_data_mode(args):
        pdfs = list(args.pdfs or [])
        if args.pdf:
            pdfs.append(args.pdf)

        cfg = load_config(
            args.config,
            online_lookup=args.online_lookup,
            fail_fast=args.fail_fast,
            citation_depth=args.citation_depth,
            max_expanded_papers=args.max_expanded_papers,
            max_papers=args.max_papers,
            output_path=args.output,
        )
        seed_inputs = discover_seed_inputs(
            pdfs=pdfs,
            pdf_dir=args.pdf_dir,
            recursive=args.recursive,
            dois=args.doi,
            arxiv_ids=args.arxiv,
        )
        print(
            f">>> Building v2.0 Pointer-by-ID literature graph from {len(seed_inputs)} input(s) "
            f"(depth={cfg.citation_depth}, online_lookup={cfg.online_lookup}, fail_fast={cfg.fail_fast})..."
        )
        graph_doc = build_literature_graph(seed_inputs, config=cfg, write_output=True)
        stats = graph_doc["meta"]["stats"]
        for w in graph_doc["meta"]["warnings"]:
            print(f"[WARN] {w}")
        print(
            f">>> Done! Saved lossless graph to {cfg.output_path} "
            f"({stats['total_papers']} papers, {stats['total_seeds']} seeds, "
            f"{stats['shared_references']} shared refs, {stats['direct_citation_edges']} citations, "
            f"{stats['coupling_edges']} coupling links)."
        )

        if args.serve:
            start_server(
                port=args.port,
                graph_path=args.input or cfg.output_path,
                open_browser=not args.no_browser,
                web_max_nodes=cfg.web_max_nodes,
                web_max_edges=cfg.web_max_edges,
            )
        return 0

    # Standalone optional viewer mode (`--serve` with optional `--input <graph.json>`)
    if args.serve and not any([args.all, args.extract, args.enrich, args.graph]):
        cfg = load_config(args.config)
        start_server(
            port=args.port,
            graph_path=args.input,
            open_browser=not args.no_browser,
            web_max_nodes=cfg.web_max_nodes,
            web_max_edges=cfg.web_max_edges,
        )
        return 0

    # Legacy v1 workflow
    if len(sys.argv) == 1 and argv is None or args.all:
        success = run_entire_pipeline(pdf_path=args.pdf, skip_enrich=args.skip_enrich)
        if success:
            start_server(args.port, open_browser=not args.no_browser)
        return 0 if success else 1

    if args.extract:
        resolved = resolve_pdf_path(args.pdf)
        extract_main(pdf_path=resolved)
    if args.enrich:
        enrich_main()
    if args.graph:
        graph_main()
    if args.serve:
        start_server(args.port, graph_path=args.input, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
