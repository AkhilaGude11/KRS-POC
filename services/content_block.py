from dataclasses import dataclass
from typing import Optional


@dataclass
class ContentBlock:
    modality: str
    content: str
    page_number: Optional[int] = None
    media_path: Optional[str] = None
    table_title: Optional[str] = None
