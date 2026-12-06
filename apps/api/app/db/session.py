from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings

settings = get_settings()

engine = create_async_engine(settings.database_url, echo=False, pool_pre_ping=True)

AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

if settings.vector_db_url and settings.vector_db_url != settings.database_url:
    _vector_engine = create_async_engine(settings.vector_db_url, echo=False, pool_pre_ping=True)
    VectorSessionLocal = async_sessionmaker(_vector_engine, expire_on_commit=False, class_=AsyncSession)
else:
    VectorSessionLocal = AsyncSessionLocal


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a request-scoped DB session."""
    async with AsyncSessionLocal() as session:
        yield session
