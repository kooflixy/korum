from fastapi import status
from httpx import AsyncClient


async def test_get_media_success(
    client: AsyncClient, uploaded_image: tuple[str, bytes]
):
    object_key, test_image_content = uploaded_image
    url = "/api/media/" + object_key

    response = await client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.content == test_image_content
    assert response.headers["content-type"] == "image/jpeg"


async def test_get_media_non_existent_object_key(client: AsyncClient):
    non_existent_object_key = "non_existent"
    url = "/api/media/" + non_existent_object_key

    response = await client.get(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND
