PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS conversations (
	   id INTEGER PRIMARY KEY,
	   title TEXT NOT NULL,
	   created_at TEXT NOT NULL DEFAULT (datetime('now')),
	   updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS messages (
	   id INTEGER PRIMARY KEY,
	   conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
	   body TEXT NOT NULL,
	   created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
