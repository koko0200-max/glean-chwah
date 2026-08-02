"""GleanChwah business data layer.

Provides:
    - schema:  migration engine + table definitions
    - repository: unified CRUD for business.db
    - seed:  default dimension data (bases, products)
"""

from gleanchwah.data.repository import Repository
from gleanchwah.data.schema import MIGRATIONS, auto_migrate, get_connection
from gleanchwah.data.seed import SEED_BASES, SEED_PRODUCTS

__all__ = [
    "MIGRATIONS",
    "SEED_BASES",
    "SEED_PRODUCTS",
    "Repository",
    "auto_migrate",
    "get_connection",
]
