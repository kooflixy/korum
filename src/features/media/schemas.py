from pydantic import computed_field

from src.core.schemas import BaseModel


class MediaResponse(BaseModel):
    id: int
    file_key: str

    @computed_field
    def file_url(self) -> str:
        return f"/api/media/{self.file_key}"
