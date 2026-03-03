from sqlmodel import SQLModel, Field, create_engine
from typing import Optional

class SavedSearch(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    query_string: Optional[str] = None
    tag_filter: Optional[str] = None
    doc_type: Optional[str] = None
    correspondent: Optional[str] = None
    created_start: Optional[str] = None
    created_end: Optional[str] = None

sqlite_url = "sqlite:///./data/exporter.db"
engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)