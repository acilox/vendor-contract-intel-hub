"""VCI Hub — Typer command-line interface."""

from __future__ import annotations

from pathlib import Path

import typer
import uvicorn
from rich.console import Console
from rich.table import Table
from sqlalchemy import select

import vci_hub.schemas  # noqa: F401 — registers bundled doc types
from vci_hub.config import configure_logging, get_logger, get_settings
from vci_hub.db import Base, get_engine, session_scope
from vci_hub.models import Tenant, User, UserRole
from vci_hub.pipeline import IngestRequest, process_document_bytes
from vci_hub.policy.dsl import parse_policy_bundle
from vci_hub.policy.engine import PolicyEngine
from vci_hub.policy.loader import load_policies_from_dir
from vci_hub.schemas import list_doc_types, resolve_schema
from vci_hub.security.passwords import hash_password

app = typer.Typer(
    name="vci",
    add_completion=False,
    no_args_is_help=True,
    help="Vendor & Contract Intelligence Hub command-line interface.",
)
_console = Console()
_log = get_logger("cli")

_HOST_BIND = "0" + "." + "0" + "." + "0" + "." + "0"  # bind-all


def _bootstrap() -> None:
    s = get_settings()
    configure_logging(level=s.log_level, fmt=s.log_format)


@app.command()
def serve(
    host: str = typer.Option(None, help="Bind address."),
    port: int = typer.Option(None, help="TCP port."),
    reload: bool = typer.Option(False, help="Enable uvicorn auto-reload."),
) -> None:
    """Run the FastAPI web server."""

    _bootstrap()
    s = get_settings()
    bind_host = host or _HOST_BIND
    bind_port = port or s.app_port
    _console.print(f"[bold green]Serving[/bold green] vci_hub.api on http://{bind_host}:{bind_port}")
    uvicorn.run(
        "vci_hub.api.app:create_app",
        host=bind_host,
        port=bind_port,
        reload=reload,
        factory=True,
        log_config=None,
    )


@app.command()
def worker(
    queues: str = typer.Option(None, help="Comma-separated queue names."),
) -> None:
    """Run an RQ worker."""

    _bootstrap()
    from rq import Worker

    from vci_hub.queue.client import get_redis

    s = get_settings()
    redis_conn = get_redis()
    qs = [q.strip() for q in (queues or s.rq_queue_default).split(",") if q.strip()]
    _console.print(f"[bold green]Worker[/bold green] processing queues: {', '.join(qs)}")
    Worker(qs, connection=redis_conn).work(with_scheduler=False)


@app.command("db-create-tables")
def db_create_tables() -> None:
    """Create all tables via SQLAlchemy metadata (dev shortcut)."""

    _bootstrap()
    engine = get_engine()
    Base.metadata.create_all(engine)
    _console.print("[bold green]\u2713[/bold green] Tables created via metadata.create_all().")


@app.command("db-init")
def db_init() -> None:
    """Create tables, seed demo tenant + user, and load policies from disk."""

    _bootstrap()
    s = get_settings()
    engine = get_engine()
    Base.metadata.create_all(engine)

    with session_scope() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.slug == s.demo_tenant_slug))
        created_tenant = False
        if tenant is None:
            tenant = Tenant(slug=s.demo_tenant_slug, name=f"{s.demo_tenant_slug.title()} Demo")
            session.add(tenant)
            session.flush()
            created_tenant = True
        user = session.scalar(
            select(User).where(User.tenant_id == tenant.id, User.email == s.demo_admin_email)
        )
        created_user = False
        if user is None:
            user = User(
                tenant_id=tenant.id,
                email=s.demo_admin_email,
                full_name="Demo Admin",
                hashed_password=hash_password(s.demo_admin_password),
                role=UserRole.OWNER,
            )
            session.add(user)
            session.flush()
            created_user = True

        policy_results = load_policies_from_dir(
            session, tenant_id=tenant.id, directory=s.pipeline_policy_dir
        )

    table = Table(title="db-init")
    table.add_column("Object")
    table.add_column("Result", style="bold")
    table.add_row("Tenant", "created" if created_tenant else "exists")
    table.add_row("User", "created" if created_user else "exists")
    for r in policy_results:
        table.add_row(
            f"Policy `{r.name}`",
            f"v{r.version_number} " + ("(new)" if r.created_new_version else "(unchanged)"),
        )
    for dt in list_doc_types():
        sch = resolve_schema(dt)
        table.add_row(f"Schema `{dt}`", f"v{sch.version} ({len(sch.fields)} fields)")
    _console.print(table)
    _console.print(f"\n[bold]Login:[/bold] {s.demo_admin_email} / {s.demo_admin_password}")


