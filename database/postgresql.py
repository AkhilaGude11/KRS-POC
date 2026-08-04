import os

import psycopg2
from dotenv import load_dotenv


def get_connection():
    """
    Create and return a PostgreSQL connection using credentials from the .env file.

    Returns:
        psycopg2.extensions.connection: A PostgreSQL database connection
    """
    load_dotenv()

    db_host = os.getenv("DB_HOST")
    db_user = os.getenv("DB_USER")
    db_password = os.getenv("DB_PASSWORD")

    # Prefer discrete DB_* vars — passwords with @/# break unencoded DATABASE_URL strings.
    if db_host and db_user and db_password is not None:
        return psycopg2.connect(
            host=db_host,
            port=int(os.getenv("DB_PORT", "5432")),
            dbname=os.getenv("DB_NAME"),
            user=db_user,
            password=db_password,
        )

    database_url = (os.getenv("DATABASE_URL") or "").strip()
    if database_url:
        return psycopg2.connect(database_url)

    return psycopg2.connect(
        host=db_host,
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME"),
        user=db_user,
        password=db_password,
    )
