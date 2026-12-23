import logging
import os
from logging.config import fileConfig

import sqlalchemy as sa
from flask import current_app

from alembic import context

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
# Keep the application's own loggers: the default switches them off for the rest of the process.
fileConfig(config.config_file_name, disable_existing_loggers=False)
logger = logging.getLogger('alembic.env')

# M7.3 -- database privilege separation. When set, migrations connect with
# this account instead of the running Flask app's own engine (the app's
# DATABASE_URL account no longer has DDL privileges). Read once, here, so
# the override cannot change mid-run. Absent -> fall back to the app's own
# engine, unchanged from before M7.3 -- this is the documented
# backward-compatibility path for an installation that has not split its
# accounts yet (see docs/MYSQL_SETUP_HANDOFF.md section 5).
MIGRATION_DATABASE_URL = os.environ.get("MIGRATION_DATABASE_URL") or None


def get_engine():
    if MIGRATION_DATABASE_URL:
        return sa.create_engine(MIGRATION_DATABASE_URL)

    # Known issue #13, closed in DC17. The Flask-Migrate template orders
    # these the other way round -- legacy first, modern as the fallback --
    # which on Flask-SQLAlchemy 3.1 takes the deprecated path on *every*
    # migration and emits:
    #
    #   DeprecationWarning: 'get_engine' is deprecated and will be removed
    #   in Flask-SQLAlchemy 3.2.
    #
    # Nothing broke, because the removal in 3.2 raises AttributeError and
    # the old fallback caught it. But a deprecation that fires on every run
    # is noise that hides the next one, and the modern attribute has been
    # correct since 3.0. Modern first; the legacy call is kept for
    # Flask-SQLAlchemy<3 and Alchemical, which have no `.engine`.
    db = current_app.extensions['migrate'].db
    try:
        return db.engine
    except AttributeError:
        return db.get_engine()


def get_engine_url():
    try:
        return get_engine().url.render_as_string(hide_password=False).replace(
            '%', '%%')
    except AttributeError:
        return str(get_engine().url).replace('%', '%%')


# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
config.set_main_option('sqlalchemy.url', get_engine_url())
target_db = current_app.extensions['migrate'].db

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def get_metadata():
    if hasattr(target_db, 'metadatas'):
        return target_db.metadatas[None]
    return target_db.metadata


def run_migrations_offline():
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url, target_metadata=get_metadata(), literal_binds=True
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    # this callback is used to prevent an auto-migration from being generated
    # when there are no changes to the schema
    # reference: http://alembic.zzzcomputing.com/en/latest/cookbook.html
    def process_revision_directives(context, revision, directives):
        if getattr(config.cmd_opts, 'autogenerate', False):
            script = directives[0]
            if script.upgrade_ops.is_empty():
                directives[:] = []
                logger.info('No changes in schema detected.')

    conf_args = current_app.extensions['migrate'].configure_args
    if conf_args.get("process_revision_directives") is None:
        conf_args["process_revision_directives"] = process_revision_directives

    connectable = get_engine()

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=get_metadata(),
            **conf_args
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
