# Repository Guidelines

## Project Structure & Module Organization

Headroom is a Python package with Rust extensions. Core Python code lives in `headroom/`, organized by feature areas such as `transforms/`, `compression/`, `telemetry/`, `integrations/`, `subscription/`, and `dashboard/`. Rust crates live in `crates/`: `headroom-core`, `headroom-py`, `headroom-proxy`, and `headroom-parity`. Python tests are under `tests/`; Rust tests are colocated in each crate. Supporting material includes `docs/`, `examples/`, `benchmarks/`, `e2e/`, `scripts/`, and `sql/`.

## Build, Test, and Development Commands

- `uv sync --extra dev`: install Python development dependencies.
- `uv run pytest`: run the Python test suite configured in `pyproject.toml`.
- `uv run ruff check .` and `uv run ruff format .`: lint and format Python.
- `uv run mypy headroom`: type-check Python modules.
- `make test`: run `cargo test --workspace` for Rust crates.
- `make fmt-check` / `make fmt`: check or apply Rust formatting.
- `make lint`: run `cargo clippy --workspace -- -D warnings`.
- `make ci-precheck`: run local pre-push Rust, Python, and commitlint gates.

Use an activated virtual environment for targets that import the Rust Python extension, such as `make test-parity`.

## Coding Style & Naming Conventions

Python targets 3.10+ and uses Ruff with 100-character lines, double quotes, spaces, import sorting, and PEP 8 rules. Add type hints to public APIs. Use `snake_case` for Python functions, modules, and tests. Rust code must pass `cargo fmt` and `clippy -D warnings`; use `snake_case` functions/modules and `CamelCase` types.

## Testing Guidelines

Python tests use pytest. Name files `test_*.py` and test functions `test_*`. Prefer focused regression tests for bug fixes and edge cases for transforms, proxy behavior, and provider integrations. Mark slow, live, or real-provider tests with existing pytest markers. New behavior should keep or improve coverage; use `uv run pytest --cov=headroom` locally.

## Commit & Pull Request Guidelines

Commits follow conventional commits, enforced by commitlint. Valid types include `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, `style`, `parity`, and `revert`; examples: `fix(proxy): preserve cache-control headers` or `docs(cli): clarify install flow`.

For PRs, follow `CONTRIBUTING.md`: keep one logical change per PR, include tests, update `CHANGELOG.md` for user-facing changes, and add a `Real behavior proof` section with exact commands, environment, observed result, and anything not tested. Dependency additions or version bumps need written supply-chain justification.

## Security & Configuration Tips

Never commit secrets or provider keys. Start from `.env.example` or `.env.act.example`, keep local overrides untracked, and review `SECURITY.md` before changing authentication, proxying, telemetry, or dependency behavior.
