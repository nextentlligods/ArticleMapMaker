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

def run_entire_pipeline(dry_run: bool = False, skip_enrich: bool = False) -> bool:
    pdf_file = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
    if not os.path.exists(pdf_file):
        print(f"Error: Source PDF '{pdf_file}' not found.")
        return False

    if dry_run:
        return True

    print(">>> Stage 1: Extracting references from PDF...")
    extract_main()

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
    parser = argparse.ArgumentParser(description="Citation Network Pipeline Runner")
    parser.add_argument("--all", action="store_true", help="Run full pipeline and start web server")
    parser.add_argument("--extract", action="store_true", help="Extract references from PDF")
    parser.add_argument("--enrich", action="store_true", help="Enrich metadata via APIs")
    parser.add_argument("--graph", action="store_true", help="Build network graph")
    parser.add_argument("--serve", action="store_true", help="Launch web visualization server")
    parser.add_argument("--skip-enrich", action="store_true", help="Skip API queries and use cached data")
    parser.add_argument("--port", type=int, default=8000, help="Web server port")

    args = parser.parse_args()

    if len(sys.argv) == 1 or args.all:
        success = run_entire_pipeline(skip_enrich=args.skip_enrich)
        if success:
            start_server(args.port)
        return

    if args.extract:
        extract_main()
    if args.enrich:
        enrich_main()
    if args.graph:
        graph_main()
    if args.serve:
        start_server(args.port)

if __name__ == "__main__":
    main()
