from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from loguru import logger

from web.auth import AuthManager
from web.schemas import UserCreate, UserUpdate, UserResponse, UserListResponse
from web.crud_users import UserCRUD
from database.models import User


class AdminPanel:
    """Административная панель"""
    
    def __init__(self, user_crud: UserCRUD, templates: Jinja2Templates, auth_manager: AuthManager):
        self.user_crud = user_crud
        self.templates = templates
        self.auth_manager = auth_manager
        self.router = APIRouter(prefix="/admin", tags=["admin"])
        self._setup_routes()
        logger.info("✅ AdminPanel initialized")
    
    def _setup_routes(self):
        """Настройка маршрутов админ-панели"""
        
        # Страница управления пользователями
        @self.router.get("/users", response_class=HTMLResponse)
        async def admin_users_page(request: Request):
            # Пробуем получить пользователя из cookies
            token = request.cookies.get("access_token")
            
            if not token:
                logger.error("No access_token cookie found")
                return RedirectResponse(url="/login", status_code=302)
            
            # Получаем пользователя из токена
            user = await self.auth_manager.get_current_user_from_token(token)
            
            if not user:
                logger.error("Invalid token")
                return RedirectResponse(url="/login", status_code=302)
            
            if not user.is_admin:
                logger.warning(f"User {user.username} is not admin")
                return RedirectResponse(url="/dashboard", status_code=302)
            
            logger.info(f"Admin page accessed by {user.username}")
            
            # Преобразуем пользователя в словарь для шаблона
            user_dict = {
                "id": user.id,
                "username": user.username,
                "is_admin": user.is_admin
            }
            
            return self.templates.TemplateResponse(
                "admin/users.html",
                {
                    "request": request,
                    "user": user_dict
                }
            )
        
        # API: Получение списка пользователей
        @self.router.get("/api/users", response_model=UserListResponse)
        async def get_users(
            request: Request,
            page: int = Query(1, ge=1),
            per_page: int = Query(20, ge=1, le=100),
            search: Optional[str] = None,
            is_active: Optional[bool] = None,
            is_admin: Optional[bool] = None
        ):
            # Проверяем токен из cookies
            token = request.cookies.get("access_token")
            if not token:
                raise HTTPException(
                    status_code=401,
                    detail="Not authenticated"
                )
            
            current_admin = await self.auth_manager.get_current_user_from_token(token)
            
            if not current_admin or not current_admin.is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )
            
            logger.info(f"API: Getting users list (page={page}, search={search})")
            
            filters = {}
            if is_active is not None:
                filters['is_active'] = is_active
            if is_admin is not None:
                filters['is_admin'] = is_admin
            
            result = await self.user_crud.get_users(
                page=page,
                per_page=per_page,
                filters=filters,
                search=search
            )
            
            return {
                "users": [UserResponse.model_validate(u) for u in result['users']],
                "total": result['total'],
                "page": result['page'],
                "per_page": result['per_page'],
                "pages": result['pages']
            }
        
        # API: Создание пользователя
        @self.router.post("/api/users", response_model=UserResponse)
        async def create_user(
            request: Request,
            user_data: UserCreate
        ):
            # Проверяем токен из cookies
            token = request.cookies.get("access_token")
            if not token:
                raise HTTPException(
                    status_code=401,
                    detail="Not authenticated"
                )
            
            current_admin = await self.auth_manager.get_current_user_from_token(token)
            
            if not current_admin or not current_admin.is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )
            
            logger.info(f"API: Creating user {user_data.username} by {current_admin.username}")
            
            try:
                user = await self.user_crud.create_user(user_data, current_admin.id)
                
                if not user:
                    raise HTTPException(
                        status_code=400,
                        detail="Пользователь с таким именем или email уже существует"
                    )
                
                return UserResponse.model_validate(user)
            except Exception as e:
                logger.error(f"Error creating user: {e}")
                raise HTTPException(
                    status_code=400,
                    detail=str(e)
                )
        
        # API: Получение пользователя
        @self.router.get("/api/users/{user_id}", response_model=UserResponse)
        async def get_user(
            request: Request,
            user_id: int
        ):
            # Проверяем токен из cookies
            token = request.cookies.get("access_token")
            if not token:
                raise HTTPException(
                    status_code=401,
                    detail="Not authenticated"
                )
            
            current_admin = await self.auth_manager.get_current_user_from_token(token)
            
            if not current_admin or not current_admin.is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )
            
            logger.info(f"API: Getting user {user_id}")
            
            user = await self.user_crud.get_user(user_id)
            
            if not user:
                raise HTTPException(
                    status_code=404,
                    detail="Пользователь не найден"
                )
            
            return UserResponse.model_validate(user)
        
        # API: Обновление пользователя
        @self.router.put("/api/users/{user_id}", response_model=UserResponse)
        async def update_user(
            request: Request,
            user_id: int,
            user_data: UserUpdate
        ):
            # Проверяем токен из cookies
            token = request.cookies.get("access_token")
            if not token:
                raise HTTPException(
                    status_code=401,
                    detail="Not authenticated"
                )
            
            current_admin = await self.auth_manager.get_current_user_from_token(token)
            
            if not current_admin or not current_admin.is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )
            
            logger.info(f"API: Updating user {user_id} by {current_admin.username}")
            
            # Нельзя изменить администратора по умолчанию
            user = await self.user_crud.get_user(user_id)
            if user and user.username == 'admin' and user_id != current_admin.id:
                raise HTTPException(
                    status_code=403,
                    detail="Нельзя изменить администратора по умолчанию"
                )
            
            success = await self.user_crud.update_user(user_id, user_data, current_admin.id)
            
            if not success:
                raise HTTPException(
                    status_code=404,
                    detail="Пользователь не найден или email уже используется"
                )
            
            updated_user = await self.user_crud.get_user(user_id)
            return UserResponse.model_validate(updated_user)
        
        # API: Удаление пользователя
        @self.router.delete("/api/users/{user_id}")
        async def delete_user(
            request: Request,
            user_id: int
        ):
            # Проверяем токен из cookies
            token = request.cookies.get("access_token")
            if not token:
                raise HTTPException(
                    status_code=401,
                    detail="Not authenticated"
                )
            
            current_admin = await self.auth_manager.get_current_user_from_token(token)
            
            if not current_admin or not current_admin.is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )
            
            logger.info(f"API: Deleting user {user_id} by {current_admin.username}")
            
            # Нельзя удалить самого себя
            if user_id == current_admin.id:
                raise HTTPException(
                    status_code=400,
                    detail="Нельзя удалить свою учетную запись"
                )
            
            success = await self.user_crud.delete_user(user_id, current_admin.id)
            
            if not success:
                raise HTTPException(
                    status_code=404,
                    detail="Пользователь не найден или не может быть удален"
                )
            
            return {"message": "Пользователь успешно удален"}
        
        # API: Сброс пароля пользователя
        @self.router.post("/api/users/{user_id}/reset-password")
        async def reset_user_password(
            request: Request,
            user_id: int,
            new_password: str = Query(..., min_length=6)
        ):
            # Проверяем токен из cookies
            token = request.cookies.get("access_token")
            if not token:
                raise HTTPException(
                    status_code=401,
                    detail="Not authenticated"
                )
            
            current_admin = await self.auth_manager.get_current_user_from_token(token)
            
            if not current_admin or not current_admin.is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )
            
            logger.info(f"API: Resetting password for user {user_id}")
            
            user = await self.user_crud.get_user(user_id)
            
            if not user:
                raise HTTPException(
                    status_code=404,
                    detail="Пользователь не найден"
                )
            
            success = await self.user_crud.reset_password(user.username, new_password)
            
            if not success:
                raise HTTPException(
                    status_code=500,
                    detail="Ошибка сброса пароля"
                )
            
            return {"message": "Пароль успешно сброшен"}
        
        # API: Статистика пользователей
        @self.router.get("/api/stats/users")
        async def get_user_stats(request: Request):
            # Проверяем токен из cookies
            token = request.cookies.get("access_token")
            if not token:
                raise HTTPException(
                    status_code=401,
                    detail="Not authenticated"
                )
            
            current_admin = await self.auth_manager.get_current_user_from_token(token)
            
            if not current_admin or not current_admin.is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )
            
            logger.info(f"API: Getting user stats")
            
            total = await self.user_crud.get_users(per_page=1)
            active = await self.user_crud.get_users(filters={'is_active': True}, per_page=1)
            admins = await self.user_crud.get_users(filters={'is_admin': True}, per_page=1)
            
            return {
                "total": total['total'],
                "active": active['total'],
                "inactive": total['total'] - active['total'],
                "admins": admins['total']
            }