"""Models of the Agent 67 tables. Importing this package puts every one on ``Base.metadata``."""

from agent67.models import data_mark, documents, history
from agent67.models.base import Base

__all__ = ["Base", "data_mark", "documents", "history"]
