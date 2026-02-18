from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from sqlalchemy import select, update, delete, and_, or_
from loguru import logger

from database.models import User
from core.storage import StorageManager
from web.schemas import UserCreate, UserUpdate
from web.auth import AuthManager


class UserCRUD:
    """CRUD операции для пользователей"""
    
    def __init__(self, storage: StorageManager, auth_manager: AuthManager):
        self.storage = storage
        self.auth = auth_manager
    
    async def create_user(self, user_data: UserCreate, created_by: Optional[int] = None) -> Optional[User]:
        """Создание нового пользователя"""
        try:
            # Проверяем, существует ли пользователь
            async with self.storage.session() as session:
                existing_user = await session.get_one(
                    User, 
                    filters={'username': user_data.username}
                )
                
                if existing_user:
                    logger.warning(f"Пользователь {user_data.username} уже существует")
                    return None
                
                if user_data.email:
                    existing_email = await session.get_one(
                        User,
                        filters={'email': user_data.email}
                    )
                    if existing_email:
                        logger.warning(f"Email {user_data.email} уже используется")
                        return None
                
                # Хэшируем пароль
                hashed_password = self.auth.hash_password(user_data.password)
                
                # Создаем пользователя
                user = User(
                    username=user_data.username,
                    email=user_data.email,
                    full_name=user_data.full_name,
                    hashed_password=hashed_password,
                    is_active=user_data.is_active,
                    is_admin=user_data.is_admin,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                
                await session.add(user)
                logger.info(f"Создан пользователь: {user.username} (by: {created_by})")
                return user
                
        except Exception as e:
            logger.error(f"Ошибка создания пользователя: {e}")
            return None
    
    async def get_user(self, user_id: int) -> Optional[User]:
        """Получение пользователя по ID"""
        try:
            async with self.storage.session() as session:
                user = await session.get_one(User, filters={'id': user_id})
                return user
        except Exception as e:
            logger.error(f"Ошибка получения пользователя {user_id}: {e}")
            return None
    
    async def get_user_by_username(self, username: str) -> Optional[User]:
        """Получение пользователя по имени"""
        try:
            async with self.storage.session() as session:
                user = await session.get_one(User, filters={'username': username})
                return user
        except Exception as e:
            logger.error(f"Ошибка получения пользователя {username}: {e}")
            return None
    
    async def get_users(
        self, 
        page: int = 1, 
        per_page: int = 20,
        filters: Optional[Dict] = None,
        search: Optional[str] = None
    ) -> Dict[str, Any]:
        """Получение списка пользователей с пагинацией"""
        try:
            async with self.storage.session() as session:
                # Базовый запрос
                query_filters = filters or {}
                
                if search:
                    # Поиск по username, email, full_name
                    users = await session.get_all(
                        User,
                        filters={
                            'or': [
                                {'username': ('ilike', f'%{search}%')},
                                {'email': ('ilike', f'%{search}%')},
                                {'full_name': ('ilike', f'%{search}%')}
                            ]
                        },
                        order_by='created_at',
                        descending=True,
                        limit=per_page,
                        offset=(page - 1) * per_page
                    )
                    
                    total = await session.count(
                        User,
                        filters={
                            'or': [
                                {'username': ('ilike', f'%{search}%')},
                                {'email': ('ilike', f'%{search}%')},
                                {'full_name': ('ilike', f'%{search}%')}
                            ]
                        }
                    )
                else:
                    users = await session.get_all(
                        User,
                        filters=query_filters,
                        order_by='created_at',
                        descending=True,
                        limit=per_page,
                        offset=(page - 1) * per_page
                    )
                    
                    total = await session.count(User, filters=query_filters)
                
                return {
                    'users': users,
                    'total': total,
                    'page': page,
                    'per_page': per_page,
                    'pages': (total + per_page - 1) // per_page if total > 0 else 0
                }
                
        except Exception as e:
            logger.error(f"Ошибка получения списка пользователей: {e}")
            return {'users': [], 'total': 0, 'page': page, 'per_page': per_page, 'pages': 0}
    
    async def update_user(self, user_id: int, user_data: UserUpdate, updated_by: int) -> bool:
        """Обновление пользователя"""
        try:
            async with self.storage.session() as session:
                user = await session.get_one(User, filters={'id': user_id})
                
                if not user:
                    logger.warning(f"Пользователь {user_id} не найден")
                    return False
                
                # Обновляем поля
                update_data = user_data.dict(exclude_unset=True)
                
                if 'password' in update_data:
                    update_data['hashed_password'] = self.auth.hash_password(update_data.pop('password'))
                
                if 'email' in update_data and update_data['email']:
                    # Проверяем, не занят ли email
                    existing = await session.get_one(
                        User,
                        filters={'email': update_data['email'], 'id': ('!=', user_id)}
                    )
                    if existing:
                        logger.warning(f"Email {update_data['email']} уже используется")
                        return False
                
                update_data['updated_at'] = datetime.utcnow()
                
                for key, value in update_data.items():
                    setattr(user, key, value)
                
                await session.flush()
                logger.info(f"Обновлен пользователь {user_id} (by: {updated_by})")
                return True
                
        except Exception as e:
            logger.error(f"Ошибка обновления пользователя {user_id}: {e}")
            return False
    
    async def delete_user(self, user_id: int, deleted_by: int) -> bool:
        """Удаление пользователя"""
        try:
            # Нельзя удалить самого себя
            if user_id == deleted_by:
                logger.warning(f"Пользователь {deleted_by} пытается удалить себя")
                return False
            
            # Нельзя удалить администратора по умолчанию
            user = await self.get_user(user_id)
            if user and user.username == 'admin':
                logger.warning(f"Попытка удалить администратора по умолчанию")
                return False
            
            async with self.storage.session() as session:
                result = await session.delete(User, filters={'id': user_id})
                
                if result > 0:
                    logger.info(f"Удален пользователь {user_id} (by: {deleted_by})")
                    return True
                return False
                
        except Exception as e:
            logger.error(f"Ошибка удаления пользователя {user_id}: {e}")
            return False
    
    async def change_password(self, user_id: int, old_password: str, new_password: str) -> bool:
        """Смена пароля пользователем"""
        try:
            async with self.storage.session() as session:
                user = await session.get_one(User, filters={'id': user_id})
                
                if not user:
                    return False
                
                # Проверяем старый пароль
                if not self.auth.verify_password(old_password, user.hashed_password):
                    logger.warning(f"Неверный старый пароль для пользователя {user_id}")
                    return False
                
                # Устанавливаем новый пароль
                user.hashed_password = self.auth.hash_password(new_password)
                user.updated_at = datetime.utcnow()
                
                await session.flush()
                logger.info(f"Сменен пароль для пользователя {user_id}")
                return True
                
        except Exception as e:
            logger.error(f"Ошибка смены пароля для {user_id}: {e}")
            return False
    
    async def reset_password(self, username: str, new_password: str) -> bool:
        """Сброс пароля администратором"""
        try:
            async with self.storage.session() as session:
                user = await session.get_one(User, filters={'username': username})
                
                if not user:
                    return False
                
                user.hashed_password = self.auth.hash_password(new_password)
                user.updated_at = datetime.utcnow()
                
                await session.flush()
                logger.info(f"Сброшен пароль для пользователя {username}")
                return True
                
        except Exception as e:
            logger.error(f"Ошибка сброса пароля для {username}: {e}")
            return False