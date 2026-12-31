"""Run the QEC Graph console on the loopback interface."""
import argparse
from pathlib import Path
from .server import console


def main():
    samples = Path('test-sources/arxiv-sources/manifest.json')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path.home() / 'Workspace' / 'QEC-database',
                        help='Writable database (default: ~/Workspace/QEC-database)')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--open', action='store_true', help='Open the local console in your browser')
    parser.add_argument('--manifest', type=Path, default=samples if samples.is_file() else None)
    parser.add_argument('--reference', type=Path, help='Optional, separate read-only machine directory')
    parser.add_argument('--reference-release', help='Pin the read-only comparison corpus')
    args = parser.parse_args()
    reference = args.workspace / '.qecgraph' / 'reference'
    if not args.reference and not args.reference_release and (reference / 'CURRENT.json').is_file():
        args.reference = reference
    launch = vars(args).pop('open')
    try:
        with console(**vars(args)) as server:
            url = f'http://127.0.0.1:{server.server_port}/'
            print(f'QEC Graph · {url}', flush=True)
            if launch:
                import webbrowser
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
