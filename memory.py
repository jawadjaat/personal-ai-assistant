
import sqlite3
from datetime import datetime

DB_NAME = "assistant_memory.db"


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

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

    connection.execute("""
        CREATE TABLE IF NOT EXISTS personal_memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fact TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL
        )
    """)

    connection.commit()
    connection.close()


# ==========================================
# CONVERSATION MEMORY
# ==========================================

def save_message(role, content):
    connection = sqlite3.connect(DB_NAME)

    connection.execute(
        """
        INSERT INTO conversations (role, content, created_at)
        VALUES (?, ?, ?)
        """,
        (
            role,
            content,
            datetime.now().isoformat(timespec="seconds")
        )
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


# ==========================================
# PERSONAL MEMORY
# ==========================================

def save_memory(fact):
    fact = fact.strip()

    if not fact:
        return

    connection = sqlite3.connect(DB_NAME)

    connection.execute(
        """
        INSERT OR IGNORE INTO personal_memories
        (fact, created_at)
        VALUES (?, ?)
        """,
        (
            fact,
            datetime.now().isoformat(timespec="seconds")
        )
    )

    connection.commit()
    connection.close()


def get_memories():
    connection = sqlite3.connect(DB_NAME)

    rows = connection.execute(
        """
        SELECT id, fact
        FROM personal_memories
        ORDER BY id
        """
    ).fetchall()

    connection.close()

    return rows


def delete_memory(memory_id):
    connection = sqlite3.connect(DB_NAME)

    connection.execute(
        "DELETE FROM personal_memories WHERE id = ?",
        (memory_id,)
    )

    connection.commit()
    connection.close()


# ==========================================
# AUTOMATIC MEMORY EXTRACTION
# ==========================================

def extract_and_save_memory(user_message):

    if not isinstance(user_message, str):
        return False

    text = user_message.strip()

    if not text:
        return False

    lower_text = text.lower()

    memory_keywords = [
        "my name is",
        "i am learning",
        "i want to become",
        "my goal is",
        "i prefer",
        "i like",
        "i study",
        "i am studying",
        "i live in",
        "i work as",
        "i want to learn",
        "i am interested in",
        "remember that",
        "please remember"
    ]

    if any(keyword in lower_text for keyword in memory_keywords):

        save_memory(text)

        return True

    return False


# ==========================================
# TEST
# ==========================================

if __name__ == "__main__":

    initialize_memory()

    print("Memory database initialized successfully!")

    extract_and_save_memory(
        "I want to become a Data Analyst"
    )

    print("\nSaved Personal Memories:")

    for memory_id, fact in get_memories():
        print(f"{memory_id}: {fact}")
