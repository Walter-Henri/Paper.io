"""
analyze_arch.py — raio-x completo do projeto TerritórIO (Paper.io-main)
Puxa módulos, classes, métodos, funções, constantes, docstrings, dependências, eventos/gatilhos,
cobertura de testes e documentação Markdown, e grava o resultado em arch_data.js e arch_tree.json.
"""

import ast
import json
from pathlib import Path
from typing import Any, Dict, List, Set

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
TESTS_DIR = ROOT / "tests"


def clean_doc(doc: str | None, max_len: int = 400) -> str:
    if not doc:
        return ""
    return doc.strip()[:max_len]


def format_args(args: ast.arguments) -> str:
    parts = [a.arg for a in args.args]
    if args.vararg:
        parts.append(f"*{args.vararg.arg}")
    if args.kwarg:
        parts.append(f"**{args.kwarg.arg}")
    return ", ".join(parts)


def parse_tests() -> Dict[str, Set[str]]:
    tested_modules: Set[str] = set()
    tested_symbols: Set[str] = set()
    for tf in sorted(TESTS_DIR.glob("*.py")):
        try:
            tree = ast.parse(tf.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith("src"):
                    tested_modules.add(node.module)
                for alias in node.names:
                    tested_symbols.add(alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("src"):
                        tested_modules.add(alias.name)
    return {"modules": tested_modules, "symbols": tested_symbols}


def analyze_file(path: Path) -> Dict[str, Any]:
    rel = path.relative_to(ROOT).as_posix()
    mod_name = rel[:-3].replace("/", ".")
    if mod_name.endswith(".__init__"):
        mod_name = mod_name[:-9]

    source = path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(source)
    doc = clean_doc(ast.get_docstring(tree), 600)
    lines = len(source.splitlines())

    imports: List[str] = []
    ext_imports: List[str] = []
    classes: List[Dict[str, Any]] = []
    functions: List[Dict[str, Any]] = []
    constants: List[Dict[str, Any]] = []
    events: List[str] = []

    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("src"):
                    imports.append(alias.name)
                else:
                    ext_imports.append(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith("src"):
                imports.append(node.module)
            else:
                ext_imports.append(node.module.split(".")[0])
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    constants.append({"name": target.id, "line": node.lineno})
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id.isupper():
                constants.append({"name": node.target.id, "line": node.lineno})
        elif isinstance(node, ast.ClassDef):
            methods = []
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    sig = f"{item.name}({format_args(item.args)})"
                    methods.append({
                        "name": item.name,
                        "sig": sig,
                        "line": item.lineno,
                        "doc": clean_doc(ast.get_docstring(item), 250),
                    })
                    if any(k in item.name for k in ("handle", "on_", "trigger", "apply", "spawn", "claim", "resolve", "update")):
                        events.append(f"{node.name}.{item.name}")
            classes.append({
                "name": node.name,
                "line": node.lineno,
                "doc": clean_doc(ast.get_docstring(node), 350),
                "methods": methods,
            })
        elif isinstance(node, ast.FunctionDef):
            sig = f"{node.name}({format_args(node.args)})"
            functions.append({
                "name": node.name,
                "sig": sig,
                "line": node.lineno,
                "doc": clean_doc(ast.get_docstring(node), 250),
            })
            if any(k in node.name for k in ("handle", "on_", "trigger", "apply", "spawn", "claim", "resolve", "main", "run")):
                events.append(node.name)

    return {
        "module": mod_name,
        "path": rel,
        "lines": lines,
        "doc": doc,
        "imports": sorted(set(imports)),
        "ext_imports": sorted(set(ext_imports)),
        "constants": constants,
        "classes": classes,
        "functions": functions,
        "events": sorted(set(events)),
    }


def collect_docs() -> List[Dict[str, str]]:
    docs = []
    md_files = sorted([
        p for p in ROOT.rglob("*.md")
        if ".git" not in p.parts and "node_modules" not in p.parts
    ])
    for p in md_files:
        rel = p.relative_to(ROOT).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        docs.append({
            "path": rel,
            "title": p.stem,
            "content": text[:12000],
        })
    return docs


def main() -> None:
    test_info = parse_tests()
    py_files = [ROOT / "main.py"] + sorted(SRC_DIR.rglob("*.py"))
    modules = []
    for f in py_files:
        if f.name == "__init__.py":
            continue
        info = analyze_file(f)
        is_tested = info["module"] in test_info["modules"] or any(
            c["name"] in test_info["symbols"] for c in info["classes"]
        ) or any(fn["name"] in test_info["symbols"] for fn in info["functions"])
        info["tested"] = is_tested
        modules.append(info)

    dependents_map: Dict[str, List[str]] = {m["module"]: [] for m in modules}
    for m in modules:
        for dep in m["imports"]:
            if dep in dependents_map:
                dependents_map[dep].append(m["module"])

    for m in modules:
        m["dependents"] = sorted(dependents_map[m["module"]])

    def layer_for(mod: str) -> str:
        if mod.startswith("src.config") or mod in ("src.core.log_setup", "src.systems.assets"):
            return "config"
        if mod in ("main", "src.core.game", "src.core.brazil_maps"):
            return "core"
        if mod.startswith("src.entities"):
            return "entities"
        if mod.startswith("src.systems"):
            return "systems"
        if mod.startswith("src.ui"):
            return "ui"
        return "other"

    for m in modules:
        m["layer"] = layer_for(m["module"])

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "1.3.41"

    payload = {
        "project": "TerritórIO: Edição Brasil",
        "version": version,
        "total_modules": len(modules),
        "tested_modules": sum(1 for m in modules if m["tested"]),
        "total_classes": sum(len(m["classes"]) for m in modules),
        "total_functions": sum(
            len(m["functions"]) + sum(len(c["methods"]) for c in m["classes"])
            for m in modules
        ),
        "total_constants": sum(len(m["constants"]) for m in modules),
        "modules": modules,
        "docs": collect_docs(),
    }

    json_out = ROOT / "site" / "public" / "data" / "arch_tree.json"
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    js_out = ROOT / "arch_data.js"
    js_out.write_text(
        "window.ARCH_DATA = " + json.dumps(payload, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    print(f"Generated {json_out} and {js_out}: {len(modules)} modules, {payload['total_constants']} constants, {len(payload['docs'])} docs")


if __name__ == "__main__":
    main()
