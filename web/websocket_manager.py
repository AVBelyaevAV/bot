import json
import asyncio
import httpx
from typing import Dict, List, Optional, Any
from datetime import datetime
from fastapi import WebSocket
from loguru import logger

from core.bot_core import MargeletCore


class Connection:
    """Соединение WebSocket"""
    
    def __init__(self, websocket: WebSocket, user: Dict):
        self.websocket = websocket
        self.user = user
        self.connected_at = datetime.utcnow()
        self.last_activity = datetime.utcnow()
        self.subscribed_chats = set()


class WebSocketManager:
    """Менеджер WebSocket соединений"""
    
    def __init__(self, bot_core: MargeletCore):
        self.bot = bot_core
        self.active_connections: Dict[str, Connection] = {}
        self.user_connections: Dict[int, List[str]] = {}
    
    def _get_connection_id(self, websocket: WebSocket) -> str:
        return str(id(websocket))
    
    async def connect(self, websocket: WebSocket, user: Dict):
        await websocket.accept()
        
        connection_id = self._get_connection_id(websocket)
        connection = Connection(websocket, user)
        
        self.active_connections[connection_id] = connection
        
        user_id = user.get('id', 0)
        if user_id not in self.user_connections:
            self.user_connections[user_id] = []
        
        self.user_connections[user_id].append(connection_id)
        
        logger.info(f"WebSocket подключен: {connection_id} для пользователя {user.get('username')}")
        
        connection.subscribed_chats.add(999999)
        
        # Отправляем приветственное сообщение ТОЛЬКО для администраторов
        is_admin = user.get('is_admin', False)
        if is_admin:
            await self.send_personal_message(
                connection_id,
                {
                    "type": "system",
                    "message": f"WebSocket соединение установлено. Вы в общем чате!",
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
        else:
            # Для обычных пользователей отправляем тихое подтверждение (без сообщения)
            await self.send_personal_message(
                connection_id,
                {
                    "type": "connection_established",
                    "status": "connected",
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
    
    def disconnect(self, websocket: WebSocket, user: Dict):
        connection_id = self._get_connection_id(websocket)
        
        if connection_id in self.active_connections:
            del self.active_connections[connection_id]
        
        user_id = user.get('id', 0)
        if user_id in self.user_connections and connection_id in self.user_connections[user_id]:
            self.user_connections[user_id].remove(connection_id)
            if not self.user_connections[user_id]:
                del self.user_connections[user_id]
        
        logger.info(f"WebSocket отключен: {connection_id}")
    
    async def handle_client_message(self, websocket: WebSocket, data: str, user: Dict):
        try:
            message = json.loads(data)
            message_type = message.get('type')
            
            connection_id = self._get_connection_id(websocket)
            connection = self.active_connections.get(connection_id)
            
            if not connection:
                return
            
            connection.last_activity = datetime.utcnow()
            
            if message_type == 'subscribe_chat':
                chat_id = message.get('chat_id')
                if chat_id:
                    connection.subscribed_chats.add(chat_id)
                    
                    await self.send_personal_message(
                        connection_id,
                        {
                            "type": "subscription",
                            "chat_id": chat_id,
                            "status": "subscribed",
                            "timestamp": datetime.utcnow().isoformat()
                        }
                    )
            
            elif message_type == 'unsubscribe_chat':
                chat_id = message.get('chat_id')
                if chat_id in connection.subscribed_chats:
                    connection.subscribed_chats.remove(chat_id)
                    
                    await self.send_personal_message(
                        connection_id,
                        {
                            "type": "subscription",
                            "chat_id": chat_id,
                            "status": "unsubscribed",
                            "timestamp": datetime.utcnow().isoformat()
                        }
                    )
            
            elif message_type == 'ping':
                await self.send_personal_message(
                    connection_id,
                    {
                        "type": "pong",
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )
            
            elif message_type == 'typing':
                chat_id = message.get('chat_id')
                is_typing = message.get('is_typing', False)
                
                await self.broadcast_to_chat(
                    chat_id,
                    {
                        "type": "user_typing",
                        "user_id": user.get('id'),
                        "username": user.get('username'),
                        "chat_id": chat_id,
                        "is_typing": is_typing,
                        "timestamp": datetime.utcnow().isoformat()
                    },
                    exclude_user_id=user.get('id')
                )
            
            elif message_type == 'message':
                chat_id = message.get('chat_id')
                text = message.get('text', '').strip()
                
                if chat_id and text:
                    if chat_id == 999999:
                        # Сохраняем сообщение в БД через сервер
                        token = websocket.query_params.get('token')
                        
                        async with httpx.AsyncClient() as client:
                            response = await client.post(
                                f"http://localhost:8000/api/chat/{chat_id}/send",
                                json={"text": text},
                                headers={"Authorization": f"Bearer {token}"}
                            )
                            
                            if response.status_code == 200:
                                response_data = response.json()
                                created_at = response_data.get('created_at')
                                message_id = response_data.get('id')
                                
                                # Отправляем всем кроме отправителя с правильным временем
                                await self.broadcast_to_chat(
                                    chat_id,
                                    {
                                        "type": "message_response",
                                        "chat_id": chat_id,
                                        "user_id": user.get('id'),
                                        "username": user.get('username'),
                                        "text": text,
                                        "message_type": "text",
                                        "created_at": created_at,
                                        "timestamp": created_at,
                                        "id": message_id,
                                        "message_id": message_id
                                    },
                                    exclude_user_id=user.get('id')
                                )
                            else:
                                logger.error(f"Ошибка сохранения сообщения: {response.status_code}")
                    else:
                        # Для чата с ботом - НЕ ПОКАЗЫВАЕМ сообщение пользователя
                        bot_user_id = 1000000 + user.get('id', 0)
                        
                        response = await self.bot.process_message(
                            chat_id=chat_id,
                            user_id=bot_user_id,
                            text=text
                        )
                        
                        now = datetime.utcnow().isoformat()
                        
                        # Отправляем ТОЛЬКО ответ бота (тип bot_response вместо message_response)
                        await self.send_to_chat(
                            chat_id,
                            {
                                "type": "bot_response",  # Изменено с message_response на bot_response
                                "chat_id": chat_id,
                                "user_id": bot_user_id,
                                "username": "Margelet Bot",
                                "text": response.get('text', ''),
                                "parse_mode": response.get('parse_mode', 'text'),  # Добавлен parse_mode
                                "message_type": "text",
                                "keyboard": response.get('keyboard'),
                                "created_at": now,
                                "timestamp": now
                            }
                        )
            
            elif message_type == 'callback':
                """Обработка callback данных от inline клавиатур"""
                chat_id = message.get('chat_id')
                callback_data = message.get('callback_data')
                
                if chat_id and callback_data:
                    logger.info(f"Processing callback: {callback_data} for chat {chat_id}")
                    
                    # Создаем сообщение с callback для обработки
                    callback_message = {
                        'chat_id': chat_id,
                        'user_id': user.get('id'),
                        'text': f"callback_{callback_data}",
                        'message_type': 'callback',
                        'callback_data': callback_data
                    }
                    
                    # Отправляем в бота для обработки
                    bot_user_id = 1000000 + user.get('id', 0)
                    
                    # Используем process_message для обработки callback
                    response = await self.bot.process_message(
                        chat_id=chat_id,
                        user_id=bot_user_id,
                        text=f"callback_{callback_data}"
                    )
                    
                    if response and response.get('text'):
                        now = datetime.utcnow().isoformat()
                        
                        # Отправляем ответ в чат
                        await self.send_to_chat(
                            chat_id,
                            {
                                "type": "bot_response",  # Используем bot_response для callback тоже
                                "chat_id": chat_id,
                                "user_id": bot_user_id,
                                "username": "Margelet Bot",
                                "text": response.get('text', ''),
                                "parse_mode": response.get('parse_mode', 'text'),
                                "message_type": "text",
                                "keyboard": response.get('keyboard'),
                                "created_at": now,
                                "timestamp": now
                            }
                        )
            
            elif message_type == 'edit_message':
                """Редактирование сообщения"""
                chat_id = message.get('chat_id')
                message_id = message.get('message_id')
                new_text = message.get('text', '').strip()
                
                if chat_id and message_id and new_text:
                    # Отправляем запрос на сервер через HTTP
                    token = websocket.query_params.get('token')
                    
                    async with httpx.AsyncClient() as client:
                        response = await client.put(
                            f"http://localhost:8000/api/chat/{chat_id}/message/{message_id}",
                            json={"text": new_text},
                            headers={"Authorization": f"Bearer {token}"}
                        )
                        
                        if response.status_code == 200:
                            response_data = response.json()
                            
                            # Сообщаем всем в чате об изменении
                            await self.broadcast_to_chat(
                                chat_id,
                                {
                                    "type": "message_edited",
                                    "chat_id": chat_id,
                                    "message_id": message_id,
                                    "new_text": new_text,
                                    "edited_at": response_data.get('edited_at', datetime.utcnow().isoformat()),
                                    "editor_id": user.get('id'),
                                    "editor_username": user.get('username')
                                },
                                exclude_user_id=None  # Отправляем всем, включая автора
                            )
                        else:
                            # Отправляем ошибку отправителю
                            error_data = response.json() if response.content else {}
                            await self.send_personal_message(
                                connection_id,
                                {
                                    "type": "error",
                                    "message": "Ошибка редактирования сообщения",
                                    "details": error_data.get('detail', 'Неизвестная ошибка'),
                                    "timestamp": datetime.utcnow().isoformat()
                                }
                            )
            
            elif message_type == 'delete_message':
                """Удаление сообщения"""
                chat_id = message.get('chat_id')
                message_id = message.get('message_id')
                
                if chat_id and message_id:
                    # Отправляем запрос на сервер через HTTP
                    token = websocket.query_params.get('token')
                    
                    async with httpx.AsyncClient() as client:
                        response = await client.delete(
                            f"http://localhost:8000/api/chat/{chat_id}/message/{message_id}",
                            headers={"Authorization": f"Bearer {token}"}
                        )
                        
                        if response.status_code == 200:
                            response_data = response.json()
                            
                            # Сообщаем всем в чате об удалении
                            await self.broadcast_to_chat(
                                chat_id,
                                {
                                    "type": "message_deleted",
                                    "chat_id": chat_id,
                                    "message_id": message_id,
                                    "deleted_at": response_data.get('deleted_at', datetime.utcnow().isoformat()),
                                    "deleted_by": user.get('id'),
                                    "deleted_by_username": user.get('username')
                                },
                                exclude_user_id=None  # Отправляем всем, включая автора
                            )
                        else:
                            # Отправляем ошибку отправителю
                            error_data = response.json() if response.content else {}
                            await self.send_personal_message(
                                connection_id,
                                {
                                    "type": "error",
                                    "message": "Ошибка удаления сообщения",
                                    "details": error_data.get('detail', 'Неизвестная ошибка'),
                                    "timestamp": datetime.utcnow().isoformat()
                                }
                            )
            
            elif message_type == 'replace_file':
                """Замена файла в сообщении"""
                chat_id = message.get('chat_id')
                message_id = message.get('message_id')
                file_data = message.get('file_data')
                
                if chat_id and message_id and file_data:
                    token = websocket.query_params.get('token')
                    
                    import base64
                    import io
                    
                    try:
                        # Декодируем base64 в бинарные данные
                        file_content = base64.b64decode(file_data.get('content', ''))
                        
                        # Создаем временный файл для отправки
                        files = {
                            'file': (
                                file_data.get('filename', 'file.bin'), 
                                io.BytesIO(file_content), 
                                file_data.get('content_type', 'application/octet-stream')
                            )
                        }
                        
                        async with httpx.AsyncClient() as client:
                            response = await client.put(
                                f"http://localhost:8000/api/chat/{chat_id}/message/{message_id}/file",
                                files=files,
                                headers={"Authorization": f"Bearer {token}"}
                            )
                            
                            if response.status_code == 200:
                                # Уведомление уже отправлено сервером, ничего не делаем
                                pass
                            else:
                                # Отправляем ошибку отправителю
                                error_data = response.json() if response.content else {}
                                await self.send_personal_message(
                                    connection_id,
                                    {
                                        "type": "error",
                                        "message": "Ошибка замены файла",
                                        "details": error_data.get('detail', 'Неизвестная ошибка'),
                                        "timestamp": datetime.utcnow().isoformat()
                                    }
                                )
                    except Exception as e:
                        logger.error(f"Ошибка замены файла через WebSocket: {e}")
                        await self.send_personal_message(
                            connection_id,
                            {
                                "type": "error",
                                "message": "Ошибка замены файла",
                                "details": str(e),
                                "timestamp": datetime.utcnow().isoformat()
                            }
                        )
            
            elif message_type == 'file_uploaded':
                """Сообщение о загруженном файле"""
                chat_id = message.get('chat_id')
                file_data = message.get('file_data')
                
                if chat_id and file_data:
                    now = datetime.utcnow().isoformat()
                    
                    await self.broadcast_to_chat(
                        chat_id,
                        {
                            "type": "message_response",
                            "chat_id": chat_id,
                            "user_id": user.get('id'),
                            "username": user.get('username'),
                            "text": file_data.get('text', ''),
                            "message_type": file_data.get('message_type', 'document'),
                            "file_url": file_data.get('file_url'),
                            "file_name": file_data.get('file_name'),
                            "file_size": file_data.get('file_size'),
                            "created_at": now,
                            "timestamp": now
                        },
                        exclude_user_id=user.get('id')
                    )
        
        except json.JSONDecodeError as e:
            logger.error(f"Ошибка декодирования JSON: {e}")
        except Exception as e:
            logger.error(f"Ошибка обработки WebSocket сообщения: {e}")
    
    async def send_personal_message(self, connection_id: str, message: Dict):
        if connection_id in self.active_connections:
            connection = self.active_connections[connection_id]
            
            try:
                await connection.websocket.send_text(json.dumps(message))
            except Exception as e:
                logger.error(f"Ошибка отправки сообщения: {e}")
    
    async def send_to_user(self, user_id: int, message: Dict):
        if user_id in self.user_connections:
            for connection_id in self.user_connections[user_id]:
                await self.send_personal_message(connection_id, message)
    
    async def send_to_chat(self, chat_id: int, message: Dict):
        for connection in self.active_connections.values():
            if chat_id in connection.subscribed_chats:
                await self.send_personal_message(
                    self._get_connection_id(connection.websocket),
                    message
                )
    
    async def broadcast_to_chat(self, chat_id: int, message: Dict, exclude_user_id: Optional[int] = None):
        for connection in self.active_connections.values():
            user_id = connection.user.get('id', 0)
            
            if (chat_id in connection.subscribed_chats and 
                user_id != exclude_user_id):
                await self.send_personal_message(
                    self._get_connection_id(connection.websocket),
                    message
                )
    
    async def check_bot_messages(self, user: Dict):
        user_id = user.get('id', 0)
        
        try:
            if not self.bot.message_queue.empty():
                message = await asyncio.wait_for(
                    self.bot.message_queue.get(),
                    timeout=0.1
                )
                
                if message.get('user_id') == user_id:
                    await self.send_to_user(
                        user_id,
                        {
                            "type": "bot_message",
                            "chat_id": message.get('chat_id'),
                            "message": message.get('response'),
                            "timestamp": message.get('timestamp')
                        }
                    )
        
        except asyncio.TimeoutError:
            pass
        except Exception as e:
            logger.error(f"Ошибка проверки сообщений бота: {e}")
    
    def get_connection_stats(self) -> Dict[str, Any]:
        total_connections = len(self.active_connections)
        total_users = len(self.user_connections)
        
        subscribed_chats = {}
        for connection in self.active_connections.values():
            for chat_id in connection.subscribed_chats:
                subscribed_chats[chat_id] = subscribed_chats.get(chat_id, 0) + 1
        
        return {
            "total_connections": total_connections,
            "total_users": total_users,
            "subscribed_chats": subscribed_chats,
            "timestamp": datetime.utcnow().isoformat()
        }