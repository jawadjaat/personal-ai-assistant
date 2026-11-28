
import sqlite3
from datetime import datetime

DB_NAME = "assistant_memory.db"


def initialize_memory():
    connection = sqlite3.connect(DB_NAME)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    connection.commit()
    connection.close()


def save_message(role, content):
    connection = sqlite3.connect(DB_NAME)

    connection.execute(
        """
        INSERT INTO conversations (role, content, created_at)
        VALUES (?, ?, ?)
        """,
        (role, content, datetime.now().isoformat(timespec="seconds"))
    )

    connection.commit()
    connection.close()


def get_history(limit=20):
    connection = sqlite3.connect(DB_NAME)

    rows = connection.execute(
        """
        SELECT role, content
        FROM conversations
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,)
    ).fetchall()

    connection.close()
    return list(reversed(rows))


def clear_history():
    connection = sqlite3.connect(DB_NAME)
    connection.execute("DELETE FROM conversations")
    connection.commit()
    connection.close()


if __name__ == "__main__":
    initialize_memory()
    print("SQLite memory database created successfully!")

    save_message("user", "Hello, this is a memory test.")
    save_message("assistant", "Hello! I am your AI assistant.")

    print("\nSaved conversation:")
    for role, content in get_history():
        print(f"{role}: {content}")

