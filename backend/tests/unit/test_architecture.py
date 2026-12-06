"""Architecture tests — onion dependency rule + SPE, enforced via AST (rule 28).

Rules asserted over every non-test module under backend/:
- domain imports no I/O/framework module and nothing from outer layers
- application imports no FastAPI/Redis/Celery/Kafka/LangChain/infrastructure
- interfaces imports no infrastructure at runtime (TYPE_CHECKING imports of
  composition.container for annotations are allowed and documented in deps.py)
- infrastructure never imports interfaces/composition
- core imports no upper layer
- only composition/ imports backend.infrastructure
- only composition/app_factory.py constructs FastAPI()
"""

import ast
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN_DOMAIN = {
    "asyncio",
    "celery",
    "confluent_kafka",
    "fastapi",
    "httpx",
    "kafka",
    "langchain",
    "langchain_community",
    "langchain_core",
    "prometheus_client",
    "pydantic_settings",
    "redis",
    "starlette",
}

# Application use cases are async orchestration (ports are async), so
# asyncio.wait_for timeouts are legitimate there — unlike the pure domain.
FORBIDDEN_APPLICATION = (FORBIDDEN_DOMAIN - {"asyncio"}) | {"prometheus_client"}


def _source_files() -> list[Path]:
    return [
        path
        for path in sorted(BACKEND_ROOT.rglob("*.py"))
        if "tests" not in path.parts and "__pycache__" not in path.parts
    ]


def _layer_of(path: Path) -> str:
    return path.relative_to(BACKEND_ROOT).parts[0]


def _imports(path: Path) -> list[tuple[str, bool]]:
    """Return (absolute module, under TYPE_CHECKING) for every import in a file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = ".".join(path.relative_to(BACKEND_ROOT).parts[:-1])
    found: list[tuple[str, bool]] = []

    def is_type_checking(node: ast.AST) -> bool:
        if isinstance(node, ast.Name):
            return node.id == "TYPE_CHECKING"
        if isinstance(node, ast.Attribute):
            return node.attr == "TYPE_CHECKING"
        return False

    def visit(node: ast.AST, in_type_checking: bool) -> None:
        for child in ast.iter_child_nodes(node):
            now = in_type_checking
            if isinstance(child, ast.If) and is_type_checking(child.test):
                for stmt in child.body:
                    visit(stmt, True)
                for stmt in child.orelse:
                    visit(stmt, in_type_checking)
                continue
            if isinstance(child, ast.Import):
                for alias in child.names:
                    found.append((alias.name, now))
            elif isinstance(child, ast.ImportFrom):
                if child.level:
                    parts = package.split(".")[: len(package.split(".")) - child.level + 1]
                    base = ".".join(parts)
                    module = f"{base}.{child.module}" if child.module else base
                else:
                    module = child.module or ""
                found.append((module, now))
            visit(child, now)

    visit(tree, False)
    return found


def _top(module: str) -> str:
    return module.split(".")[0]


def _is_backend(module: str) -> bool:
    return module == "backend" or module.startswith("backend.")


def _backend_layer(module: str) -> str | None:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 and parts[0] == "backend" else None


def test_domain_imports_no_forbidden_modules() -> None:
    for path in _source_files():
        if _layer_of(path) != "domain":
            continue
        for module, _ in _imports(path):
            assert _top(module) not in FORBIDDEN_DOMAIN, f"{path}: forbidden {module}"
            assert _backend_layer(module) not in {
                "application",
                "core",
                "infrastructure",
                "interfaces",
                "composition",
            }, f"{path}: domain imports outer layer {module}"


def test_application_imports_no_framework_or_outer_layers() -> None:
    for path in _source_files():
        if _layer_of(path) != "application":
            continue
        for module, _ in _imports(path):
            assert _top(module) not in FORBIDDEN_APPLICATION, f"{path}: forbidden {module}"
            assert _backend_layer(module) not in {
                "core",
                "infrastructure",
                "interfaces",
                "composition",
            }, f"{path}: application imports outer layer {module}"


def test_interfaces_imports_no_infrastructure_at_runtime() -> None:
    for path in _source_files():
        if _layer_of(path) != "interfaces":
            continue
        for module, in_type_checking in _imports(path):
            if in_type_checking:
                continue
            assert _backend_layer(module) != "infrastructure", (
                f"{path}: interfaces imports infrastructure ({module})"
            )
            assert _backend_layer(module) != "composition", (
                f"{path}: interfaces imports composition at runtime ({module})"
            )


def test_infrastructure_never_imports_interfaces_or_composition() -> None:
    for path in _source_files():
        if _layer_of(path) != "infrastructure":
            continue
        for module, _ in _imports(path):
            assert _backend_layer(module) not in {"interfaces", "composition"}, (
                f"{path}: infrastructure imports {module}"
            )


def test_core_imports_no_upper_layer() -> None:
    for path in _source_files():
        if _layer_of(path) != "core":
            continue
        for module, _ in _imports(path):
            assert _backend_layer(module) not in {
                "application",
                "infrastructure",
                "interfaces",
                "composition",
                "domain",
            }, f"{path}: core imports upper layer {module}"


def test_only_composition_imports_infrastructure() -> None:
    for path in _source_files():
        if _layer_of(path) == "composition":
            continue
        for module, in_type_checking in _imports(path):
            if in_type_checking:
                continue
            # Intra-layer imports (e.g. kafka_consumer -> kafka_producer
            # inside infrastructure/) are not cross-layer wiring.
            if _backend_layer(module) == _layer_of(path):
                continue
            assert _backend_layer(module) != "infrastructure", (
                f"{path}: only composition/ may import infrastructure, found {module}"
            )


def test_fastapi_constructed_only_in_app_factory() -> None:
    offenders: list[str] = []
    for path in _source_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = ""
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            if name == "FastAPI" and path.name != "app_factory.py":
                offenders.append(str(path))
    assert offenders == [], f"FastAPI() constructed outside app_factory.py: {offenders}"
