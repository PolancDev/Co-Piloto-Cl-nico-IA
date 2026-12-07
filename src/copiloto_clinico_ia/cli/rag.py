"""CLI local del banco documental sintético."""

import argparse
import json
import sys
from pathlib import Path
from typing import cast

from copiloto_clinico_ia import rag_bench, rag_evaluation


def _index_dir(value: str) -> Path:
    expected_runtime = rag_bench.REPO_ROOT / "data/runtime"
    runtime = expected_runtime.resolve()
    path = Path(value).resolve()
    if runtime != expected_runtime or path == runtime or not path.is_relative_to(runtime):
        raise argparse.ArgumentTypeError("El índice debe estar dentro de data/runtime/.")
    return path


def main() -> int:
    """Procesa argumentos y muestra el resultado sin acceder directamente a adaptadores."""
    parser = argparse.ArgumentParser(description="Banco RAG local de documentos sintéticos.")
    commands = parser.add_subparsers(dest="command", required=True)
    index_parser = commands.add_parser("index", help="Indexar en un directorio nuevo.")
    index_parser.add_argument("--index-dir", required=True, type=_index_dir)
    search_parser = commands.add_parser("search", help="Buscar en un índice completo.")
    search_parser.add_argument("--index-dir", required=True, type=_index_dir)
    search_parser.add_argument("--query", required=True, help="Consulta sintética.")
    search_parser.add_argument("--top-k", type=int, help="Número máximo de fragmentos.")
    evaluate_parser = commands.add_parser("evaluate", help="Evaluar el banco sintético.")
    evaluate_parser.add_argument("--index-dir", required=True, type=_index_dir)
    evaluate_parser.add_argument("--output-dir", required=True, type=_index_dir)
    args = parser.parse_args()
    try:
        if args.command == "index":
            output = rag_bench.index(index_dir=args.index_dir)
        elif args.command == "search":
            output = rag_bench.search(index_dir=args.index_dir, query=args.query, top_k=args.top_k)
        else:
            output = rag_evaluation.run(index_dir=args.index_dir, output_dir=args.output_dir)
    except FileExistsError:
        if args.command == "evaluate":
            print("La salida ya existe; usa un directorio nuevo.", file=sys.stderr)
        else:
            print("El índice ya existe; usa un directororio nuevo.", file=sys.stderr)
        return 1
    except Exception:  # noqa: BLE001
        # Frontera de CLI: no mostrar consultas, rutas sensibles ni trazas de proveedores.
        print(
            "Error en el banco RAG; comprueba el manifiesto y la configuración "
            "o usa un índice nuevo.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if args.command == "evaluate" and not cast(dict[str, object], output["metrics"])["official"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
