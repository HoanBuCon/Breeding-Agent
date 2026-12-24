"""Alembic environment. The caller passes an open owner-role connection in the config and owns
its transaction, so a failing upgrade leaves the database as it was."""

from alembic import context

context.configure(
    connection=context.config.attributes["connection"],
    version_table=context.config.attributes["version_table"],
)
with context.begin_transaction():
    context.run_migrations()
