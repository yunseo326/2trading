"""Structured migration definitions for preserved external entry rules.

The preserved composite remains the parity oracle until every declared
component is emitted independently.  ``component_status`` prevents a textual
expression from being mistaken for an implemented atom.
"""
from __future__ import annotations

from .external_atomic import component_atom


def compile_component_expression(strategy: str, composite_atom: str, expression: str) -> dict:
    components = [item.strip() for item in expression.split("&") if item.strip()]
    if not components:
        raise ValueError(f"External strategy has no components: {strategy}")
    if len(components) != len(set(components)):
        raise ValueError(f"External strategy repeats a component: {strategy}")
    atoms = [component_atom(strategy, name) for name in components]
    entry_rule = ({"atom": atoms[0]} if len(atoms) == 1
                  else {"all": [{"atom": name} for name in atoms]})
    return {
        "strategy": strategy,
        "composite_atom": composite_atom,
        "operator": "ATOM" if len(components) == 1 else "ALL",
        "components": [{"label": label, "atom": atom}
                       for label, atom in zip(components, atoms)],
        "entry_rule": entry_rule,
        "component_status": "IMPLEMENTED_PENDING_FULL_UNIVERSE_PARITY",
        "parity_oracle": composite_atom,
    }


def compile_external_definitions(expressions: dict[str, str]) -> list[dict]:
    return [compile_component_expression(name, f"external__{name}", expression)
            for name, expression in expressions.items()]
