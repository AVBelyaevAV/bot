import asyncio
import bcrypt
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from database.models import User, Base
from web.app_config import settings


async def create_admin_user():
    """Создание администратора по умолчанию"""
    engine = create_async_engine(settings.DATABASE_URL)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        # Проверяем, существует ли администратор
        result = await session.execute(
            select(User).where(User.username == 'admin')
        )
        admin = result.scalar_one_or_none()
        
        if not admin:
            # Хэшируем пароль
            hashed_password = bcrypt.hashpw(
                'admin123'.encode('utf-8'),
                bcrypt.gensalt()
            ).decode('utf-8')
            
            admin = User(
                username='admin',
                email='admin@margelet.local',
                full_name='Администратор системы',
                hashed_password=hashed_password,
                is_active=True,
                is_admin=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            session.add(admin)
            await session.commit()
            print("✓ Администратор по умолчанию создан (admin/admin123)")
        else:
            print("✓ Администратор уже существует")
    
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(create_admin_user())