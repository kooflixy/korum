import pytest
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.features.auth.security import validate_password
from src.features.users.repository import UserRepository
from src.features.users.schemas import UserResponse


async def make_change_user_password_request(
    update_data: dict, access_token: str, client: AsyncClient
) -> Response:
    resopnse = await client.post(
        "/api/auth/change-password",
        json=update_data,
        headers={"Authorization": "Bearer " + access_token},
    )
    return resopnse


async def test_change_user_password_success(
    client: AsyncClient, session: AsyncSession, base_data: dict, access_tokens: dict
):
    username = "user1"
    old_password = "password1"
    access_token = access_tokens[username]
    new_password = "new_password"

    update_data = {
        "password": old_password,
        "new_password": new_password,
    }

    response = await make_change_user_password_request(
        update_data=update_data,
        access_token=access_token,
        client=client,
    )

    assert response.status_code == status.HTTP_200_OK

    response_json = response.json()

    assert UserResponse.model_validate(response_json)

    assert response_json["id"] == base_data[username].id
    assert response_json["username"] == username

    assert "password" not in response_json
    assert "hashed_password" not in response_json

    user_record = await UserRepository.get_by_username(session, username)

    assert validate_password(old_password, user_record.hashed_password) is False
    assert validate_password(new_password, user_record.hashed_password) is True


async def test_change_user_password_new_password_is_current(
    client: AsyncClient, session: AsyncSession, base_data: dict, access_tokens: dict
):
    username = "user1"
    password = "password1"
    access_token = access_tokens[username]

    update_data = {
        "password": password,
        "new_password": password,
    }

    user_record = await UserRepository.get_by_username(session, username)
    old_hashed_password = user_record.hashed_password

    response = await make_change_user_password_request(
        update_data=update_data,
        access_token=access_token,
        client=client,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST

    response_json = response.json()

    assert response_json["detail"] == "Ваш новый пароль совпадает с текущим"

    user_record = await UserRepository.get_by_username(session, username)

    assert old_hashed_password == user_record.hashed_password


async def test_change_user_password_incorrect_password(
    client: AsyncClient, session: AsyncSession, base_data: dict, access_tokens: dict
):
    username = "user1"
    old_password = "password1"
    incorrect_old_password = "incorrect_password"
    access_token = access_tokens[username]
    new_password = "new_password"

    update_data = {
        "password": incorrect_old_password,
        "new_password": new_password,
    }

    response = await make_change_user_password_request(
        update_data=update_data,
        access_token=access_token,
        client=client,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST

    response_json = response.json()

    assert response_json["detail"] == "Неверный пароль"

    user_record = await UserRepository.get_by_username(session, username)

    assert validate_password(old_password, user_record.hashed_password) is True


@pytest.mark.parametrize(
    "new_password, expected_status_code",
    [
        pytest.param(
            "length7",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            id="валидация: пароль ниже минимальной границы(7 символов) 422",
        ),
        pytest.param(
            "length8.",
            status.HTTP_200_OK,
            id="валидация: пароль на минимальной границе(8 символов) 200",
        ),
        pytest.param(
            "length72" + "." * 64,
            status.HTTP_200_OK,
            id="валидация: пароль на максимальной границе(72 символа) 200",
        ),
        pytest.param(
            "length73" + "." * 65,
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            id="валидация: пароль выше максимальной границы(73 символа) 422",
        ),
    ],
)
async def test_change_user_password_new_password_validation(
    new_password: str,
    expected_status_code: int,
    client: AsyncClient,
    session: AsyncSession,
    base_data: dict,
    access_tokens: dict,
):
    username = "user1"
    old_password = "password1"
    access_token = access_tokens[username]

    update_data = {
        "password": old_password,
        "new_password": new_password,
    }

    response = await make_change_user_password_request(
        update_data=update_data,
        access_token=access_token,
        client=client,
    )

    assert response.status_code == expected_status_code

    user_record = await UserRepository.get_by_username(session, username)

    if expected_status_code == status.HTTP_200_OK:
        assert validate_password(new_password, user_record.hashed_password) is True
        assert validate_password(old_password, user_record.hashed_password) is False
    elif expected_status_code == status.HTTP_422_UNPROCESSABLE_CONTENT:
        assert validate_password(old_password, user_record.hashed_password) is True


async def test_change_user_password_non_existent_token(
    client: AsyncClient, session: AsyncSession, base_data: dict
):
    username = "user1"
    old_password = "password1"
    access_token = "non_existent_token"
    new_password = "new_password"

    update_data = {
        "password": old_password,
        "new_password": new_password,
    }

    response = await make_change_user_password_request(
        update_data=update_data,
        access_token=access_token,
        client=client,
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED

    user_record = await UserRepository.get_by_username(session, username)

    assert validate_password(old_password, user_record.hashed_password) is True
    assert validate_password(new_password, user_record.hashed_password) is False


async def test_change_user_password_expired_token(
    client: AsyncClient,
    session: AsyncSession,
    base_data: dict,
    expired_access_token: str,
):
    username = "user1"
    old_password = "password1"
    new_password = "new_password"

    update_data = {
        "password": old_password,
        "new_password": new_password,
    }

    response = await make_change_user_password_request(
        update_data=update_data,
        access_token=expired_access_token,
        client=client,
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED

    user_record = await UserRepository.get_by_username(session, username)

    assert validate_password(old_password, user_record.hashed_password) is True
    assert validate_password(new_password, user_record.hashed_password) is False


@pytest.mark.parametrize(
    "update_data",
    [
        pytest.param(
            {"new_password": "new_password"},
            id="валидация: пропущено поле password 422",
        ),
        pytest.param(
            {"password": "password1"},
            id="валидация: пропущено поле new_password 422",
        ),
        pytest.param(
            {},
            id="валидация: пустой запрос 422",
        ),
    ],
)
async def test_change_user_password_missing_update_data(
    update_data: dict,
    client: AsyncClient,
    session: AsyncSession,
    base_data: dict,
    access_tokens: dict,
):
    username = "user1"
    old_password = "password1"
    access_token = access_tokens[username]

    response = await make_change_user_password_request(
        update_data=update_data,
        access_token=access_token,
        client=client,
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    user_record = await UserRepository.get_by_username(session, username)

    assert validate_password(old_password, user_record.hashed_password)
