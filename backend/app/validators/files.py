from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FileResponse(BaseModel):
    id: int
    name: str
    size: int
    file_format: str
    row_count: int | None
    column_count: int | None
    status: str
    created_at: datetime


class ColumnResponse(BaseModel):
    id: int
    ordinal_position: int
    column_name: str
    inferred_type: str
    missing_count: int
    distinct_count: int
    suggested_type: str | None = None

    model_config = ConfigDict(from_attributes=True)
