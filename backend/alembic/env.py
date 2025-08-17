from logging.config import fileConfig
import os
from sqlalchemy import create_engine, pool
from alembic import context
from dotenv import load_dotenv

# carrega .env para que DATABASE_URL esteja disponível
load_dotenv()

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None  # não estamos fazendo autogenerate aqui

def get_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL não definido. Configure no seu .env")
    return url

def run_migrations_offline():
    context.configure(url=get_url(), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    connectable = create_engine(get_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
