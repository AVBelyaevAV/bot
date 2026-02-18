import asyncio
from jose import jwt
import bcrypt
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from loguru import logger

from web.app_config import settings
from core.storage import StorageManager
from database.models import User


class AuthManager:
    """Менеджер аутентификации"""
    
    def __init__(self, storage: Optional[StorageManager] = None):
        self.storage = storage
        self.security = HTTPBearer(auto_error=False)
        
        # Инициализация администратора по умолчанию
        if self.storage:
            asyncio.create_task(self._create_default_admin())
    
    async def _create_default_admin(self):
        """Создание администратора по умолчанию"""
        if not self.storage:
            return
        
        try:
            async with self.storage.session() as session:
                # Проверяем существование администратора
                admin = await session.get_one(
                    User, 
                    filters={'username': settings.DEFAULT_ADMIN_USERNAME}
                )
                
                if not admin:
                    # Хэшируем пароль
                    hashed_password = self.hash_password(settings.DEFAULT_ADMIN_PASSWORD)
                    
                    admin = User(
                        username=settings.DEFAULT_ADMIN_USERNAME,
                        email="admin@margelet.local",
                        full_name="Администратор системы",
                        hashed_password=hashed_password,
                        is_active=True,
                        is_admin=True,
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow()
                    )
                    
                    await session.add(admin)
                    logger.info("✅ Создан администратор по умолчанию")
                    logger.info(f"   Логин: {settings.DEFAULT_ADMIN_USERNAME}")
                    logger.info(f"   Пароль: {settings.DEFAULT_ADMIN_PASSWORD}")
                else:
                    logger.info("✓ Администратор уже существует")
        
        except Exception as e:
            logger.error(f"Ошибка создания администратора: {e}")
    
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Проверка пароля"""
        try:
            return bcrypt.checkpw(
                plain_password.encode('utf-8'),
                hashed_password.encode('utf-8')
            )
        except Exception as e:
            logger.error(f"Ошибка проверки пароля: {e}")
            return False
    
    def hash_password(self, password: str) -> str:
        """Хэширование пароля"""
        return bcrypt.hashpw(
            password.encode('utf-8'),
            bcrypt.gensalt()
        ).decode('utf-8')
    
    async def authenticate_user(self, username: str, password: str) -> Optional[User]:
        """Аутентификация пользователя"""
        if not self.storage:
            # Для демо возвращаем тестового пользователя
            logger.warning("Storage not initialized, returning demo user")
            return User(
                id=1,
                username=username,
                email=f"{username}@example.com",
                full_name="Test User",
                is_active=True,
                is_admin=True if username == "admin" else False,
                hashed_password=self.hash_password(password)
            )
        
        try:
            async with self.storage.session() as session:
                user = await session.get_one(User, filters={'username': username})
                
                if not user:
                    logger.warning(f"Пользователь {username} не найден")
                    return None
                
                if not user.is_active:
                    logger.warning(f"Пользователь {username} неактивен")
                    return None
                
                if not self.verify_password(password, user.hashed_password):
                    logger.warning(f"Неверный пароль для пользователя {username}")
                    return None
                
                logger.info(f"Пользователь {username} успешно аутентифицирован")
                return user
        
        except Exception as e:
            logger.error(f"Ошибка аутентификации: {e}")
            return None
    
    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """Создание JWT токена с использованием python-jose"""
        to_encode = data.copy()
        
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
        
        to_encode.update({"exp": expire})
        
        try:
            encoded_jwt = jwt.encode(
                to_encode,
                settings.JWT_SECRET_KEY,
                algorithm=settings.JWT_ALGORITHM
            )
            return encoded_jwt
        except Exception as e:
            logger.error(f"Ошибка создания токена: {e}")
            raise
    
    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Верификация JWT токена с использованием python-jose"""
        try:
            # Убираем Bearer если есть
            if token.startswith('Bearer '):
                token = token[7:]
            
            logger.debug(f"Verifying token: {token[:20]}...")
            
            payload = jwt.decode(
                token,
                settings.JWT_SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM]
            )
            
            username = payload.get("sub")
            user_id = payload.get("user_id")
            is_admin = payload.get("is_admin", False)
            
            if username is None or user_id is None:
                logger.warning("Токен не содержит username или user_id")
                return None
            
            logger.debug(f"Token verified for user: {username} (admin: {is_admin})")
            
            return {
                "username": username,
                "id": user_id,
                "is_admin": is_admin
            }
        
        except jwt.ExpiredSignatureError:
            logger.error("Токен истек")
            return None
        except jwt.JWTError as e:
            logger.error(f"Неверный токен: {e}")
            return None
    
    async def create_session(self, user_id: int, user_data: Dict[str, Any], 
                           user_agent: str = "", ip_address: str = "") -> str:
        """Создание сессии пользователя"""
        token_data = {
            "sub": user_data.get("username"),
            "user_id": user_id,
            "is_admin": user_data.get("is_admin", False)
        }
        
        return self.create_access_token(token_data)
    
    async def revoke_session(self, token: str) -> bool:
        """Отзыв сессии"""
        # В реальном приложении здесь должна быть логика отзыва токена
        return True
    
    async def get_current_user_from_token(self, token: str) -> Optional[User]:
        """Получение пользователя из токена"""
        if not self.storage:
            # Для демо возвращаем тестового пользователя
            payload = self.verify_token(token)
            if payload:
                user = User()
                user.id = payload.get("id", 1)
                user.username = payload.get("username", "admin")
                user.email = "admin@example.com"
                user.full_name = "Test User"
                user.is_active = True
                user.is_admin = payload.get("is_admin", True)
                user.hashed_password = ""
                return user
            return None
        
        payload = self.verify_token(token)
        if not payload:
            return None
        
        username = payload.get("username")
        if not username:
            return None
        
        try:
            async with self.storage.session() as session:
                user = await session.get_one(User, filters={'username': username})
                return user
        except Exception as e:
            logger.error(f"Ошибка получения пользователя: {e}")
            return None


# Глобальный экземпляр менеджера аутентификации
auth_manager: Optional[AuthManager] = None


def init_auth_manager(storage: StorageManager) -> AuthManager:
    """Инициализация глобального менеджера аутентификации"""
    global auth_manager
    auth_manager = AuthManager(storage)
    return auth_manager


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False))
) -> User:
    """Зависимость для получения текущего пользователя"""
    global auth_manager
    
    if not auth_manager:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Auth manager not initialized"
        )
    
    token = None
    if credentials:
        token = credentials.credentials
        logger.debug(f"Token from Authorization header: {token[:20]}...")
    
    if not token:
        logger.error("No token provided in Authorization header")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = await auth_manager.get_current_user_from_token(token)
    
    if user is None:
        logger.error("Failed to get user from token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверные учетные данные",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        logger.error(f"User {user.username} is inactive")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Пользователь неактивен"
        )
    
    logger.info(f"✅ User authenticated: {user.username} (admin: {user.is_admin})")
    return user


async def get_current_admin_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """Зависимость для получения администратора"""
    if not current_user.is_admin:
        logger.warning(f"Пользователь {current_user.username} пытался получить доступ к админ-панели")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Требуются права администратора"
        )
    
    return current_user