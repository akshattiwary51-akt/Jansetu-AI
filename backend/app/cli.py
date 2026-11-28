import os
from pathlib import Path

import click
from flask import current_app
from sqlalchemy import select

from .adapters.storage import get_storage
from .extensions import db
from .models import Document, KnowledgeDocument
from .sample_pdf import make_pdf
from .seed import seed
from .services import ai, knowledge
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
