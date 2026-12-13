from datetime import datetime, timedelta
from io import BytesIO

import pytest
import pytest_asyncio
import time_machine
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.community.minio import MinioContainer
from testcontainers.community.postgres import PostgresContainer

from src.core.config import settings
from src.core.s3.service import S3Service, get_s3_service
from src.db import get_async_session
from src.features.auth.repository import RefreshTokenRepository
from src.features.auth.schemas import UserCreate
from src.features.auth.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
)
from src.features.posts.repository import PostRepository
from src.features.users.repository import UserRepository
from src.main import app


@pytest.fixture(scope="session")
def s3_container():
    with MinioContainer(image="chainguard/minio:latest") as container:
        yield container


@pytest.fixture()
def s3_service(s3_container):
    s3_cfg = s3_container.get_config()
    s3_client = s3_container.get_client()

    bucket_name = "test"
    s3_client.make_bucket(bucket_name)

    try:
        yield S3Service(
            access_key=s3_cfg["access_key"],
            endpoint_url="http://" + s3_cfg["endpoint"],
            secret_key=s3_cfg["secret_key"],
            bucket_name=bucket_name,
        )
    finally:
        for obj in s3_client.list_objects("test", recursive=True):
            s3_client.remove_object("test", obj.object_name)
        s3_client.remove_bucket(bucket_name)


@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer("postgres:16", driver="asyncpg") as container:
        yield container


@pytest_asyncio.fixture(scope="session")
async def test_engine(postgres_container):
    engine = create_async_engine(
        postgres_container.get_connection_url(), poolclass=NullPool
    )

    yield engine

    await engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def db_migrations(postgres_container):
    alembic_cfg = Config("alembic.ini")

    alembic_cfg.set_main_option(
        "sqlalchemy.url",
        postgres_container.get_connection_url(),
    )

    command.upgrade(alembic_cfg, "head")


@pytest_asyncio.fixture()
async def session(test_engine):
    async with test_engine.connect() as connection:
        transaction = await connection.begin()

        async with AsyncSession(bind=connection, expire_on_commit=False) as session:
            yield session

        await transaction.rollback()


@pytest_asyncio.fixture()
async def base_data(session):
    created_data = dict()
    users = [
        UserCreate(username="user1", password="password1"),
        UserCreate(username="user2", password="password2"),
        UserCreate(username="user3", password="password3"),
    ]

    for user in users:
        new_user = await UserRepository.insert(
            session,
            username=user.username,
            hashed_password=hash_password(user.password),
        )
        created_data[new_user.username] = new_user

    await session.flush()

    for user in users:
        user = created_data[user.username]
        refresh_token = generate_refresh_token()
        await RefreshTokenRepository.insert(
            session,
            user_id=user.id,
            token_hash=hash_refresh_token(refresh_token),
            ip_address=f"127.0.0.1",
            device_info=f"{user.username}_user_agent",
        )
        created_data[f"{user.username}_refresh_token"] = refresh_token

    await session.flush()
    # fmt: off
    posts = [
        dict(title="post1",  content="content1",  author_id=created_data["user1"].id),
        dict(title="post2",  content="content2",  author_id=created_data["user2"].id, is_deleted=True),
        dict(title="post3",  content="content3",  author_id=created_data["user3"].id),
        dict(title="post4",  content="content4",  author_id=created_data["user2"].id),
        dict(title="post5",  content="content5",  author_id=created_data["user3"].id, is_deleted=True),
        dict(title="post6",  content="content6",  author_id=created_data["user2"].id),
        dict(title="post7",  content="content7",  author_id=created_data["user1"].id),
        dict(title="post8",  content="content8",  author_id=created_data["user3"].id, is_deleted=True),
        dict(title="post9",  content="content9",  author_id=created_data["user1"].id),
        dict(title="post10", content="content10", author_id=created_data["user3"].id),
        dict(title="post11", content="content10", author_id=created_data["user2"].id),
        dict(title="post12", content="content10", author_id=created_data["user3"].id, is_deleted=True),
        dict(title="post13", content="content10", author_id=created_data["user1"].id),
        dict(title="post14", content="content10", author_id=created_data["user2"].id),
        dict(title="post15", content="content10", author_id=created_data["user1"].id),
        dict(title="post16", content="content10", author_id=created_data["user2"].id),
        dict(title="post17", content="content10", author_id=created_data["user1"].id),
        dict(title="post18", content="content10", author_id=created_data["user1"].id, is_deleted=True),
        dict(title="post19", content="content10", author_id=created_data["user3"].id),
    ]
    # fmt: on

    for post in posts:
        new_post = await PostRepository.insert(
            session,
            title=post["title"],
            content=post["content"],
            author_id=post["author_id"],
        )
        if post.get("is_deleted"):
            new_post.is_deleted = True
        created_data[new_post.title] = new_post

    await session.flush()

    return created_data


@pytest_asyncio.fixture
async def client(session, s3_service):
    app.dependency_overrides[get_async_session] = lambda: session
    app.dependency_overrides[get_s3_service] = lambda: s3_service

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def access_tokens(client: AsyncClient, base_data: dict):
    tokens = {}
    for num in range(1, 10**6):
        username = "user" + str(num)
        user = base_data.get(username)
        if not user:
            break

        tokens[username] = create_access_token(user.id, username)
    return tokens


@pytest_asyncio.fixture
async def expired_access_token(client: AsyncClient, base_data: dict):
    username = "user1"
    user_id = base_data[username].id

    with time_machine.travel(
        datetime.now()
        - timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        - timedelta(minutes=1)
    ):
        token = create_access_token(user_id, username)
    return token


@pytest_asyncio.fixture
def image_factory():
    def generate_image(
        width: int = 100,
        height: int = 100,
        format: str = "JPEG",
        color: str = "red",
    ) -> bytes:
        with Image.new("RGB", (width, height), color) as image:
            with BytesIO() as buffer:
                image.save(buffer, format=format)
                return buffer.getvalue()

    return generate_image


@pytest_asyncio.fixture
async def uploaded_image(image_factory, s3_service: S3Service):
    content = image_factory()
    object_key = "test-image.jpeg"

    await s3_service.upload_file(content, object_key, "image/jpeg")

    return object_key, content
