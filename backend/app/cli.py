import os
from pathlib import Path

import click
from flask import current_app
from pydantic import ValidationError
from sqlalchemy import select

from .adapters.storage import get_storage
from .errors import ApiError
from .extensions import db
from .models import Document, KnowledgeDocument, Role, User
from .sample_pdf import make_pdf
from .schemas import Register
from .seed import seed
from .services import ai, audit, deployment, knowledge, retention
from .services.auth import new_user
from .services.simulation import simulate


def _demo_password() -> str:
    password = os.getenv("DEMO_PASSWORD", "")
    if len(password) < 10:
        raise click.ClickException("Set DEMO_PASSWORD (at least 10 characters).")
    return password


def _require_non_production():
    if current_app.config["APP_ENV"] == "production":
        raise click.ClickException("Demo commands are disabled when APP_ENV=production.")


def register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", prompt="Full name")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True,
                  help="Omit to be asked (keeps it out of the shell history).")
    @click.option("--additional", is_flag=True, help="Allow when an administrator already exists.")
    def create_admin(email, name, password, additional):
        """Create an administrator. The way to make the first one in production."""
        exists = db.session.scalar(
            select(User.id).where(User.role == Role.ADMIN, User.is_active).limit(1))
        if exists and not additional:
            raise click.ClickException(
                "An administrator already exists. Use --additional to add another.")
        try:
            data = Register(email=email, full_name=name, password=password)
            user = new_user(**data.model_dump(), role=Role.ADMIN)
        except ValidationError as exc:
            raise click.ClickException("; ".join(
                f"{e['loc'][0]}: {e['msg']}" for e in exc.errors())) from exc
        except ApiError as exc:
            raise click.ClickException(exc.message) from exc
        audit.record("admin.created_from_cli", target=f"user:{user.id}")
        db.session.commit()
        click.echo(f"Administrator {user.email} created.")

    @app.cli.command("retention-run")
    @click.option("--apply", "apply_", is_flag=True, help="Actually remove data (irreversible).")
    def retention_run(apply_):
        """Show, or with --apply remove, data past the configured retention periods."""
        result = retention.run(apply=apply_)
        verb = "Removed" if apply_ else "Due (nothing changed)"
        click.echo(f"{verb}: personal data of {result['applications']} closed application(s), "
                   f"{result['notifications']} notification(s).")

    @app.cli.command("check-deployment")
    def check_deployment():
        """List settings and data that are unfit for real use. Exits 1 if any."""
        problems = deployment.config_problems(current_app.config) + deployment.data_problems()
        for problem in problems:
            click.echo(f"- {problem}")
        if problems:
            raise SystemExit(1)
        click.echo("No problems found by this check. It is not a security review.")

    @app.cli.command("sample-documents")
    @click.argument("folder", type=click.Path(file_okay=False, path_type=Path))
    def sample_documents(folder):
        """Write synthetic documents for trying the demo (fill the form to match them)."""
        folder.mkdir(parents=True, exist_ok=True)
        person = ["Name: Asha Demo", "Date of Birth: 01/01/1990"]
        files = {
            "identity.pdf": ["SYNTHETIC IDENTITY CARD", *person],
            "address-matching.pdf": ["SYNTHETIC ADDRESS PROOF", "Address: 12 Sample Street"],
            "address-different.pdf": ["SYNTHETIC ADDRESS PROOF", "Address: 99 Other Road"],
            "income.pdf": ["SYNTHETIC INCOME STATEMENT", "Annual Income: 180000"],
        }
        for name, lines in files.items():
            (folder / name).write_bytes(make_pdf([lines]))
        click.echo(f"Wrote {len(files)} files to {folder}. Applicant: Asha Demo, born "
                   "1990-01-01, 12 Sample Street, annual income 180000.")

    @app.cli.command("seed-analytics")
    def seed_analytics():
        """Add SIMULATED application history for chart demonstrations."""
        _require_non_production()
        click.echo(f"Added {simulate()} simulated applications.")

    @app.cli.command("knowledge-reindex")
    def knowledge_reindex():
        """Rebuild the vector index (needed after changing the embedder)."""
        click.echo(f"Reindexed {knowledge.reindex()} documents.")

    @app.cli.command("seed")
    def seed_command():
        """Add synthetic demo data (safe to repeat)."""
        _require_non_production()
        seed(_demo_password())
        click.echo("Demo data ready.")

    @app.cli.command("demo-reset")
    @click.confirmation_option(prompt="This ERASES ALL DATA. Continue?")
    def demo_reset():
        """Erase every table and reseed. Never available in production."""
        _require_non_production()
        password = _demo_password()
        for model in (Document, KnowledgeDocument):
            for key in db.session.scalars(select(model.object_key)):
                get_storage().delete(key)
        ai.vector_store().clear()
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.commit()
        seed(password)
        click.echo("Demo reset complete.")
