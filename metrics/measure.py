#!/usr/bin/env python3
"""Measure package coupling from Python imports using the challenge's fixed rubric."""

import argparse
import ast
import csv
from pathlib import Path


def component_name(path: Path, root: Path) -> str:
    return ".".join(path.relative_to(root).with_suffix("").parts)


def imported_components(tree: ast.AST, module: str, known: set[str], package: str) -> set[str]:
    dependencies: set[str] = set()
    current_package = module.rpartition(".")[0]

    def add_candidate(candidate: str) -> None:
        if candidate.startswith(package + "."):
            candidate = candidate[len(package) + 1 :]
        if candidate in known and candidate != module:
            dependencies.add(candidate)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add_candidate(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = current_package.split(".") if current_package else []
                ascend = node.level - 1
                if ascend <= len(base_parts):
                    base = ".".join(base_parts[: len(base_parts) - ascend])
                else:
                    base = ""
                if node.module:
                    base = ".".join(part for part in (base, node.module) if part)
            else:
                base = node.module or ""
            if base:
                add_candidate(base)
            for alias in node.names:
                if alias.name != "*":
                    add_candidate(".".join(part for part in (base, alias.name) if part))
    return dependencies


def abstract_class(node: ast.ClassDef) -> bool:
    return any(
        (ast.unparse(base).split(".")[-1] in {"Protocol", "ABC"})
        for base in node.bases
    )


def measure(source: Path) -> list[dict[str, float | int | str]]:
    root = source.resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Source directory does not exist: {root}")
    files = sorted(path for path in root.rglob("*.py") if path.name != "__init__.py")
    if not files:
        raise ValueError(f"No Python components found under {root}")
    components = {component_name(path, root): path for path in files}
    package = root.name
    graph: dict[str, set[str]] = {}
    abstract_counts: dict[str, tuple[int, int]] = {}

    for module, path in components.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        graph[module] = imported_components(tree, module, set(components), package)
        classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
        abstract_counts[module] = (sum(abstract_class(node) for node in classes), len(classes))

    ca = {module: 0 for module in components}
    for dependencies in graph.values():
        for dependency in dependencies:
            ca[dependency] += 1

    rows = []
    for module in sorted(components):
        ce = len(graph[module])
        incoming = ca[module]
        instability = ce / (ce + incoming) if ce + incoming else 0.0
        abstract, total = abstract_counts[module]
        abstractness = abstract / total if total else 0.0
        distance = abs(abstractness + instability - 1)
        rows.append(
            {
                "component": module,
                "ca": incoming,
                "ce": ce,
                "i": round(instability, 2),
                "a": round(abstractness, 2),
                "d": round(distance, 2),
            }
        )
    return rows


def write_plot(rows: list[dict[str, float | int | str]], output: Path, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axis = plt.subplots(figsize=(9, 7))
    axis.plot([0, 1], [1, 0], color="gray", linestyle="--", label="Main Sequence (A + I = 1)")
    axis.scatter([row["i"] for row in rows], [row["a"] for row in rows])
    for index, row in enumerate(rows):
        vertical_offset = (5 + 10 * (index % 6)) * (-1 if row["a"] > 0.9 else 1)
        horizontal_offset = 5 if index % 2 == 0 else -5
        alignment = "left" if index % 2 == 0 else "right"
        axis.annotate(
            str(row["component"]),
            (row["i"], row["a"]),
            xytext=(horizontal_offset, vertical_offset),
            textcoords="offset points",
            horizontalalignment=alignment,
            fontsize=8,
        )
    axis.set(xlim=(-0.05, 1.05), ylim=(-0.05, 1.05), xlabel="Instability (I)", ylabel="Abstractness (A)", title=title)
    axis.grid(True, alpha=0.25)
    axis.legend(loc="best")
    fig.tight_layout()
    fig.savefig(output, dpi=160)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to app/helpdesk/ in the checkout to measure")
    parser.add_argument("name", help="Result name, for example v1-coupled")
    parser.add_argument("--results", type=Path, default=Path(__file__).parent / "results")
    args = parser.parse_args()

    args.results.mkdir(parents=True, exist_ok=True)
    rows = measure(args.source)
    csv_path = args.results / f"{args.name}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["component", "ca", "ce", "i", "a", "d"])
        writer.writeheader()
        writer.writerows(rows)
    write_plot(rows, args.results / f"{args.name}.png", f"A × I — {args.name}")
    print(f"Wrote {csv_path} and {args.results / (args.name + '.png')}")


if __name__ == "__main__":
    main()
