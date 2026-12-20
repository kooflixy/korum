import pytest
from botocore.exceptions import ClientError
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.s3.service import S3Service
from src.features.users.repository import UserRepository
from tests.utils.images import generate_image


async def make_update_user_avatar_request(
    client: AsyncClient, avatar_image: tuple[str, bytes, str], access_token: str
) -> Response:
    response = await client.patch(
        url="/api/auth/me/avatar",
        headers={"Authorization": f"Bearer {access_token}"},
        files={"upload_file": avatar_image},
    )
    return response


async def test_update_user_avatar_success(
    client: AsyncClient,
    session: AsyncSession,
    s3_service: S3Service,
    access_tokens: dict,
    base_data: dict,
):
    username = "user1"
    access_token = access_tokens[username]

    avatar_image_content = generate_image()

    response = await make_update_user_avatar_request(
        client, ("image.jpeg", avatar_image_content, "image/jpeg"), access_token
    )

    response_json = response.json()

    assert response.status_code == status.HTTP_200_OK
    assert isinstance(response_json, str)

    avatar = await s3_service.get_file(response_json)
    assert avatar.content == avatar_image_content
    assert avatar.media_type == "image/jpeg"

    user_record = await UserRepository.get_by_username(session, username)
    assert user_record.avatar_key == response_json


#fmt: off
@pytest.mark.parametrize(
    "avatar_size, expected_status_code",
    [
        pytest.param(
            settings.MAX_AVATAR_MEDIAFILE_SIZE-1,
            status.HTTP_200_OK,
            id="валидация размера: аватар меньше максимального доступного размера 200",
        ),
        pytest.param(
            settings.MAX_AVATAR_MEDIAFILE_SIZE,
            status.HTTP_200_OK,
            id="валидация размера: аватар равен максимальному доступному размеру 200",
        ),
        pytest.param(
            settings.MAX_AVATAR_MEDIAFILE_SIZE+1,
            status.HTTP_413_CONTENT_TOO_LARGE,
            id="валидация размера: аватар меньше больше доступного размера 413",
        ),
    ],
)
async def test_update_user_avatar_size_validation(
    avatar_size: int, expected_status_code: int,
    client: AsyncClient, session: AsyncSession, s3_service: S3Service,
    access_tokens: dict, base_data: dict,
):
#fmt: on
    username = 'user1'
    access_token = access_tokens[username]

    avatar_name = "image.jpeg"
    avatar_content = generate_image().ljust(avatar_size, b'\x00')
    assert len(avatar_content) == avatar_size
    avatar_mime_type = "image/jpeg"

    response = await make_update_user_avatar_request(
        client, (avatar_name, avatar_content, avatar_mime_type), access_token
    )

    assert response.status_code == expected_status_code

    if expected_status_code == status.HTTP_200_OK:
        response_json = response.json()

        assert isinstance(response_json, str)
        assert avatar_name != response_json

        avatar = await s3_service.get_file(response_json)
        assert avatar.content == avatar_content
        assert avatar.media_type == avatar_mime_type

        user_record = await UserRepository.get_by_username(session, username)
        assert user_record.avatar_key == response_json
    else:
        user_record = await UserRepository.get_by_username(session, username)
        assert user_record.avatar_key is None


