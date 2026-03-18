import logging
import os
from glob import glob
from textwrap import dedent

from temboardtoolkit.errors import UserError

from .. import __version__

logger = logging.getLogger(__name__)


import logging
import os
from glob import glob
from textwrap import dedent

from temboardtoolkit.errors import UserError

from .. import __version__

logger = logging.getLogger(__name__)


class Migrator:
    versionsdir = os.path.dirname(__file__) + '/versions'
    UNDEFINED = object()
    LAST_ALEMBIC_VERSION = '005_statements.sql'

    def __init__(self):
        """Initialize the Migrator with available versions."""
        self._available_versions = None

    @property
    def target_version(self):
        """Return the target version (last/alembic version)."""
        return self.LAST_ALEMBIC_VERSION

    @property
    def missing_versions(self):
        """Return the list of versions that need to be applied."""
        available = self.inspect_available_versions()
        # Return versions up to and including target_version
        target_idx = available.index(self.target_version)
        return available[:target_idx + 1]

    def apply(self, conn, version):
        """Apply a specific migration version to the database.
        
        Args:
            conn: Database connection
            version: Migration version filename to apply
        """
        version_file = os.path.join(self.versionsdir, version)
        if not os.path.exists(version_file):
            raise UserError("Migration file not found: %s" % version)
        
        with open(version_file, 'r') as f:
            sql = f.read()
        
        # Execute the migration SQL
        cursor = conn.cursor()
        # Split by semicolon for multiple statements
        statements = [s.strip() for s in sql.split(';') if s.strip()]
        for statement in statements:
            if statement:
                cursor.execute(statement)
        
        conn.commit()
        logger.info("Applied migration: %s", version)

    def check(self):
        """Check if all migrations are applied.
        
        Returns:
            bool: True if all migrations are applied, False otherwise.
        """
        available = self.inspect_available_versions()
        return len(available) == 0 or available[-1] == self.target_version

    def inspect_current_version(self, conn):
        """Inspect the current migration version from the database.
        
        Args:
            conn: Database connection
            
        Returns:
            The current version string or UNDEFINED if not set.
        """
        try:
            cursor = conn.cursor()
            # Try to get the version from a metadata table
            # Common table names for this purpose
            for table_name in ['schema_migrations', 'alembic_version', 'migrations']:
                try:
                    cursor.execute("SELECT version FROM %s ORDER BY id DESC LIMIT 1" % table_name)
                    row = cursor.fetchone()
                    if row:
                        return row[0]
                except Exception:
                    continue
            
            # If no migration table found, return UNDEFINED
            return self.UNDEFINED
        except Exception as e:
            logger.warning("Could not inspect current version: %s", e)
            return self.UNDEFINED

    def inspect_available_versions(self):
        """Inspect and return the list of available migration versions.
        
        Returns:
            List of version filenames sorted alphabetically.
        """
        if self._available_versions is not None:
            return self._available_versions
        
        if not os.path.isdir(self.versionsdir):
            logger.warning("Versions directory not found: %s", self.versionsdir)
            self._available_versions = []
            return self._available_versions
        
        # Find all .sql files in versionsdir
        pattern = os.path.join(self.versionsdir, '*.sql')
        files = glob(pattern)
        
        # Extract filenames and sort them
        versions = [os.path.basename(f) for f in files]
        versions.sort()
        
        self._available_versions = versions
        return versions
