import os
from pathlib import Path
from typing import Optional, List
from pydantic_settings import BaseSettings
from pydantic import Field

class Settings(BaseSettings):
    """Настройки приложения"""
    
    # Основные настройки
    APP_NAME: str = "Margelet"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # Сервер
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    SECRET_KEY: str = Field(default_factory=lambda: os.urandom(32).hex())
    
    # База данных
    DATABASE_URL: str = "sqlite+aiosqlite:///./margelet.db"
    
    # Аутентификация
    JWT_SECRET_KEY: str = Field(default_factory=lambda: os.urandom(32).hex())
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # Пользователи по умолчанию
    DEFAULT_ADMIN_USERNAME: str = "admin"
    DEFAULT_ADMIN_PASSWORD: str = "admin123"
    
    # Пути
    BASE_DIR: Path = Path(__file__).parent.parent  # Поднимаемся на два уровня: C:\Margelet\web\app_config.py -> C:\Margelet
    TEMPLATES_DIR: Path = BASE_DIR / "web" / "templates"  # C:\Margelet\web\templates
    STATIC_DIR: Path = BASE_DIR / "static"  # C:\Margelet\static
    
    # WebSocket
    WEBSOCKET_PING_INTERVAL: float = 20.0
    WEBSOCKET_PING_TIMEOUT: float = 20.0
    
    class Config:
        env_file = ".venov"  # Изменено с .venv на .env
        case_sensitive = True

settings = Settings()

# Для отладки - выведем пути
print(f"BASE_DIR: {settings.BASE_DIR}")
print(f"TEMPLATES_DIR: {settings.TEMPLATES_DIR}")
print(f"TEMPLATES_DIR exists: {settings.TEMPLATES_DIR.exists()}")
print(f"STATIC_DIR: {settings.STATIC_DIR}")
print(f"STATIC_DIR exists: {settings.STATIC_DIR.exists()}")