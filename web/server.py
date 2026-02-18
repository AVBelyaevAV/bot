import json
import asyncio
import os
import shutil
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from jose import jwt
from loguru import logger

from web.admin_panel import AdminPanel
from web.crud_users import UserCRUD
from web.app_config import settings
from core.bot_core import MargeletCore
from web.websocket_manager import WebSocketManager
from web.auth import AuthManager, get_current_user, init_auth_manager
from database.models import User, Message, Chat, BotUser


class MargeletWebServer:
    """Веб-сервер Margelet"""
    
    def __init__(self, bot_core: MargeletCore):
        self.bot = bot_core
        self.app = FastAPI(
            title=settings.APP_NAME,
            version=settings.APP_VERSION,
            docs_url="/api/docs" if settings.DEBUG else None,
            redoc_url="/api/redoc" if settings.DEBUG else None
        )
        
        # Менеджеры
        self.ws_manager = WebSocketManager(bot_core)
        self.auth_manager = AuthManager(bot_core.storage)
        
        # Директория для загрузки файлов
        self.upload_dir = settings.BASE_DIR / "uploads"
        self.upload_dir.mkdir(exist_ok=True)
        
        # Настройка шаблонов и статических файлов
        templates_path = Path(__file__).parent / "templates"
        if not templates_path.exists():
            templates_path = Path.cwd() / "web" / "templates"
        
        logger.info(f"Templates path: {templates_path}")
        self.templates = Jinja2Templates(directory=str(templates_path))
        
        # Инициализация CRUD и админ-панели
        self.user_crud = UserCRUD(bot_core.storage, self.auth_manager)
        self.admin_panel = AdminPanel(self.user_crud, self.templates, self.auth_manager)
        
        # Инициализация
        self._setup_middleware()
        self._setup_routes()
        self._setup_static_files()
        
        # Подключаем роутер админ-панели
        self.app.include_router(self.admin_panel.router)
        logger.info("✅ Admin panel router mounted at /admin")
 
    def _setup_middleware(self):
        """Настройка middleware"""
        # CORS
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"] if settings.DEBUG else [],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    
    def _setup_static_files(self):
        """Настройка статических файлов"""
        static_dir = settings.BASE_DIR / "static"
        if static_dir.exists():
            self.app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
            logger.info(f"Static files mounted from: {static_dir}")
        
        # Монтируем директорию загрузок
        if self.upload_dir.exists():
            self.app.mount("/uploads", StaticFiles(directory=str(self.upload_dir)), name="uploads")
            logger.info(f"Uploads directory mounted from: {self.upload_dir}")
    
    async def get_current_user_from_request(self, request: Request) -> Optional[User]:
        """Получение текущего пользователя из запроса"""
        token = request.cookies.get("access_token")
        if not token:
            # Проверяем Authorization header
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                token = auth_header[7:]
        
        if not token:
            return None
        
        return await self.auth_manager.get_current_user_from_token(token)
    
    async def save_message_to_db(self, chat_id: int, user_id: int, username: str, 
                                text: str, message_type: str = "text", 
                                file_path: str = None, file_name: str = None,
                                file_size: int = None, is_outgoing: bool = True,
                                reply_markup: Any = None) -> Optional[Message]:
        """Сохранение сообщения в базу данных"""
        try:
            async with self.bot.storage.session() as session:
                # Проверяем или создаем чат
                chat = await session.get_one(Chat, filters={'id': chat_id})
                if not chat:
                    chat = Chat(
                        id=chat_id,
                        type='group' if chat_id == 999999 else 'private',
                        title='Общий чат' if chat_id == 999999 else f'Chat_{chat_id}',
                        created_at=datetime.utcnow()
                    )
                    await session.add(chat)
                
                # Проверяем или создаем пользователя
                bot_user = await session.get_one(BotUser, filters={'id': user_id})
                if not bot_user:
                    bot_user = BotUser(
                        id=user_id,
                        username=username,
                        first_name=username,
                        is_bot=False,
                        created_at=datetime.utcnow()
                    )
                    await session.add(bot_user)
                
                # Создаем сообщение
                message_id = int(datetime.utcnow().timestamp() * 1000)
                
                extra_data = {}
                if file_path:
                    extra_data['file_path'] = file_path
                    extra_data['file_name'] = file_name
                    extra_data['file_size'] = file_size
                
                message = Message(
                    message_id=message_id,
                    chat_id=chat_id,
                    user_id=user_id,
                    text=text or f"[{message_type}]",
                    message_type=message_type,
                    extra_data=extra_data,
                    reply_markup=reply_markup if isinstance(reply_markup, dict) else None,
                    is_outgoing=False,
                    is_delivered=True,
                    is_read=False,
                    created_at=datetime.utcnow()
                )
                await session.add(message)
                
                logger.debug(f"Сообщение сохранено в БД: {username} -> {message_type}")
                return message
        except Exception as e:
            logger.error(f"Ошибка сохранения сообщения в БД: {e}")
            return None
    
    def _setup_routes(self):
        """Настройка маршрутов"""
        
        # Статические страницы
        @self.app.get("/", response_class=HTMLResponse)
        async def home(request: Request):
            user = await self.get_current_user_from_request(request)
            if user:
                return RedirectResponse(url="/dashboard", status_code=302)
            return RedirectResponse(url="/login", status_code=302)
        
        @self.app.get("/login", response_class=HTMLResponse)
        async def login_page(request: Request):
            user = await self.get_current_user_from_request(request)
            if user:
                return RedirectResponse(url="/dashboard", status_code=302)
            return self.templates.TemplateResponse("login.html", {"request": request})
        
        @self.app.get("/dashboard", response_class=HTMLResponse)
        async def dashboard_page(request: Request):
            user = await self.get_current_user_from_request(request)
            if not user:
                return RedirectResponse(url="/login", status_code=302)
            
            user_dict = {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "full_name": user.full_name,
                "is_admin": user.is_admin,
                "is_active": user.is_active
            }
            
            ws_protocol = "wss" if request.url.scheme == "https" else "ws"
            ws_url = f"{ws_protocol}://{request.headers.get('host', 'localhost:8000')}/ws"
            
            return self.templates.TemplateResponse(
                "dashboard.html", 
                {
                    "request": request, 
                    "user": user_dict,
                    "ws_url": ws_url
                }
            )
        
        # API аутентификации
        @self.app.post("/api/auth/login")
        async def login(request: Request):
            try:
                data = await request.json()
                username = data.get('username')
                password = data.get('password')
                
                if not username or not password:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Имя пользователя и пароль обязательны"
                    )
                
                user = await self.auth_manager.authenticate_user(username, password)
                if not user:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Неверное имя пользователя или пароль"
                    )
                
                access_token = self.auth_manager.create_access_token(
                    data={"sub": user.username, "user_id": user.id, "is_admin": user.is_admin}
                )
                
                user_agent = request.headers.get('user-agent', '')
                ip_address = request.client.host if request.client else ''
                
                session_token = await self.auth_manager.create_session(
                    user_id=user.id,
                    user_data={"username": user.username, "is_admin": user.is_admin},
                    user_agent=user_agent,
                    ip_address=ip_address
                )
                
                user_dict = {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "full_name": user.full_name,
                    "is_admin": user.is_admin,
                    "is_active": user.is_active
                }
                
                response = JSONResponse({
                    "access_token": access_token,
                    "token_type": "bearer",
                    "session_token": session_token,
                    "user": user_dict
                })
                
                response.set_cookie(
                    key="access_token",
                    value=access_token,
                    httponly=True,
                    max_age=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                    expires=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                    secure=request.url.scheme == "https",
                    samesite="lax"
                )
                
                return response
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Login error: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Ошибка при входе в систему: {str(e)}"
                )

        @self.app.get("/api/user/last-chat")
        async def get_last_active_chat(request: Request):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            try:
                async with self.bot.storage.session() as session:
                    # Ищем последнее сообщение пользователя
                    last_message = await session.get_all(
                        Message,
                        filters={'user_id': user.id},
                        order_by='created_at',
                        limit=1,
                        descending=True
                    )
                    
                    if last_message:
                        # Если есть сообщения, возвращаем последний чат
                        chat_id = last_message[0].chat_id
                        
                        # Получаем информацию о чате
                        if chat_id == 999999:
                            chat_title = "👥 Общий чат"
                        elif chat_id == user.id:
                            chat_title = "🤖 Чат с ботом"
                        else:
                            chat = await session.get_one(Chat, filters={'id': chat_id})
                            chat_title = chat.title if chat else f"Чат {chat_id}"
                        
                        return {
                            "has_last_chat": True,
                            "chat_id": chat_id,
                            "chat_title": chat_title
                        }
                    
                    # Если нет сообщений, возвращаем false
                    return {
                        "has_last_chat": False,
                        "chat_id": None,
                        "chat_title": None
                    }
                    
            except Exception as e:
                logger.error(f"Error getting last chat: {e}")
                return {
                    "has_last_chat": False,
                    "chat_id": None,
                    "chat_title": None
                }
        
        @self.app.post("/api/auth/logout")
        async def logout(request: Request):
            response = JSONResponse({"message": "Successfully logged out"})
            response.delete_cookie("access_token")
            return response
        
        @self.app.get("/api/auth/me")
        async def get_current_user_info(request: Request):
            user = await self.get_current_user_from_request(request)
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            return {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "full_name": user.full_name,
                "is_admin": user.is_admin
            }
        
        # API для загрузки файлов
        @self.app.post("/api/upload")
        async def upload_file(
            request: Request,
            file: UploadFile = File(...),
            chat_id: int = Form(...)
        ):
            user = await self.get_current_user_from_request(request)
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            try:
                # Генерируем уникальное имя файла
                file_ext = Path(file.filename).suffix
                file_name = f"{uuid4().hex}{file_ext}"
                
                # Создаем поддиректорию для чата
                chat_dir = self.upload_dir / str(chat_id)
                chat_dir.mkdir(exist_ok=True)
                
                # Сохраняем файл
                file_path = chat_dir / file_name
                
                content = await file.read()
                with open(file_path, "wb") as f:
                    f.write(content)
                
                file_size = len(content)
                
                # Определяем тип файла
                if file.content_type and file.content_type.startswith('image/'):
                    message_type = 'photo'
                elif file.content_type and file.content_type.startswith('video/'):
                    message_type = 'video'
                elif file.content_type and file.content_type.startswith('audio/'):
                    message_type = 'audio'
                else:
                    message_type = 'document'
                
                # Сохраняем сообщение в БД
                file_url = f"/uploads/{chat_id}/{file_name}"
                
                # Сохраняем все данные о файле в extra_data
                await self.save_message_to_db(
                    chat_id=chat_id,
                    user_id=user.id,
                    username=user.username,
                    text=f"[{message_type}] {file.filename}",
                    message_type=message_type,
                    file_path=f"{chat_id}/{file_name}",
                    file_name=file.filename,
                    file_size=file_size,
                    is_outgoing=False
                )
                
                # Отправляем уведомление через WebSocket
                await self.ws_manager.broadcast_to_chat(
                    chat_id,
                    {
                        "type": "message_response",
                        "chat_id": chat_id,
                        "user_id": user.id,
                        "username": user.username,
                        "text": f"[{message_type}] {file.filename}",
                        "message_type": message_type,
                        "file_url": file_url,
                        "file_name": file.filename,
                        "file_size": file_size,
                        "timestamp": datetime.utcnow().isoformat()
                    },
                    exclude_user_id=user.id
                )
                
                return {
                    "success": True,
                    "file_url": file_url,
                    "file_name": file.filename,
                    "file_size": file_size,
                    "message_type": message_type
                }
                
            except Exception as e:
                logger.error(f"Ошибка загрузки файла: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Ошибка загрузки файла: {str(e)}"
                )

        @self.app.post("/api/chat/{chat_id}/restore")
        async def restore_chat(
            chat_id: int,
            request: Request,
            file: UploadFile = File(...)
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            # Проверяем, является ли пользователь администратором
            if not user.is_admin:
                logger.warning(f"Пользователь {user.username} (не админ) пытался восстановить историю чата {chat_id}")
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Только администраторы могут восстанавливать историю чатов"
                )
            
            try:
                # Проверяем расширение файла
                if not file.filename.endswith('.txt'):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Файл должен быть в формате .txt"
                    )
                
                # Читаем содержимое файла
                content = await file.read()
                text_content = content.decode('utf-8')
                
                # Парсим содержимое файла
                lines = text_content.split('\n')
                
                # Извлекаем информацию о чате из первой строки
                if not lines or not lines[0].startswith('Чат:'):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Неверный формат файла. Ожидается файл, экспортированный из чата."
                    )
                
                chat_title = lines[0].replace('Чат:', '').strip()
                
                # Пропускаем строки с информацией об экспорте
                message_lines = []
                for line in lines:
                    if line.startswith('=') or line.startswith('Экспорт:') or line.startswith('Чат:'):
                        continue
                    if line.strip():
                        message_lines.append(line)
                
                # Восстанавливаем сообщения
                restored_count = 0
                
                async with self.bot.storage.session() as session:
                    for line in message_lines:
                        # Парсим строку сообщения формата: [HH:MM] Отправитель: Текст
                        import re
                        match = re.match(r'\[(\d{2}:\d{2})\]\s+([^:]+):\s+(.+)', line)
                        
                        if match:
                            time_str, sender, text = match.groups()
                            
                            # Определяем user_id для отправителя
                            if sender == 'Вы':
                                user_id = user.id
                                username = user.username
                            elif sender == 'Margelet Bot':
                                user_id = 0
                                username = 'Margelet Bot'
                            else:
                                # Пытаемся найти пользователя по имени
                                db_user = await session.get_one(User, filters={'username': sender})
                                if db_user:
                                    user_id = db_user.id
                                    username = db_user.username
                                else:
                                    # Создаем временного пользователя
                                    user_id = int(datetime.utcnow().timestamp() % 10000)
                                    username = sender
                            
                            # Парсим время (сегодняшняя дата + время из файла)
                            now = datetime.utcnow()
                            try:
                                hour, minute = map(int, time_str.split(':'))
                                message_date = datetime(now.year, now.month, now.day, hour, minute)
                            except:
                                message_date = now
                            
                            # Сохраняем сообщение
                            await self.save_message_to_db(
                                chat_id=chat_id,
                                user_id=user_id,
                                username=username,
                                text=text,
                                message_type="text",
                                is_outgoing=(user_id == user.id)
                            )
                            restored_count += 1
                    
                    await session.session.flush()
                
                logger.info(f"История чата {chat_id} восстановлена администратором {user.username}. Восстановлено {restored_count} сообщений")
                
                return {
                    "success": True, 
                    "message": f"История чата восстановлена. Добавлено {restored_count} сообщений",
                    "restored_count": restored_count
                }
                
            except Exception as e:
                logger.error(f"Ошибка восстановления истории чата {chat_id}: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Ошибка восстановления истории: {str(e)}"
                )
        
        # API чатов и сообщений
        @self.app.get("/api/chats")
        async def get_chats(request: Request):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            chats = []
            
            # Общий чат
            async with self.bot.storage.session() as session:
                last_messages = await session.get_all(
                    Message,
                    filters={'chat_id': 999999},
                    order_by='created_at',
                    limit=1,
                    descending=True
                )
                
                last_message = last_messages[0].text[:50] + '...' if last_messages else 'Добро пожаловать в общий чат!'
                last_activity = last_messages[0].created_at.isoformat() if last_messages else datetime.utcnow().isoformat()
            
            chats.append({
                'chat_id': 999999,
                'title': "👥 Общий чат",
                'last_message': last_message,
                'unread_count': 0,
                'last_activity': last_activity,
                'type': 'group'
            })
            
            # Чат с ботом
            chats.append({
                'chat_id': user.id,
                'title': "🤖 Чат с ботом",
                'last_message': 'Привет! Как дела?',
                'unread_count': 0,
                'last_activity': datetime.utcnow().isoformat(),
                'type': 'private'
            })
            
            return {"chats": chats}
        
        @self.app.get("/api/chat/{chat_id}/messages")
        async def get_chat_messages(
            chat_id: int,
            limit: int = 50,
            request: Request = None
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            messages = []
            
            if chat_id == 999999:  # Общий чат
                async with self.bot.storage.session() as session:
                    db_messages = await session.get_all(
                        Message,
                        filters={'chat_id': chat_id},
                        order_by='created_at',
                        limit=limit
                    )
                    
                    for msg in db_messages:
                        sender = await session.get_one(BotUser, filters={'id': msg.user_id})
                        username = sender.username if sender else f"User_{msg.user_id}"
                        
                        message_data = {
                            'id': msg.id,
                            'message_id': msg.message_id,
                            'chat_id': msg.chat_id,
                            'user_id': msg.user_id,
                            'username': username,
                            'text': msg.text,
                            'message_type': msg.message_type,
                            'is_outgoing': msg.user_id == user.id,
                            'created_at': msg.created_at.isoformat(),
                            'updated_at': msg.updated_at.isoformat() if msg.updated_at else None,
                            'reply_markup': msg.reply_markup,
                            'extra_data': msg.extra_data
                        }
                        
                        # Если сообщение удалено, добавляем специальный флаг
                        if msg.message_type == 'deleted' or (msg.extra_data and msg.extra_data.get('deleted')):
                            message_data['is_deleted'] = True
                            message_data['text'] = '🚫 Сообщение удалено'
                            message_data['message_type'] = 'deleted'
                            message_data['reply_markup'] = None
                        
                        # Добавляем информацию о файле из extra_data, если есть и сообщение не удалено
                        if msg.extra_data and msg.message_type != 'deleted' and not msg.extra_data.get('deleted'):
                            for key, value in msg.extra_data.items():
                                if key not in ['deleted', 'deleted_at', 'deleted_by', 'original_text', 'edit_history']:
                                    message_data[key] = value
                            
                            if 'file_path' in msg.extra_data and 'file_url' not in message_data:
                                message_data['file_url'] = f"/uploads/{msg.extra_data['file_path']}"
                        
                        messages.append(message_data)
                
                # Если нет сообщений, добавляем приветственное
                if not messages:
                    messages.append({
                        'id': 1,
                        'message_id': 1,
                        'chat_id': chat_id,
                        'user_id': 0,
                        'username': 'System',
                        'text': '👥 Добро пожаловать в общий чат Margelet! Здесь могут общаться все зарегистрированные пользователи.',
                        'message_type': 'text',
                        'is_outgoing': False,
                        'created_at': (datetime.utcnow() - timedelta(minutes=5)).isoformat()
                    })
                    
            elif chat_id == user.id:  # Чат с ботом
                # Загружаем реальные сообщения из базы данных
                async with self.bot.storage.session() as session:
                    db_messages = await session.get_all(
                        Message,
                        filters={'chat_id': chat_id},
                        order_by='created_at',
                        limit=limit
                    )
                    
                    for msg in db_messages:
                        if msg.user_id == 0:
                            username = "Margelet Bot"
                        else:
                            sender = await session.get_one(BotUser, filters={'id': msg.user_id})
                            username = sender.username if sender else f"User_{msg.user_id}"
                        
                        message_data = {
                            'id': msg.id,
                            'message_id': msg.message_id,
                            'chat_id': msg.chat_id,
                            'user_id': msg.user_id,
                            'username': username,
                            'text': msg.text,
                            'message_type': msg.message_type,
                            'is_outgoing': msg.user_id == user.id,
                            'created_at': msg.created_at.isoformat(),
                            'updated_at': msg.updated_at.isoformat() if msg.updated_at else None,
                            'reply_markup': msg.reply_markup,
                            'extra_data': msg.extra_data
                        }
                        
                        # Если сообщение удалено, добавляем специальный флаг
                        if msg.message_type == 'deleted' or (msg.extra_data and msg.extra_data.get('deleted')):
                            message_data['is_deleted'] = True
                            message_data['text'] = '🚫 Сообщение удалено'
                            message_data['message_type'] = 'deleted'
                            message_data['reply_markup'] = None
                        
                        # Добавляем информацию о файле из extra_data
                        if msg.extra_data and msg.message_type != 'deleted' and not msg.extra_data.get('deleted'):
                            if 'file_path' in msg.extra_data and 'file_url' not in message_data:
                                message_data['file_url'] = f"/uploads/{msg.extra_data['file_path']}"
                        
                        messages.append(message_data)
                
                # Если сообщений нет, создаем системное сообщение с клавиатурой команд
                if not messages:
                    # Создаем inline клавиатуру с кнопками команд
                    keyboard = {
                        "inline_keyboard": [
                            [{"text": "🌤️ Погода", "callback_data": "weather_menu"}],
                            [{"text": "📅 Прогноз", "callback_data": "forecast_menu"}],
                            [{"text": "❓ Помощь", "callback_data": "help_menu"}],
                            [{"text": "⚙️ Настройки", "callback_data": "settings_menu"}]
                        ]
                    }
                    
                    messages.append({
                        'id': 1,
                        'message_id': 1,
                        'chat_id': chat_id,
                        'user_id': 0,
                        'username': 'Margelet Bot',
                        'text': """
👋 *Добро пожаловать в Margelet!*

Я ваш виртуальный помощник с веб-интерфейсом.

*Как пользоваться:*
• Вводите сообщения в поле ввода
• Используйте кнопки для быстрых действий
• Просматривайте историю в реальном времени

Начните общение прямо сейчас! 😊
                        """.strip(),
                        'message_type': 'text',
                        'is_outgoing': False,
                        'created_at': datetime.utcnow().isoformat(),
                        'reply_markup': keyboard
                    })
            
            return {"messages": messages}
        
        @self.app.post("/api/chat/{chat_id}/send")
        async def send_message(
            chat_id: int,
            request: Request
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            data = await request.json()
            text = data.get('text', '').strip()
            
            if not text:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Текст сообщения не может быть пустым"
                )
            
            if chat_id == 999999:  # Общий чат
                # Сохраняем сообщение и получаем время создания
                saved_message = await self.save_message_to_db(
                    chat_id=chat_id,
                    user_id=user.id,
                    username=user.username,
                    text=text,
                    message_type="text",
                    is_outgoing=False
                )

                if saved_message:
                    actual_created_at = saved_message.created_at.isoformat()
                    message_id = saved_message.message_id
                    db_id = saved_message.id
                else:
                    actual_created_at = datetime.utcnow().isoformat()
                    message_id = int(datetime.utcnow().timestamp() * 1000)
                    db_id = None
                
                # Отправляем сообщение в общий чат через WebSocket
                await self.ws_manager.broadcast_to_chat(
                    chat_id,
                    {
                        "type": "new_message",
                        "chat_id": chat_id,
                        "user_id": user.id,
                        "username": user.username,
                        "text": text,
                        "message_type": "text",
                        "created_at": actual_created_at,
                        "message_id": message_id,
                        "id": db_id
                    },
                    exclude_user_id=user.id
                )
                
                return {
                    "success": True,
                    "text": text,
                    "chat_id": chat_id,
                    "user_id": user.id,
                    "username": user.username,
                    "message_type": "text",
                    "created_at": actual_created_at,
                    "timestamp": actual_created_at,
                    "id": db_id,
                    "message_id": message_id
                }
                
            elif chat_id == user.id:  # Чат с ботом
                # НЕ СОХРАНЯЕМ сообщение пользователя сразу
                # Обрабатываем сообщение через ядро бота
                try:
                    bot_response = await self.bot.process_message(
                        chat_id=chat_id,
                        user_id=user.id,
                        text=text
                    )
                    
                    if bot_response and bot_response.get('text'):
                        response_text = bot_response['text']
                        reply_markup = bot_response.get('keyboard')
                        parse_mode = bot_response.get('parse_mode', 'text')
                        
                        # Сохраняем только ответ бота
                        bot_message = await self.save_message_to_db(
                            chat_id=chat_id,
                            user_id=0,  # ID бота
                            username="Margelet Bot",
                            text=response_text,
                            message_type="text",
                            is_outgoing=True,
                            reply_markup=reply_markup
                        )
                        
                        # Сохраняем сообщение пользователя (для истории, но не отправляем в чат)
                        user_message = await self.save_message_to_db(
                            chat_id=chat_id,
                            user_id=user.id,
                            username=user.username,
                            text=text,
                            message_type="text",
                            is_outgoing=False
                        )
                        
                        # Формируем ответ для клиента - только ответ бота
                        response_data = {
                            "success": True,
                            "bot_response": {
                                "text": response_text,
                                "parse_mode": parse_mode,
                                "message_id": bot_message.message_id if bot_message else int(datetime.utcnow().timestamp() * 1000),
                                "keyboard": reply_markup
                            },
                            "chat_id": chat_id,
                            "user_id": user.id,
                            "username": user.username,
                            "text": text,  # Текст пользователя для информации
                            "message_type": "text",
                            "created_at": datetime.utcnow().isoformat(),
                            "timestamp": datetime.utcnow().isoformat()
                        }
                        
                        # Отправляем ответ бота через WebSocket
                        await self.ws_manager.broadcast_to_chat(
                            chat_id,
                            {
                                "type": "bot_response",
                                "chat_id": chat_id,
                                "user_id": 0,
                                "username": "Margelet Bot",
                                "text": response_text,
                                "parse_mode": parse_mode,
                                "message_type": "text",
                                "created_at": response_data["created_at"],
                                "message_id": response_data["bot_response"]["message_id"],
                                "reply_markup": reply_markup
                            },
                            exclude_user_id=None
                        )
                        
                        return response_data
                    
                except Exception as e:
                    logger.error(f"Error processing message with bot core: {e}")
                
                # Если что-то пошло не так, отправляем сообщение об ошибке
                now = datetime.utcnow().isoformat()
                message_id = int(datetime.utcnow().timestamp() * 1000)
                
                error_response = {
                    "success": True,
                    "bot_response": {
                        "text": "Извините, произошла ошибка при обработке сообщения.",
                        "parse_mode": "text",
                        "message_id": message_id
                    },
                    "chat_id": chat_id,
                    "user_id": user.id,
                    "username": user.username,
                    "text": text,
                    "message_type": "text",
                    "created_at": now,
                    "timestamp": now
                }
                
                # Отправляем сообщение об ошибке через WebSocket
                await self.ws_manager.broadcast_to_chat(
                    chat_id,
                    {
                        "type": "bot_response",
                        "chat_id": chat_id,
                        "user_id": 0,
                        "username": "Margelet Bot",
                        "text": "Извините, произошла ошибка при обработке сообщения.",
                        "parse_mode": "text",
                        "message_type": "text",
                        "created_at": now,
                        "message_id": message_id
                    },
                    exclude_user_id=None
                )
                
                return error_response
            
            now = datetime.utcnow().isoformat()
            message_id = int(datetime.utcnow().timestamp() * 1000)
            return {
                "success": True,
                "text": text,
                "chat_id": chat_id,
                "user_id": user.id,
                "username": user.username,
                "message_type": "text",
                "created_at": now,
                "timestamp": now,
                "message_id": message_id
            }

        # API для редактирования сообщения
        @self.app.put("/api/chat/{chat_id}/message/{message_id}")
        async def edit_message(
            chat_id: int,
            message_id: int,
            request: Request
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            data = await request.json()
            new_text = data.get('text', '').strip()
            
            if not new_text:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Текст сообщения не может быть пустым"
                )
            
            try:
                async with self.bot.storage.session() as session:
                    # Ищем сообщение
                    message = await session.get_one(
                        Message,
                        filters={'message_id': message_id, 'chat_id': chat_id}
                    )
                    
                    if not message:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="Сообщение не найдено"
                        )
                    
                    # Проверяем, что пользователь является автором сообщения
                    if message.user_id != user.id:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Вы можете редактировать только свои сообщения"
                        )
                    
                    # Проверяем, не удалено ли сообщение
                    if message.message_type == 'deleted' or (message.extra_data and message.extra_data.get('deleted')):
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Нельзя редактировать удаленное сообщение"
                        )
                    
                    # Проверяем, не прошло ли слишком много времени (24 часа)
                    time_diff = datetime.utcnow() - message.created_at
                    if time_diff.total_seconds() > 24 * 3600:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Нельзя редактировать сообщения старше 24 часов"
                        )
                    
                    # Сохраняем старый текст в extra_data для истории
                    if not message.extra_data:
                        message.extra_data = {}
                    
                    if 'edit_history' not in message.extra_data:
                        message.extra_data['edit_history'] = []
                    
                    message.extra_data['edit_history'].append({
                        'text': message.text,
                        'edited_at': datetime.utcnow().isoformat()
                    })
                    
                    # Обновляем текст
                    message.text = new_text
                    message.updated_at = datetime.utcnow()
                    
                    await session.session.flush()
                    
                    # Получаем информацию об авторе для отправки
                    author = await session.get_one(BotUser, filters={'id': message.user_id})
                    author_username = author.username if author else f"User_{message.user_id}"
                    
                    # Отправляем уведомление через WebSocket о редактировании
                    await self.ws_manager.broadcast_to_chat(
                        chat_id,
                        {
                            "type": "message_edited",
                            "chat_id": chat_id,
                            "message_id": message_id,
                            "new_text": new_text,
                            "edited_at": datetime.utcnow().isoformat(),
                            "editor_id": user.id,
                            "editor_username": user.username,
                            "author_id": message.user_id,
                            "author_username": author_username
                        },
                        exclude_user_id=None  # Отправляем всем, включая автора
                    )
                    
                    return {
                        "success": True,
                        "message": "Сообщение отредактировано",
                        "message_id": message_id,
                        "new_text": new_text,
                        "edited_at": message.updated_at.isoformat()
                    }
                    
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error editing message: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Ошибка редактирования сообщения: {str(e)}"
                )

        # API для замены файла в сообщении
        @self.app.put("/api/chat/{chat_id}/message/{message_id}/file")
        async def replace_message_file(
            chat_id: int,
            message_id: int,
            request: Request,
            file: UploadFile = File(...)
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            try:
                async with self.bot.storage.session() as session:
                    # Ищем сообщение
                    message = await session.get_one(
                        Message,
                        filters={'message_id': message_id, 'chat_id': chat_id}
                    )
                    
                    if not message:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="Сообщение не найдено"
                        )
                    
                    # Проверяем, что пользователь является автором сообщения
                    if message.user_id != user.id:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Вы можете редактировать только свои сообщения"
                        )
                    
                    # Проверяем, не удалено ли сообщение
                    if message.message_type == 'deleted' or (message.extra_data and message.extra_data.get('deleted')):
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Нельзя редактировать удаленное сообщение"
                        )
                    
                    # Проверяем, что это файловое сообщение
                    if message.message_type not in ['photo', 'video', 'audio', 'document']:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Это сообщение не содержит файл"
                        )
                    
                    # Сохраняем старый файл для удаления
                    old_file_path = None
                    if message.extra_data and message.extra_data.get('file_path'):
                        old_file_path = self.upload_dir / message.extra_data['file_path']
                    
                    # Генерируем уникальное имя для нового файла
                    file_ext = Path(file.filename).suffix
                    new_file_name = f"{uuid4().hex}{file_ext}"
                    
                    # Создаем поддиректорию для чата
                    chat_dir = self.upload_dir / str(chat_id)
                    chat_dir.mkdir(exist_ok=True)
                    
                    # Сохраняем новый файл
                    new_file_path = chat_dir / new_file_name
                    
                    content = await file.read()
                    with open(new_file_path, "wb") as f:
                        f.write(content)
                    
                    file_size = len(content)
                    
                    # Определяем тип файла
                    if file.content_type and file.content_type.startswith('image/'):
                        message_type = 'photo'
                    elif file.content_type and file.content_type.startswith('video/'):
                        message_type = 'video'
                    elif file.content_type and file.content_type.startswith('audio/'):
                        message_type = 'audio'
                    else:
                        message_type = 'document'
                    
                    # Сохраняем информацию о старом файле в историю
                    if not message.extra_data:
                        message.extra_data = {}
                    
                    if 'file_history' not in message.extra_data:
                        message.extra_data['file_history'] = []
                    
                    # Сохраняем информацию о старом файле
                    if 'file_path' in message.extra_data:
                        message.extra_data['file_history'].append({
                            'file_path': message.extra_data.get('file_path'),
                            'file_name': message.extra_data.get('file_name'),
                            'file_size': message.extra_data.get('file_size'),
                            'message_type': message.message_type,
                            'replaced_at': datetime.utcnow().isoformat()
                        })
                    
                    # Обновляем сообщение с новым файлом
                    message.message_type = message_type
                    message.text = f"[{message_type}] {file.filename}"
                    message.extra_data['file_path'] = f"{chat_id}/{new_file_name}"
                    message.extra_data['file_name'] = file.filename
                    message.extra_data['file_size'] = file_size
                    message.updated_at = datetime.utcnow()
                    
                    await session.session.flush()
                    
                    # Удаляем старый файл
                    if old_file_path and old_file_path.exists():
                        try:
                            os.remove(old_file_path)
                        except Exception as e:
                            logger.error(f"Ошибка удаления старого файла: {e}")
                    
                    # Получаем информацию об авторе
                    author = await session.get_one(BotUser, filters={'id': message.user_id})
                    author_username = author.username if author else f"User_{message.user_id}"
                    
                    # Создаем URL для нового файла
                    file_url = f"/uploads/{chat_id}/{new_file_name}"
                    
                    # Отправляем уведомление через WebSocket о замене файла
                    await self.ws_manager.broadcast_to_chat(
                        chat_id,
                        {
                            "type": "message_file_replaced",
                            "chat_id": chat_id,
                            "message_id": message_id,
                            "new_file_url": file_url,
                            "new_file_name": file.filename,
                            "new_file_size": file_size,
                            "new_message_type": message_type,
                            "new_text": f"[{message_type}] {file.filename}",
                            "replaced_at": datetime.utcnow().isoformat(),
                            "editor_id": user.id,
                            "editor_username": user.username,
                            "author_id": message.user_id,
                            "author_username": author_username
                        },
                        exclude_user_id=None
                    )
                    
                    return {
                        "success": True,
                        "message": "Файл в сообщении заменен",
                        "message_id": message_id,
                        "file_url": file_url,
                        "file_name": file.filename,
                        "file_size": file_size,
                        "message_type": message_type,
                        "text": f"[{message_type}] {file.filename}",
                        "replaced_at": message.updated_at.isoformat()
                    }
                    
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error replacing file in message: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Ошибка замены файла в сообщении: {str(e)}"
                )

        # API для удаления файла из сообщения
        @self.app.delete("/api/chat/{chat_id}/message/{message_id}/file")
        async def delete_message_file(
            chat_id: int,
            message_id: int,
            request: Request
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            try:
                async with self.bot.storage.session() as session:
                    # Ищем сообщение
                    message = await session.get_one(
                        Message,
                        filters={'message_id': message_id, 'chat_id': chat_id}
                    )
                    
                    if not message:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="Сообщение не найдено"
                        )
                    
                    # Проверяем, что пользователь является автором сообщения
                    if message.user_id != user.id:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Вы можете удалять файлы только из своих сообщений"
                        )
                    
                    # Проверяем, не удалено ли сообщение
                    if message.message_type == 'deleted' or (message.extra_data and message.extra_data.get('deleted')):
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Нельзя изменять удаленное сообщение"
                        )
                    
                    # Проверяем, что это файловое сообщение
                    if message.message_type not in ['photo', 'video', 'audio', 'document']:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Это сообщение не содержит файл"
                        )
                    
                    # Получаем путь к файлу
                    file_path = None
                    if message.extra_data and message.extra_data.get('file_path'):
                        file_path = self.upload_dir / message.extra_data['file_path']
                    
                    # Сохраняем информацию об удалении файла в историю
                    if not message.extra_data:
                        message.extra_data = {}
                    
                    if 'deleted_files' not in message.extra_data:
                        message.extra_data['deleted_files'] = []
                    
                    # Сохраняем информацию об удаленном файле
                    message.extra_data['deleted_files'].append({
                        'file_path': message.extra_data.get('file_path'),
                        'file_name': message.extra_data.get('file_name'),
                        'file_size': message.extra_data.get('file_size'),
                        'message_type': message.message_type,
                        'deleted_at': datetime.utcnow().isoformat(),
                        'deleted_by': user.id,
                        'deleted_by_username': user.username
                    })
                    
                    # Очищаем информацию о файле
                    message.message_type = 'text'
                    message.text = "🗑️ Файл удален"
                    
                    # Удаляем данные о файле из extra_data
                    if 'file_path' in message.extra_data:
                        del message.extra_data['file_path']
                    if 'file_name' in message.extra_data:
                        del message.extra_data['file_name']
                    if 'file_size' in message.extra_data:
                        del message.extra_data['file_size']
                    
                    message.updated_at = datetime.utcnow()
                    
                    await session.session.flush()
                    
                    # Удаляем физический файл
                    if file_path and file_path.exists():
                        try:
                            os.remove(file_path)
                        except Exception as e:
                            logger.error(f"Ошибка удаления файла: {e}")
                    
                    # Получаем информацию об авторе
                    author = await session.get_one(BotUser, filters={'id': message.user_id})
                    author_username = author.username if author else f"User_{message.user_id}"
                    
                    # Отправляем уведомление через WebSocket об удалении файла
                    await self.ws_manager.broadcast_to_chat(
                        chat_id,
                        {
                            "type": "message_file_deleted",
                            "chat_id": chat_id,
                            "message_id": message_id,
                            "new_text": "🗑️ Файл удален",
                            "deleted_at": datetime.utcnow().isoformat(),
                            "deleted_by": user.id,
                            "deleted_by_username": user.username,
                            "author_id": message.user_id,
                            "author_username": author_username
                        },
                        exclude_user_id=None
                    )
                    
                    return {
                        "success": True,
                        "message": "Файл удален из сообщения",
                        "message_id": message_id,
                        "text": "🗑️ Файл удален",
                        "deleted_at": message.updated_at.isoformat()
                    }
                    
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error deleting file from message: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Ошибка удаления файла из сообщения: {str(e)}"
                )
        
        @self.app.post("/api/chat/{chat_id}/callback")
        async def handle_callback(
            chat_id: int,
            request: Request
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            data = await request.json()
            callback_data = data.get('callback_data')
            
            return {
                "success": True,
                "text": f"Обработан callback: {callback_data}",
                "chat_id": chat_id
            }

        # API для удаления сообщения
        @self.app.delete("/api/chat/{chat_id}/message/{message_id}")
        async def delete_message(
            chat_id: int,
            message_id: int,
            request: Request
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            try:
                async with self.bot.storage.session() as session:
                    # Ищем сообщение
                    message = await session.get_one(
                        Message,
                        filters={'message_id': message_id, 'chat_id': chat_id}
                    )
                    
                    if not message:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="Сообщение не найдено"
                        )
                    
                    # Проверяем, не удалено ли уже сообщение
                    if message.message_type == 'deleted' or (message.extra_data and message.extra_data.get('deleted')):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Сообщение уже удалено"
                        )
                    
                    # Проверяем права на удаление (только автор может удалять свои сообщения)
                    can_delete = (message.user_id == user.id)
                    
                    if not can_delete:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Вы можете удалять только свои сообщения"
                        )
                    
                    # Проверяем, не прошло ли слишком много времени (24 часа)
                    time_diff = datetime.utcnow() - message.created_at
                    if time_diff.total_seconds() > 24 * 3600:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Нельзя удалять сообщения старше 24 часов"
                        )
                    
                    # Получаем информацию об авторе сообщения
                    author = await session.get_one(BotUser, filters={'id': message.user_id})
                    author_username = author.username if author else f"User_{message.user_id}"
                    
                    # СОХРАНЯЕМ В БАЗЕ ДАННЫХ: помечаем как удаленное
                    original_text = message.text
                    message.text = "🚫 Сообщение удалено"
                    message.message_type = "deleted"
                    message.media_path = None
                    message.reply_markup = None
                    
                    # Сохраняем информацию об удалении в extra_data
                    if not message.extra_data:
                        message.extra_data = {}
                    
                    message.extra_data['deleted'] = True
                    message.extra_data['deleted_at'] = datetime.utcnow().isoformat()
                    message.extra_data['deleted_by'] = user.id
                    message.extra_data['deleted_by_username'] = user.username
                    
                    # Сохраняем информацию об авторе сообщения
                    message.extra_data['original_author_id'] = message.user_id
                    message.extra_data['original_author_username'] = author_username
                    
                    # Сохраняем оригинальный текст для истории
                    message.extra_data['original_text'] = original_text
                    
                    message.updated_at = datetime.utcnow()
                    
                    await session.session.flush()
                    
                    # ОТПРАВЛЯЕМ УВЕДОМЛЕНИЕ ЧЕРЕЗ WEBSOCKET ОБ УДАЛЕНИИ
                    await self.ws_manager.broadcast_to_chat(
                        chat_id,
                        {
                            "type": "message_deleted",
                            "chat_id": chat_id,
                            "message_id": message_id,
                            "deleted_at": datetime.utcnow().isoformat(),
                            "deleted_by": user.id,
                            "deleted_by_username": user.username,
                            "original_author_id": message.user_id,
                            "original_author_username": author_username
                        },
                        exclude_user_id=None  # Отправляем всем, включая автора
                    )
                    
                    return {
                        "success": True,
                        "message": "Сообщение удалено",
                        "message_id": message_id,
                        "deleted_at": datetime.utcnow().isoformat()
                    }
                    
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error deleting message: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Ошибка удаления сообщения: {str(e)}"
                )
        
        # WebSocket endpoint
        @self.app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            token = websocket.query_params.get('token')
            
            if not token:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return
            
            user = await self.auth_manager.get_current_user_from_token(token)
            if not user:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return
            
            user_data = {"id": user.id, "username": user.username, "is_admin": user.is_admin}
            await self.ws_manager.connect(websocket, user_data)
            
            try:
                while True:
                    data = await websocket.receive_text()
                    await self.ws_manager.handle_client_message(websocket, data, user_data)
            except WebSocketDisconnect:
                self.ws_manager.disconnect(websocket, user_data)
            except Exception as e:
                logger.error(f"WebSocket error: {e}")
                self.ws_manager.disconnect(websocket, user_data)
        
        # API для очистки истории чата (только для администраторов)
        @self.app.delete("/api/chat/{chat_id}/messages")
        async def clear_chat_history(
            chat_id: int,
            request: Request
        ):
            user = await self.get_current_user_from_request(request)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated"
                )
            
            # Проверяем, является ли пользователь администратором
            if not user.is_admin:
                logger.warning(f"User {user.username} (not admin) attempted to clear chat {chat_id} history")
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Только администраторы могут очищать историю чатов"
                )
            
            try:
                async with self.bot.storage.session() as session:
                    # Получаем все сообщения чата
                    messages = await session.get_all(
                        Message,
                        filters={'chat_id': chat_id}
                    )
                    
                    if not messages:
                        return {
                            "success": True,
                            "message": "История чата уже пуста"
                        }
                    
                    # Удаляем физические файлы, связанные с сообщениями
                    for msg in messages:
                        if msg.extra_data and msg.extra_data.get('file_path'):
                            file_path = self.upload_dir / msg.extra_data['file_path']
                            if file_path.exists():
                                try:
                                    os.remove(file_path)
                                except Exception as e:
                                    logger.error(f"Error deleting file {file_path}: {e}")
                    
                    # Удаляем сообщения из БД
                    deleted_count = await session.delete(Message, filters={'chat_id': chat_id})
                    
                    logger.info(f"Chat {chat_id} history cleared by admin {user.username}. Deleted {deleted_count} messages")
                    
                    # Отправляем уведомление через WebSocket всем участникам чата
                    await self.ws_manager.broadcast_to_chat(
                        chat_id,
                        {
                            "type": "system",
                            "message": "🔄 История чата была очищена администратором",
                            "chat_id": chat_id,
                            "timestamp": datetime.utcnow().isoformat()
                        },
                        exclude_user_id=None
                    )
                    
                    return {
                        "success": True,
                        "message": f"История чата очищена. Удалено {deleted_count} сообщений",
                        "deleted_count": deleted_count
                    }
                    
            except Exception as e:
                logger.error(f"Error clearing chat history: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Ошибка очистки истории чата: {str(e)}"
                )
        
        # Health check
        @self.app.get("/api/health")
        async def health_check():
            return {
                "status": "ok",
                "timestamp": datetime.utcnow().isoformat(),
                "service": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "websocket_connections": self.ws_manager.get_connection_stats()['total_connections'],
                "active_users": self.ws_manager.get_connection_stats()['total_users']
            }
    
    async def run(self):
        """Запуск веб-сервера"""
        import uvicorn
        
        config = uvicorn.Config(
            self.app,
            host=settings.HOST,
            port=settings.PORT,
            log_level="info" if settings.DEBUG else "warning",
            reload=settings.DEBUG
        )
        
        server = uvicorn.Server(config)
        
        logger.info(f"Запуск веб-сервера на http://{settings.HOST}:{settings.PORT}")
        await server.serve()
                    