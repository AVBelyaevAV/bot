from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List
from datetime import datetime
import re

class UserBase(BaseModel):
    """Базовая схема пользователя"""
    username: str = Field(..., min_length=3, max_length=50)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, max_length=100)
    is_active: bool = True
    is_admin: bool = False
    
    @validator('username')
    def validate_username(cls, v):
        if not re.match("^[a-zA-Z0-9_]+$", v):
            raise ValueError('Имя пользователя может содержать только буквы, цифры и _')
        return v

class UserCreate(UserBase):
    """Схема создания пользователя"""
    password: str = Field(..., min_length=6)
    
    @validator('password')
    def validate_password(cls, v):
        if len(v) < 6:
            raise ValueError('Пароль должен быть не менее 6 символов')
        # Убираем сложную валидацию
        return v

class UserUpdate(BaseModel):
    """Схема обновления пользователя"""
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    is_active: Optional[bool] = None
    is_admin: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=6)
    
    @validator('password')
    def validate_password(cls, v):
        if v is not None and len(v) < 6:
            raise ValueError('Пароль должен быть не менее 6 символов')
        return v

class UserInDB(UserBase):
    """Схема пользователя из БД"""
    id: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class UserResponse(UserBase):
    """Схема ответа с пользователем"""
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True

class UserListResponse(BaseModel):
    """Список пользователей"""
    users: List[UserResponse]
    total: int
    page: int
    per_page: int
    pages: int

class LoginRequest(BaseModel):
    """Запрос на вход"""
    username: str
    password: str

class LoginResponse(BaseModel):
    """Ответ на вход"""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class ChangePasswordRequest(BaseModel):
    """Смена пароля"""
    old_password: str
    new_password: str = Field(..., min_length=6)
    
    @validator('new_password')
    def validate_new_password(cls, v):
        if len(v) < 6:
            raise ValueError('Пароль должен быть не менее 6 символов')
        return v

class PasswordResetRequest(BaseModel):
    """Запрос на сброс пароля"""
    username: str

class PasswordResetConfirm(BaseModel):
    """Подтверждение сброса пароля"""
    token: str
    new_password: str = Field(..., min_length=6)