import json
import logging
import sqlite3
from datetime import datetime
from textwrap import dedent

from ..errors import StorageEngineError
from ..log import LastnameFilter
from ..taskmanager import Task

logger = logging.getLogger(LastnameFilter.root + ".tasklist.sqlite3_engine")


def epoch_to_datetime(epoch):
    if epoch:
        return datetime.utcfromtimestamp(epoch)


def datetime_to_epoch(timestamp):
    if timestamp:
        return int((timestamp - datetime(1970, 1, 1)).total_seconds())
    return 0


class TaskListSQLite3Engine:
    """SQLite3 storage engine for task list management."""

    def __init__(self, dbpath):
        """Initialize the SQLite3 storage engine with the given database path."""
        self.dbpath = dbpath
        self.conn = sqlite3.connect(dbpath)
        self.conn.row_factory = sqlite3.Row

    def bootstrap(self):
        """Create the database schema if it doesn't exist."""
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT,
                status TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                due_date INTEGER,
                scheduled_date INTEGER
            )
        ''')
        self.conn.commit()

    def insert(self, task):
        """Insert a new task into the database."""
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT INTO tasks (id, title, description, status, created_at, updated_at, due_date, scheduled_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            task.id,
            task.title,
            task.description,
            task.status,
            datetime_to_epoch(task.created_at),
            datetime_to_epoch(task.updated_at),
            datetime_to_epoch(task.due_date) if hasattr(task, 'due_date') and task.due_date else None,
            datetime_to_epoch(task.scheduled_date) if hasattr(task, 'scheduled_date') and task.scheduled_date else None
        ))
        self.conn.commit()

    def update(self, task):
        """Update an existing task in the database."""
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE tasks
            SET title = ?, description = ?, status = ?, updated_at = ?, due_date = ?, scheduled_date = ?
            WHERE id = ?
        ''', (
            task.title,
            task.description,
            task.status,
            datetime_to_epoch(task.updated_at),
            datetime_to_epoch(task.due_date) if hasattr(task, 'due_date') and task.due_date else None,
            datetime_to_epoch(task.scheduled_date) if hasattr(task, 'scheduled_date') and task.scheduled_date else None,
            task.id
        ))
        self.conn.commit()

    def delete(self, id):
        """Delete a task by its ID."""
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM tasks WHERE id = ?', (id,))
        self.conn.commit()

    def get(self, id):
        """Get a task by its ID."""
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM tasks WHERE id = ?', (id,))
        row = cursor.fetchone()
        if row:
            return self._row_to_task(row)
        return None

    def list(self):
        """List all tasks."""
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM tasks')
        rows = cursor.fetchall()
        return [self._row_to_task(row) for row in rows]

    def exists(self, id):
        """Check if a task exists by its ID."""
        cursor = self.conn.cursor()
        cursor.execute('SELECT 1 FROM tasks WHERE id = ?', (id,))
        return cursor.fetchone() is not None

    def count_by_status(self, status):
        """Count tasks by status."""
        cursor = self.conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM tasks WHERE status = ?', (status,))
        return cursor.fetchone()[0]

    def recover(self, st_doing, st_aborted, st_scheduled, st_default, now):
        """Recover tasks from doing, aborted, and scheduled statuses to default status."""
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE tasks
            SET status = ?, updated_at = ?
            WHERE status IN (?, ?, ?) AND (
                due_date IS NULL OR due_date < ?
            )
        ''', (st_default, datetime_to_epoch(now), st_doing, st_aborted, st_scheduled, datetime_to_epoch(now)))
        self.conn.commit()

    def list_to_do(self, status, now, redo=False):
        """List tasks to do based on status and current time."""
        cursor = self.conn.cursor()
        if redo:
            cursor.execute('''
                SELECT * FROM tasks
                WHERE status = ? AND due_date IS NOT NULL AND due_date <= ?
                ORDER BY due_date ASC
            ''', (status, datetime_to_epoch(now)))
        else:
            cursor.execute('''
                SELECT * FROM tasks
                WHERE status = ? AND due_date IS NOT NULL AND due_date <= ?
                ORDER BY due_date ASC
            ''', (status, datetime_to_epoch(now)))
        rows = cursor.fetchall()
        return [self._row_to_task(row) for row in rows]

    def flush(self):
        """Delete all tasks from the database."""
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM tasks')
        self.conn.commit()

    def purge(self, status, now):
        """Purge tasks by status that are older than the given time."""
        cursor = self.conn.cursor()
        cursor.execute('''
            DELETE FROM tasks
            WHERE status = ? AND updated_at < ?
        ''', (status, datetime_to_epoch(now)))
        self.conn.commit()

    def vacuum(self):
        """Optimize the database file."""
        self.conn.execute('VACUUM')
        self.conn.commit()

    def _row_to_task(self, row):
        """Convert a database row to a Task object."""
        from ..taskmanager import Task
        return Task(
            id=row['id'],
            title=row['title'],
            description=row['description'],
            status=row['status'],
            created_at=epoch_to_datetime(row['created_at']),
            updated_at=epoch_to_datetime(row['updated_at']),
            due_date=epoch_to_datetime(row['due_date']) if row['due_date'] else None,
            scheduled_date=epoch_to_datetime(row['scheduled_date']) if row['scheduled_date'] else None
        )
