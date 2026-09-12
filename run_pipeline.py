import os
import sys
import argparse
import http.server
import socketserver
import webbrowser
from scripts.extract_references import main as extract_main
from scripts.enrich_metadata import main as enrich_main
from scripts.build_graph import main as graph_main

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

def resolve_pdf_path(pdf_path: str = None) -> str:
    if pdf_path and os.path.exists(pdf_path):
        return pdf_path

    default_name = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
    if pdf_path:
        # Check relative to sibling folder
        alt = os.path.join("..", "任务", "A - Strongly Relative", pdf_path)
        if os.path.exists(alt):
            return alt

    if os.path.exists(default_name):
        return default_name

    sibling_default = os.path.join("..", "任务", "A - Strongly Relative", default_name)
    if os.path.exists(sibling_default):
        return sibling_default

    # Fallback to any PDF in current directory
    pdfs = [f for f in os.listdir(".") if f.endswith(".pdf")]
    if pdfs:
        return pdfs[0]

    return default_name

def run_entire_pipeline(pdf_path: str = None, dry_run: bool = False, skip_enrich: bool = False) -> bool:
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

def start_server(port: int = 8000):
    web_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
    os.chdir(web_dir)
    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("", port), handler) as httpd:
        url = f"http://localhost:{port}"
        print(f"\n Serving Citation Network Visualizer at {url}")
        print("Press Ctrl+C to stop.")
        try:
            webbrowser.open(url)
        except Exception:
            pass
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")

def main():
    parser = argparse.ArgumentParser(description="Citation Network Pipeline Runner (ArticleMapMaker)")
    parser.add_argument("--all", action="store_true", help="Run full pipeline and start web server")
    parser.add_argument("--pdf", type=str, default=None, help="Path to academic PDF paper")
    parser.add_argument("--extract", action="store_true", help="Extract references from PDF")
    parser.add_argument("--enrich", action="store_true", help="Enrich metadata via APIs")
    parser.add_argument("--graph", action="store_true", help="Build network graph")
    parser.add_argument("--serve", action="store_true", help="Launch web visualization server")
    parser.add_argument("--skip-enrich", action="store_true", help="Skip API queries and use cached data")
    parser.add_argument("--port", type=int, default=8000, help="Web server port")

    args = parser.parse_args()

    if len(sys.argv) == 1 or args.all:
        success = run_entire_pipeline(pdf_path=args.pdf, skip_enrich=args.skip_enrich)
        if success:
            start_server(args.port)
        return

    if args.extract:
        resolved = resolve_pdf_path(args.pdf)
        extract_main(pdf_path=resolved)
    if args.enrich:
        enrich_main()
    if args.graph:
        graph_main()
    if args.serve:
        start_server(args.port)

if __name__ == "__main__":
    main()