#fmt: off
@pytest.mark.parametrize(
    "avatar_name, avatar_content, avatar_mime_type, expected_status_code",
    [
        pytest.param(
            "image.jpeg", generate_image(format="JPEG"), "image/jpeg",
            status.HTTP_200_OK,
            id="валидация mime-type: успешная валидация 200",
        ),
        pytest.param(
            "image.png", generate_image(format="JPEG"), "image/jpeg",
            status.HTTP_200_OK,
            id="валидация mime-type: успешная валидация фактически подходящее по mime-типу изображение с другим расширением в названии 200",
        ),
        pytest.param(
            "image.jpeg", generate_image(format="PNG"), "image/jpeg",
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            id="валидация mime-type: ошибка неподходящий фактический mime-тип изображения, хотя расширение в названии подходит 415",
        ),
        pytest.param(
            "image.jpeg", generate_image(format="JPEG"), "image/png",
            status.HTTP_200_OK,
            id="валидация mime-type: успешная валидация заявленный mime-тип не подходит, но фактический mime изображения подходит 200",
        ),
        pytest.param(
            "image.jpeg", b"text", "image/jpeg",
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            id="валидация mime-type: байты текста вместо изображения 415",
        ),
        pytest.param(
            "image.jpeg", b"", "image/jpeg",
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            id="валидация mime-type: пустой файл 415",
        ),
    ],
)
async def test_update_user_avatar_mime_validation(
    avatar_name: str, avatar_content: bytes, avatar_mime_type: str, expected_status_code: int,
    client: AsyncClient, session: AsyncSession, s3_service: S3Service,
    access_tokens: dict, base_data: dict,
):
#fmt: on
    username = 'user1'
    access_token = access_tokens[username]

    response = await make_update_user_avatar_request(
        client, (avatar_name, avatar_content, avatar_mime_type), access_token
    )

    assert response.status_code == expected_status_code

    if expected_status_code == status.HTTP_200_OK:
        response_json = response.json()

        assert isinstance(response_json, str)
        assert avatar_name != response_json

        avatar = await s3_service.get_file(response_json)
        assert avatar.content == avatar_content
        assert avatar.media_type == 'image/jpeg'

        user_record = await UserRepository.get_by_username(session, username)
        assert user_record.avatar_key == response_json
    else:
        user_record = await UserRepository.get_by_username(session, username)
        assert user_record.avatar_key is None


async def test_update_user_avatar_missing_file(
    client: AsyncClient, access_tokens: dict
):
    response = await client.patch(
        "/api/auth/me/avatar",
        headers={
            "Authorization": f"Bearer {access_tokens['user1']}"
        },
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_update_user_avatar_change_old(
    client: AsyncClient, session: AsyncSession, s3_service: S3Service,
    access_tokens: dict, base_data: dict,
):
    username = 'user1'
    access_token = access_tokens[username]

    old_avatar = generate_image(color='blue')
    old_response = await make_update_user_avatar_request(
        client, ('image.jpeg', old_avatar, 'image/jpeg'), access_token
    )
    assert old_response.status_code == status.HTTP_200_OK

    old_user_record = await UserRepository.get_by_username(session, username)
    old_avatar_key = old_user_record.avatar_key

    new_avatar = generate_image(color='red')
    response = await make_update_user_avatar_request(
        client, ('image.jpeg', new_avatar, 'image/jpeg'), access_token
    )
    assert response.status_code == status.HTTP_200_OK
    
    updated_user_record = await UserRepository.get_by_username(session, username)

    assert response.json() == updated_user_record.avatar_key

    assert old_avatar_key is not None
    assert updated_user_record.avatar_key is not None
    assert old_avatar_key != updated_user_record.avatar_key

    with pytest.raises(ClientError) as exc_info:
        await s3_service.get_file(old_avatar_key)
    
    assert exc_info.value.response["Error"]["Code"] in ("NoSuchKey","404","NotFound")

    new_avatar_in_s3 = await s3_service.get_file(updated_user_record.avatar_key)

    assert new_avatar_in_s3.content == new_avatar


async def test_update_user_avatar_expired_token(
    client: AsyncClient, session: AsyncSession,
    expired_access_token: str, base_data: dict,
):
    username = 'user1'
    avatar_content = generate_image()
    response = await make_update_user_avatar_request(
        client, ('image.jpeg', avatar_content, 'image/jpeg'), expired_access_token
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED

    user_record = await UserRepository.get_by_username(session, username)

    assert user_record.avatar_key is None

async def test_update_user_avatar_non_existent_token(
    client: AsyncClient, base_data: dict,
):
    non_existent_token = 'non_existent'
    avatar_content = generate_image()

    response = await make_update_user_avatar_request(
        client, ('image.jpeg', avatar_content, 'image/jpeg'), non_existent_token
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
