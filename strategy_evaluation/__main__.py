"""python -m strategy_evaluation run --definition ... --snapshot ..."""
import argparse
import json
from pathlib import Path
from .storage import run_experiment, rebuild_indexes


def main():
    parser = argparse.ArgumentParser(description="Unified Core v6 research execution")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--definition", type=Path, required=True)
    run.add_argument("--snapshot", type=Path, required=True)
    run.add_argument("--output-root", type=Path)
    index = commands.add_parser("index")
    index.add_argument("--output-root", type=Path, default=Path("experiments"))
    commands.add_parser("catalog-legacy")
    pipeline = commands.add_parser("pipeline")
    pipeline.add_argument("--definition", type=Path, required=True)
    pipeline_index = commands.add_parser("pipeline-index")
    pipeline_index.add_argument("--output-root", type=Path, default=Path("experiments/pipeline_runs"))
    atom_eda = commands.add_parser("atom-eda", help="Versioned descriptive EDA for canonical atoms")
    selection = atom_eda.add_mutually_exclusive_group(required=True)
    selection.add_argument("--atoms", nargs="+")
    selection.add_argument("--all-atoms", action="store_true")
    atom_eda.add_argument("--horizons", nargs="+", type=int, default=[1, 5, 20])
    atom_eda.add_argument("--catalog", type=Path)
    atom_eda.add_argument("--profile", type=Path)
    atom_eda.add_argument("--output-root", type=Path)
    atom_eda_index = commands.add_parser("atom-eda-index", help="Rebuild the atom EDA registry")
    atom_eda_index.add_argument("--output-root", type=Path)
    atom_posthoc = commands.add_parser("atom-posthoc", help="Versioned post-hoc analysis for canonical atoms")
    atom_posthoc.add_argument("--definition", type=Path)
    atom_posthoc.add_argument("--resume")
    atom_posthoc.add_argument("--status-run", type=Path)
    atom_posthoc.add_argument("--verify-run", type=Path)
    atom_posthoc.add_argument("--rebuild-registry", action="store_true")
    sweep = commands.add_parser("sweep")
    sweep.add_argument("--definition", type=Path, required=True)
    sweep.add_argument("--variants", type=Path, required=True)
    sweep.add_argument("--snapshot", type=Path, required=True)
    sweep.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        definition = json.loads(args.definition.read_text(encoding="utf-8"))
        print(run_experiment(definition, args.snapshot, args.output_root))
    elif args.command == "index":
        rebuild_indexes(args.output_root)
    elif args.command == "catalog-legacy":
        from .catalog import build_legacy_catalog
        print(json.dumps(build_legacy_catalog(), ensure_ascii=False))
    elif args.command == "pipeline":
        from .pipeline import run_pipeline
        print(run_pipeline(args.definition))
    elif args.command == "pipeline-index":
        from .pipeline import rebuild_pipeline_registry
        print(rebuild_pipeline_registry(args.output_root))
    elif args.command == "atom-eda":
        from .atom_eda import (DEFAULT_CATALOG, DEFAULT_OUTPUT_ROOT, DEFAULT_PROFILE,
                               catalog_selectors, run_atom_eda)
        catalog_path = args.catalog or DEFAULT_CATALOG
        atoms = args.atoms
        if args.all_atoms:
            path = catalog_path.resolve() if catalog_path.is_absolute() else (Path.cwd() / catalog_path).resolve()
            atoms = catalog_selectors(json.loads(path.read_text(encoding="utf-8")))
        print(run_atom_eda(atoms, catalog_path=catalog_path, profile_path=args.profile or DEFAULT_PROFILE,
                           output_root=args.output_root or DEFAULT_OUTPUT_ROOT,
                           horizons=tuple(args.horizons)))
    elif args.command == "atom-eda-index":
        from .atom_eda import DEFAULT_OUTPUT_ROOT, rebuild_atom_eda_registry
        print(rebuild_atom_eda_registry(args.output_root or DEFAULT_OUTPUT_ROOT))
    elif args.command == "atom-posthoc":
        from .atom_posthoc import (DEFAULT_OUTPUT_ROOT as POSTHOC_ROOT,
                                   rebuild_registry, run_posthoc, status_run, verify_run)
        actions = sum(bool(item) for item in
                      (args.definition, args.status_run, args.verify_run, args.rebuild_registry))
        if actions != 1:
            parser.error("atom-posthoc requires exactly one of --definition, --status-run, --verify-run, --rebuild-registry")
        if args.status_run:
            print(json.dumps(status_run(args.status_run), ensure_ascii=False, indent=2))
        elif args.verify_run:
            result = verify_run(args.verify_run)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            if result["verification_status"] not in {"PASS", "NOT_READY"}:
                raise SystemExit(2)
        elif args.rebuild_registry:
            print(rebuild_registry(POSTHOC_ROOT))
        else:
            print(run_posthoc(args.definition, resume_run_id=args.resume))
    else:
        from copy import deepcopy
        base = json.loads(args.definition.read_text(encoding="utf-8"))
        variants = json.loads(args.variants.read_text(encoding="utf-8"))
        # Full parameter sets are intentional: no ambiguous shallow/recursive override semantics.
        for variant in variants:
            if not {"name", "changes", "parameters"}.issubset(variant):
                raise ValueError("Each variant requires name, changes and full parameters")
        failures = []
        for variant in variants:
            d = deepcopy(base)
            d.update(parameters=variant["parameters"], changes=variant["changes"], variant=variant["name"])
            try:
                print(run_experiment(d, args.snapshot, args.output_root))
            except Exception as exc:
                failures.append(f"{variant['name']}: {exc}")
        if failures:
            raise RuntimeError("Sweep failures preserved in registry: " + "; ".join(failures))


if __name__ == "__main__":
    main()