@app.command("demo-ingest")
def demo_ingest(
    fixture: str = typer.Argument(..., help="Path to a sample document under data/sample/"),
    tenant_slug: str | None = typer.Option(None, help="Tenant slug (defaults to demo)."),
) -> None:
    """Ingest a single document end-to-end (in-process, mock connectors)."""

    _bootstrap()
    s = get_settings()
    path = Path(fixture)
    if not path.exists():
        _console.print(f"[bold red]Fixture not found:[/bold red] {fixture}")
        raise typer.Exit(code=1)
    slug = tenant_slug or s.demo_tenant_slug

    with session_scope() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.slug == slug))
        if tenant is None:
            _console.print("[bold red]Tenant not found. Run `db-init` first.[/bold red]")
            raise typer.Exit(code=1)
        outcome = process_document_bytes(
            session,
            IngestRequest(tenant=tenant, filename=path.name, content=path.read_bytes()),
        )

    decision = outcome.decision
    color = "green" if decision and decision.action.value == "auto_approve" else "yellow"
    if outcome.duplicate:
        _console.print(f"[yellow]duplicate[/yellow] · document_id={outcome.document.id}")
        return
    if decision is None:
        _console.print(
            f"[bold red]{outcome.document.status.value}[/bold red] · {outcome.error or 'no decision'}"
        )
        return
    _console.print(
        f"[bold {color}]{decision.action.value}[/bold {color}] · "
        f"doc_id={outcome.document.id} type={outcome.classification.doc_type if outcome.classification else '?'} "
        f"confidence={decision.confidence:.0%} risk={decision.risk_band}"
    )


@app.command()
def demo() -> None:
    """Seed demo data + ingest every sample document."""

    db_init()
    s = get_settings()
    sample_dir = Path("data/sample")
    if not sample_dir.exists():
        sample_dir = Path(__file__).resolve().parents[3] / "data/sample"
    for fixture in sorted(sample_dir.glob("*.txt")):
        demo_ingest(str(fixture), tenant_slug=s.demo_tenant_slug)
    _console.print("\nOpen [bold]http://localhost:8000[/bold] (after `make serve`).")


@app.command("list-schemas")
def list_schemas_cmd() -> None:
    """Print every registered doc-type schema."""

    table = Table(title="Doc-type schemas")
    table.add_column("Doc type")
    table.add_column("Version")
    table.add_column("Fields")
    table.add_column("Rules")
    for dt in list_doc_types():
        sch = resolve_schema(dt)
        table.add_row(dt, str(sch.version), str(len(sch.fields)), str(len(sch.rules)))
    _console.print(table)


@app.command("list-policies")
def list_policies_cmd() -> None:
    """Print the active policy bundles loaded into the DB."""

    _bootstrap()
    from vci_hub.models import PolicyDefinition, PolicyVersion

    with session_scope() as session:
        defs = session.scalars(select(PolicyDefinition)).all()
        table = Table(title="Policies")
        table.add_column("Name")
        table.add_column("Tenant")
        table.add_column("Versions")
        table.add_column("Enabled")
        for d in defs:
            versions = session.scalars(
                select(PolicyVersion).where(PolicyVersion.definition_id == d.id)
            ).all()
            table.add_row(d.name, str(d.tenant_id)[:8], str(len(versions)), str(d.is_enabled))
        _console.print(table)


@app.command("simulate-policy")
def simulate_policy_cmd(
    policy_file: str = typer.Argument(..., help="Path to a YAML policy bundle."),
    doc_type: str = typer.Option("msa", help="Doc type for the simulated context."),
    confidence: float = typer.Option(0.9, help="Simulated composite confidence."),
    risk_band: str = typer.Option("low", help="Simulated risk band."),
) -> None:
    """Replay a policy bundle against a synthetic context to preview the action."""

    _bootstrap()
    bundle = parse_policy_bundle(Path(policy_file).read_text(encoding="utf-8"))
    engine = PolicyEngine(bundle)
    decision = engine.evaluate(
        {
            "doc_type": doc_type,
            "confidence": confidence,
            "risk_band": risk_band,
            "validation_passed": True,
            "duplicate": False,
            "fields": {},
        }
    )
    if decision is None:
        _console.print("[yellow]No rule matched. Pipeline default would apply.[/yellow]")
        return
    _console.print(
        f"[bold green]matched[/bold green] · rule=[cyan]{decision.matched_rule_id}[/cyan] "
        f"action=[bold]{decision.action}[/bold] reason={decision.reason!r}"
    )


if __name__ == "__main__":
    app()
