import asyncio
import json
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
from loguru import logger

from handlers.callback_handler import CallbackHandler
from database.models import Base, User, BotUser, Chat, Message, BotCommand, KeyboardTemplate
from core.session import SessionManager
from core.storage import StorageManager
from handlers.base_handler import BaseHandler
from keyboards.base import KeyboardManager

# Импорт хендлеров погоды
from handlers.weather_handler import (
    WeatherCommandHandler,
    ForecastCommandHandler,
    WeatherCallbackHandler
)

# Импорт сервиса погоды
from services.weather_service import weather_service


class MargeletCore:
    """Ядро системы Margelet"""
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.started = False
        self.start_time = datetime.utcnow()
        
        # Менеджеры
        self.session_manager = SessionManager()
        self.storage = StorageManager(self.config.get('database_url', 'sqlite+aiosqlite:///./margelet.db'))
        self.keyboard_manager = KeyboardManager()
        
        # Очереди
        self.message_queue = asyncio.Queue()
        self.event_queue = asyncio.Queue()
        
        # Хендлеры
        self.handlers: List[BaseHandler] = []
        self.command_handlers: Dict[str, Dict[str, Any]] = {}
        
        # Состояния пользователей
        self.user_states: Dict[int, str] = {}
        self.user_data: Dict[int, Dict] = {}
        
        # Инициализация хендлеров погоды
        self.weather_handler = WeatherCommandHandler()
        self.forecast_handler = ForecastCommandHandler()
        
        # Инициализация callback хендлера
        self.callback_handler = CallbackHandler(self.weather_handler, self.forecast_handler)
        
        # Статистика
        self.metrics = {
            'messages_processed': 0,
            'commands_processed': 0,
            'errors': 0,
            'users_active': 0,
        }
        
        logger.info("MargeletCore инициализирован")
    
    async def initialize(self):
        """Инициализация ядра"""
        try:
            # Инициализация базы данных
            await self.storage.initialize()
            
            # Загрузка команд из базы
            await self._load_commands_from_db()
            
            # Загрузка шаблонов клавиатур
            await self._load_keyboard_templates()
            
            # Создание системного пользователя
            await self._ensure_system_user()
            
            # Проверка статуса сервиса погоды
            if weather_service.enabled:
                logger.info("✅ Weather service initialized with OpenWeather API")
            else:
                logger.warning("⚠️ Weather service disabled - no API key provided")
                logger.warning("   To enable weather, add OPENWEATHER_API_KEY to .env file")
            
            self.started = True
            logger.info("✅ MargeletCore успешно инициализирован")
            
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации MargeletCore: {e}")
            raise
    
    async def _load_commands_from_db(self):
        """Загрузка команд из базы данных"""
        try:
            async with self.storage.session() as session:
                commands = await session.get_all(BotCommand, filters={'is_active': True})
                
                for cmd in commands:
                    self.register_command(
                        command=cmd.command,
                        handler=self._get_handler_function(cmd.handler_function),
                        description=cmd.description,
                        admin_only=cmd.admin_only
                    )
            
            logger.info(f"📚 Загружено {len(self.command_handlers)} команд из БД")
            
        except Exception as e:
            logger.error(f"Ошибка загрузки команд из БД: {e}")
    
    async def _load_keyboard_templates(self):
        """Загрузка шаблонов клавиатур"""
        try:
            async with self.storage.session() as session:
                templates = await session.get_all(KeyboardTemplate, filters={'is_active': True})
                
                for template in templates:
                    # Регистрируем шаблон в KeyboardManager
                    # Здесь нужно адаптировать под ваш KeyboardManager
                    pass
            
            logger.info(f"📋 Загружено {len(self.keyboard_manager.templates)} шаблонов клавиатур")
            
        except Exception as e:
            logger.error(f"Ошибка загрузки шаблонов клавиатур: {e}")
    
    async def _ensure_system_user(self):
        """Создание системного пользователя (бота)"""
        try:
            async with self.storage.session() as session:
                bot_user = await session.get_one(
                    BotUser, 
                    filters={'id': 0}
                )
                
                if not bot_user:
                    bot_user = BotUser(
                        id=0,
                        username='margelet_bot',
                        first_name='Margelet Bot',
                        is_bot=True,
                        state='active',
                        created_at=datetime.utcnow(),
                        last_activity=datetime.utcnow()
                    )
                    await session.add(bot_user)
                    logger.info("🤖 Создан системный пользователь (бот)")
                else:
                    logger.debug("✓ Системный пользователь уже существует")
                    
        except Exception as e:
            logger.error(f"Ошибка создания системного пользователя: {e}")
    
    def _get_handler_function(self, function_name: str) -> Callable:
        """Получение функции-обработчика по имени"""
        
        handlers_map = {
            'start_command': self._handle_start,
            'help_command': self._handle_help,
            'menu_command': self._handle_menu,
            'settings_command': self._handle_settings,
            'stats_command': self._handle_stats,
            'weather_command': self._handle_weather,
            'forecast_command': self._handle_forecast,
            'default_command': self._handle_default,
        }
        
        return handlers_map.get(function_name, self._handle_default)
    
    def register_handler(self, handler: BaseHandler):
        """Регистрация хендлера"""
        self.handlers.append(handler)
        # Сортируем по приоритету (меньше = выше)
        self.handlers.sort(key=lambda h: getattr(h, 'priority', 100))
        logger.debug(f"📌 Зарегистрирован хендлер: {handler.__class__.__name__} (priority: {getattr(handler, 'priority', 100)})")
    
    def register_command(self, command: str, handler: Callable, 
                        description: str = "", admin_only: bool = False):
        """Регистрация команды"""
        self.command_handlers[command] = {
            'handler': handler,
            'description': description,
            'admin_only': admin_only
        }
        admin_mark = "👑" if admin_only else ""
        logger.debug(f"📌 Зарегистрирована команда: {command} {admin_mark} - {description}")
    
    async def process_message(self, chat_id: int, user_id: int, 
                            text: str, message_type: str = "text",
                            source: str = "web") -> Dict[str, Any]:
        """
        Основной метод обработки сообщений
        """
        try:
            self.metrics['messages_processed'] += 1
            
            # Получаем или создаем пользователя
            user = await self._get_or_create_user(user_id)
            
            # Получаем или создаем чат
            chat = await self._get_or_create_chat(chat_id, user_id)
            
            # Обновляем активность пользователя
            user.last_activity = datetime.utcnow()
            
            # Сохраняем входящее сообщение
            message = await self._save_message(
                chat_id=chat_id,
                user_id=user_id,
                text=text,
                message_type=message_type,
                is_outgoing=False
            )
            
            # Проверяем команду
            response = None
            
            if text.startswith('/'):
                command_parts = text.split()
                command = command_parts[0].lower()
                
                if command in self.command_handlers:
                    self.metrics['commands_processed'] += 1
                    
                    cmd_data = self.command_handlers[command]
                    
                    # Проверка прав администратора
                    if cmd_data['admin_only']:
                        # Проверяем, является ли пользователь администратором
                        is_admin = await self._check_user_admin(user_id)
                        if not is_admin:
                            return {
                                'text': "🚫 У вас нет прав для использования этой команды.",
                                'keyboard': 'main_menu'
                            }
                    
                    response = await cmd_data['handler'](
                        chat_id=chat_id,
                        user_id=user_id,
                        text=text,
                        args=command_parts[1:] if len(command_parts) > 1 else []
                    )
                else:
                    response = await self._handle_unknown_command(
                        chat_id, user_id, command
                    )
            else:
                # Обработка обычного сообщения
                response = await self._process_text_message(
                    chat_id, user_id, text, user.state if user else 'start'
                )
            
            # Если есть ответ - сохраняем и отправляем
            if response:
                # Сохраняем исходящее сообщение
                await self._save_message(
                    chat_id=chat_id,
                    user_id=0,  # От бота
                    text=response.get('text', ''),
                    message_type="text",
                    is_outgoing=True,
                    reply_markup=response.get('keyboard')
                )
                
                # Добавляем в очередь для отправки
                await self.message_queue.put({
                    'type': 'message_response',
                    'chat_id': chat_id,
                    'user_id': user_id,
                    'response': response,
                    'timestamp': datetime.utcnow().isoformat()
                })
                
                # Обновляем состояние пользователя если нужно
                if 'next_state' in response:
                    await self._update_user_state(user_id, response['next_state'])
                
                # Сохраняем пользовательские данные если есть
                if 'user_data' in response:
                    await self._update_user_data(user_id, response['user_data'])
                
                return response
            
            return {'text': 'Сообщение обработано', 'success': True}
            
        except Exception as e:
            self.metrics['errors'] += 1
            logger.error(f"❌ Ошибка обработки сообщения: {e}")
            import traceback
            traceback.print_exc()
            
            return {
                'text': 'Произошла ошибка при обработке сообщения',
                'success': False,
                'error': str(e)
            }
    
    async def _get_or_create_user(self, user_id: int) -> Optional[BotUser]:
        """Получение или создание пользователя"""
        try:
            async with self.storage.session() as session:
                user = await session.get_one(BotUser, filters={'id': user_id})
                
                if not user:
                    user = BotUser(
                        id=user_id,
                        username=f"user_{user_id}",
                        first_name=f"User_{user_id}",
                        state='start',
                        created_at=datetime.utcnow(),
                        last_activity=datetime.utcnow()
                    )
                    await session.add(user)
                    logger.info(f"👤 Создан новый пользователь: {user_id}")
                
                return user
                
        except Exception as e:
            logger.error(f"Ошибка получения/создания пользователя {user_id}: {e}")
            return None
    
    async def _get_or_create_chat(self, chat_id: int, user_id: int) -> Optional[Chat]:
        """Получение или создание чата"""
        try:
            async with self.storage.session() as session:
                chat = await session.get_one(Chat, filters={'id': chat_id})
                
                if not chat:
                    chat = Chat(
                        id=chat_id,
                        type='private' if chat_id == user_id else 'group',
                        title=f"Chat with User_{user_id}" if chat_id == user_id else f"Group Chat {chat_id}",
                        created_at=datetime.utcnow()
                    )
                    await session.add(chat)
                    logger.info(f"💬 Создан новый чат: {chat_id}")
                
                return chat
                
        except Exception as e:
            logger.error(f"Ошибка получения/создания чата {chat_id}: {e}")
            return None
    
    async def _save_message(self, chat_id: int, user_id: int, text: str,
                           message_type: str, is_outgoing: bool,
                           reply_markup: Any = None) -> Optional[Message]:
        """Сохранение сообщения в базу"""
        try:
            async with self.storage.session() as session:
                # Генерируем ID сообщения
                message_id = int(datetime.utcnow().timestamp() * 1000)
                
                message = Message(
                    message_id=message_id,
                    chat_id=chat_id,
                    user_id=user_id if not is_outgoing else 0,  # 0 для бота
                    text=text,
                    message_type=message_type,
                    reply_markup=reply_markup if isinstance(reply_markup, dict) else None,
                    is_outgoing=is_outgoing,
                    is_delivered=True,
                    is_read=False,
                    created_at=datetime.utcnow()
                )
                
                await session.add(message)
                return message
                
        except Exception as e:
            logger.error(f"Ошибка сохранения сообщения: {e}")
            return None
    
    async def _update_user_state(self, user_id: int, state: str):
        """Обновление состояния пользователя"""
        try:
            async with self.storage.session() as session:
                user = await session.get_one(BotUser, filters={'id': user_id})
                if user:
                    user.state = state
                    user.updated_at = datetime.utcnow()
                    logger.debug(f"🔄 Состояние пользователя {user_id} изменено на '{state}'")
                    
        except Exception as e:
            logger.error(f"Ошибка обновления состояния пользователя {user_id}: {e}")
    
    async def _update_user_data(self, user_id: int, data: Dict):
        """Обновление пользовательских данных"""
        try:
            async with self.storage.session() as session:
                user = await session.get_one(BotUser, filters={'id': user_id})
                if user:
                    current_data = user.extra_data or {}
                    current_data.update(data)
                    user.extra_data = current_data
                    user.updated_at = datetime.utcnow()
                    
        except Exception as e:
            logger.error(f"Ошибка обновления данных пользователя {user_id}: {e}")
    
    async def _check_user_admin(self, user_id: int) -> bool:
        """Проверка, является ли пользователь администратором"""
        try:
            async with self.storage.session() as session:
                # Проверяем в таблице User (администраторы веб-интерфейса)
                user = await session.get_one(User, filters={'id': user_id})
                return user.is_admin if user else False
                
        except Exception:
            return False
    
    # ==================== ОБРАБОТЧИКИ КОМАНД ====================
    
    async def _handle_start(self, chat_id: int, user_id: int, 
                           text: str, args: List[str]) -> Dict[str, Any]:
        """Обработчик команды /start"""
        welcome_text = """
        🎉 *Добро пожаловать в Margelet!*
        
        Я ваш виртуальный помощник с веб-интерфейсом.
        
        *Доступные команды:*
        /help - Справка по командам
        /menu - Главное меню
        /settings - Настройки
        /weather - Погода 🌤️
        /forecast - Прогноз на 5 дней 📅
        
        *Как пользоваться:*
        • Вводите сообщения в поле ввода
        • Используйте кнопки для быстрых действий
        • Просматривайте историю в реальном времени
        
        Начните общение прямо сейчас! 😊
        """
        
        # Приветствие в зависимости от статуса погоды
        if weather_service.enabled:
            welcome_text += "\n\n✨ *Погода активна!* Попробуйте /weather Ханты-Мансийск"
        
        return {
            'text': welcome_text,
            'keyboard': 'main_menu',
            'next_state': 'main_menu'
        }
    
    async def _handle_help(self, chat_id: int, user_id: int,
                          text: str, args: List[str]) -> Dict[str, Any]:
        """Обработчик команды /help"""
        help_text = """
        🤖 *Margelet Help - Справка*
        
        *Основные команды:*
        /start - Начать работу
        /help - Эта справка
        /menu - Главное меню
        /settings - Настройки
        
        *Погода:*
        /weather [город] - Погода сейчас
        /forecast [город] - Прогноз на 5 дней
        
        *Примеры использования погоды:*
        • `/weather Ханты-Мансийск`
        • `погода Лондон`
        • `/weather New York`
        • `/forecast Париж`
        
        *Команды администратора:*
        /stats - Статистика бота
        
        *Управление через веб-интерфейс:*
        • Отправляйте сообщения в поле ввода
        • Используйте кнопки для быстрых действий
        • Просматривайте историю переписки
        • Загружайте файлы и фото
        
        Для дополнительной помощи обратитесь к администратору.
        """
        
        return {
            'text': help_text,
            'keyboard': 'help_menu'
        }
    
    async def _handle_menu(self, chat_id: int, user_id: int,
                          text: str, args: List[str]) -> Dict[str, Any]:
        """Обработчик команды /menu"""
        menu_text = """
        📱 *Главное меню*
        
        Выберите раздел:
        """
        
        return {
            'text': menu_text,
            'keyboard': 'main_menu',
            'next_state': 'main_menu'
        }
    
    async def _handle_settings(self, chat_id: int, user_id: int,
                              text: str, args: List[str]) -> Dict[str, Any]:
        """Обработчик команды /settings"""
        settings_text = """
        ⚙️ *Настройки*
        
        Выберите раздел настроек:
        """
        
        return {
            'text': settings_text,
            'keyboard': 'settings_menu',
            'next_state': 'settings'
        }
    
    async def _handle_stats(self, chat_id: int, user_id: int,
                           text: str, args: List[str]) -> Dict[str, Any]:
        """Обработчик команды /stats (только для админов)"""
        
        # Получаем статистику
        stats = await self.get_statistics()
        
        # Форматирование времени работы
        uptime = stats['uptime']
        if isinstance(uptime, str):
            uptime_str = uptime
        else:
            hours = uptime.seconds // 3600
            minutes = (uptime.seconds % 3600) // 60
            uptime_str = f"{hours}ч {minutes}м"
        
        stats_text = f"""
        📊 *Статистика бота*
        
        *Общая статистика:*
        • Сообщений обработано: {stats['metrics']['messages_processed']}
        • Команд обработано: {stats['metrics']['commands_processed']}
        • Ошибок: {stats['metrics']['errors']}
        
        *Пользователи:*
        • Всего пользователей: {stats['total_users']}
        • Активных сейчас: {stats['active_users']}
        
        *Чаты и сообщения:*
        • Всего чатов: {stats['total_chats']}
        • Всего сообщений: {stats['total_messages']}
        
        *Система:*
        • Время работы: {uptime_str}
        • Статус погоды: {'✅ Активна' if weather_service.enabled else '❌ Отключена'}
        """
        
        return {
            'text': stats_text,
            'keyboard': 'main_menu'
        }
    
    async def _handle_weather(self, chat_id: int, user_id: int, 
                             text: str, args: List[str]) -> Dict[str, Any]:
        """Обработчик команды /weather"""
        
        # Проверяем статус сервиса погоды
        if not weather_service.enabled:
            return {
                'text': "⚠️ *Сервис погоды временно недоступен*\n\n"
                       "API ключ OpenWeather не настроен. Обратитесь к администратору.",
                'keyboard': 'main_menu'
            }
        
        logger.info(f"Weather handler called with text: {text}, args: {args}")
        
        # Проверяем, не callback ли это
        if text.startswith('callback_'):
            callback_data = text.replace('callback_', '', 1)
            logger.info(f"Processing weather callback: {callback_data}")
            
            result = await self.weather_callback_handler.handle_callback(
                callback_data, chat_id, user_id
            )
            if result:
                logger.info(f"Weather callback returned result for {callback_data}")
                return result
            else:
                logger.warning(f"No result from weather callback for {callback_data}")
                return {
                    'text': f"❌ Не удалось обработать callback: {callback_data}",
                    'keyboard': 'weather_menu'
                }
        
        # Создаем сообщение для проверки can_handle
        message = {
            'chat_id': chat_id,
            'user_id': user_id,
            'text': text,
            'message_type': 'text',
            'callback_data': None
        }
        
        # Проверяем, может ли weather_handler обработать это сообщение
        can_handle = await self.weather_handler.can_handle(message)
        logger.info(f"Weather handler can_handle: {can_handle}")
        
        if can_handle:
            result = await self.weather_handler.execute_command(chat_id, user_id, args)
            logger.info(f"Weather handler returned result")
            return result
        
        # Если не обработано, показываем меню
        logger.info("Showing weather menu")
        return await self.weather_handler._show_weather_menu()
    
    async def _handle_forecast(self, chat_id: int, user_id: int,
                              text: str, args: List[str]) -> Dict[str, Any]:
        """Обработчик команды /forecast"""
        
        # Проверяем статус сервиса погоды
        if not weather_service.enabled:
            return {
                'text': "⚠️ *Сервис погоды временно недоступен*",
                'keyboard': 'main_menu'
            }
        
        # Проверяем, не callback ли это
        if text.startswith('callback_'):
            callback_data = text.replace('callback_', '')
            result = await self.weather_callback_handler.handle_callback(
                callback_data, chat_id, user_id
            )
            if result:
                return result
        
        # Обычная команда
        message = {
            'chat_id': chat_id,
            'user_id': user_id,
            'text': text,
            'message_type': 'text',
            'callback_data': None
        }
        
        if await self.forecast_handler.can_handle(message):
            return await self.forecast_handler.execute_command(chat_id, user_id, args)
        
        return {
            'text': "❓ *Не удалось обработать запрос прогноза*\n\n"
                   "Используйте:\n"
                   "• `/forecast Ханты-Мансийск`\n"
                   "• `прогноз Лондон`",
            'keyboard': 'main_menu'
        }
    
    async def _handle_default(self, chat_id: int, user_id: int,
                             text: str, args: List[str]) -> Dict[str, Any]:
        """Обработчик по умолчанию (для неизвестных команд)"""
        return {
            'text': f"❓ Неизвестная команда: {text}\n\nИспользуйте /help для списка команд",
            'keyboard': 'main_menu'
        }
    
    async def _handle_unknown_command(self, chat_id: int, user_id: int,
                                     command: str) -> Dict[str, Any]:
        """Обработка неизвестной команды"""
        return {
            'text': f"❓ Неизвестная команда: {command}\n\nИспользуйте /help для списка команд",
            'keyboard': 'main_menu'
        }
    
    async def _process_text_message(self, chat_id: int, user_id: int,
                                   text: str, user_state: str) -> Dict[str, Any]:
        """Обработка текстового сообщения"""
        
        # Проверяем callback данные (для inline клавиатур)
        if text.startswith('callback_'):
            callback_data = text.replace('callback_', '', 1)
            logger.info(f"Processing callback in bot_core: {callback_data}")
            
            # Обработка через callback_handler
            if hasattr(self, 'callback_handler') and self.callback_handler:
                callback_result = await self.callback_handler.handle_callback(
                    callback_data, chat_id, user_id
                )
                if callback_result:
                    logger.info(f"Callback handler returned result for {callback_data}")
                    return callback_result
            
            # Если не обработано, возвращаем сообщение об ошибке
            return {
                'text': f"❌ Неизвестный callback: {callback_data}",
                'keyboard': 'main_menu',
                'parse_mode': 'Markdown'
            }
        
        # Машина состояний пользователя
        if user_state == 'waiting_for_name':
            return {
                'text': f"Приятно познакомиться, {text}! 😊",
                'keyboard': 'main_menu',
                'next_state': 'main_menu',
                'user_data': {'name': text}
            }
        
        elif user_state == 'waiting_for_email':
            # Простая валидация email
            if '@' in text and '.' in text and len(text) > 5:
                return {
                    'text': f"✅ Email сохранен: {text}",
                    'keyboard': 'main_menu',
                    'next_state': 'main_menu',
                    'user_data': {'email': text}
                }
            else:
                return {
                    'text': "❌ Пожалуйста, введите корректный email (например: name@domain.com)",
                    'next_state': 'waiting_for_email'
                }
        
        elif user_state == 'waiting_for_city':
            # Обработка ввода города для погоды
            if text.strip():
                # Проверяем, не команда ли это
                if text.startswith('/'):
                    return await self._handle_weather(chat_id, user_id, text, [text[1:]])
                
                # Отправляем запрос погоды
                return await self._handle_weather(
                    chat_id, user_id, f"/weather {text}", [text]
                )
        
        # Дефолтная обработка через зарегистрированные хендлеры
        for handler in self.handlers:
            try:
                result = await handler.process({
                    'chat_id': chat_id,
                    'user_id': user_id,
                    'text': text,
                    'message_type': 'text',
                    'user_state': user_state
                })
                
                if result:
                    return result
            except Exception as e:
                logger.error(f"Ошибка в хендлере {handler.__class__.__name__}: {e}")
        
        # Если ни один хендлер не сработал
        import random
        default_responses = [
            "Понял вас! 👍",
            "Интересно... Расскажите подробнее? 🤔",
            "Записал! Что еще вас интересует? 📝",
            "Хорошо, продолжаем! 🚀",
            "Спасибо за сообщение! Чем еще могу помочь?",
            "Я вас понял. Есть что-то еще?",
            "Отличное замечание! 👍",
            "Продолжайте, я слушаю... 👂"
        ]
        
        return {
            'text': random.choice(default_responses),
            'keyboard': 'simple_reply'
        }
    
    # ==================== МЕТОДЫ ДЛЯ РАБОТЫ С ЧАТАМИ ====================
    
    async def get_chat_history(self, chat_id: int, limit: int = 50) -> List[Dict]:
        """Получение истории чата"""
        try:
            async with self.storage.session() as session:
                messages = await session.get_all(
                    Message,
                    filters={'chat_id': chat_id},
                    order_by='created_at',
                    limit=limit
                )
                
                result = []
                for msg in messages:
                    # Получаем информацию об отправителе
                    sender_name = "Margelet Bot"
                    if msg.user_id and msg.user_id > 0:
                        user = await session.get_one(BotUser, filters={'id': msg.user_id})
                        if user:
                            sender_name = user.first_name or user.username or f"User_{msg.user_id}"
                    
                    result.append({
                        'id': msg.id,
                        'message_id': msg.message_id,
                        'chat_id': msg.chat_id,
                        'user_id': msg.user_id or 0,
                        'username': sender_name,
                        'text': msg.text,
                        'message_type': msg.message_type,
                        'is_outgoing': msg.is_outgoing,
                        'is_read': msg.is_read,
                        'created_at': msg.created_at.isoformat(),
                        'updated_at': msg.updated_at.isoformat() if msg.updated_at else None,
                        'reply_markup': msg.reply_markup
                    })
                
                return sorted(result, key=lambda x: x['created_at'])
                
        except Exception as e:
            logger.error(f"Ошибка получения истории чата {chat_id}: {e}")
            return []
    
    async def get_user_chats(self, user_id: int) -> List[Dict]:
        """Получение списка чатов пользователя"""
        try:
            async with self.storage.session() as session:
                # Находим все сообщения пользователя
                messages = await session.get_all(
                    Message,
                    filters={'user_id': user_id},
                    order_by='created_at',
                    descending=True
                )
                
                # Группируем по чатам
                chats_dict = {}
                for msg in messages:
                    if msg.chat_id not in chats_dict:
                        chat = await session.get_one(Chat, filters={'id': msg.chat_id})
                        if chat:
                            chats_dict[msg.chat_id] = {
                                'chat_id': msg.chat_id,
                                'title': chat.title or f"Chat {msg.chat_id}",
                                'last_message': msg.text[:50] + '...' if len(msg.text) > 50 else msg.text,
                                'last_activity': msg.created_at.isoformat(),
                                'type': chat.type,
                                'unread_count': 0  # TODO: реализовать подсчет непрочитанных
                            }
                
                # Если нет сообщений, возвращаем тестовые данные
                if not chats_dict:
                    # Общий чат
                    chats_dict[999999] = {
                        'chat_id': 999999,
                        'title': "👥 Общий чат",
                        'last_message': "Добро пожаловать в общий чат!",
                        'last_activity': datetime.utcnow().isoformat(),
                        'type': 'group',
                        'unread_count': 0
                    }
                    
                    # Чат с ботом
                    chats_dict[user_id] = {
                        'chat_id': user_id,
                        'title': "🤖 Чат с ботом",
                        'last_message': "Привет! Как дела?",
                        'last_activity': datetime.utcnow().isoformat(),
                        'type': 'private',
                        'unread_count': 0
                    }
                
                return list(chats_dict.values())
                
        except Exception as e:
            logger.error(f"Ошибка получения чатов пользователя {user_id}: {e}")
            return []
    
    async def send_message_with_keyboard(self, chat_id: int, text: str,
                                        keyboard_name: str) -> Dict[str, Any]:
        """Отправка сообщения с клавиатурой"""
        keyboard = self.keyboard_manager.get_template(keyboard_name)
        
        if not keyboard:
            return {
                'text': f"❌ Шаблон клавиатуры '{keyboard_name}' не найден",
                'success': False
            }
        
        response = await self.process_message(
            chat_id=chat_id,
            user_id=0,  # От бота
            text=text,
            message_type="text_with_keyboard"
        )
        
        if response.get('success', True):
            response['keyboard'] = keyboard
        
        return response
    
    # ==================== СТАТИСТИКА ====================
    
    async def get_statistics(self) -> Dict[str, Any]:
        """Получение статистики"""
        try:
            async with self.storage.session() as session:
                total_users = await session.count(BotUser)
                total_messages = await session.count(Message)
                total_chats = await session.count(Chat)
                
                # Активные пользователи (за последний час)
                hour_ago = datetime.utcnow() - timedelta(hours=1)
                active_users = await session.count(
                    BotUser,
                    filters={'last_activity': ('>=', hour_ago)}
                )
                
                # Количество админов
                total_admins = await session.count(User, filters={'is_admin': True})
            
            return {
                'metrics': self.metrics,
                'total_users': total_users,
                'total_messages': total_messages,
                'total_chats': total_chats,
                'active_users': active_users,
                'total_admins': total_admins,
                'uptime': datetime.utcnow() - self.start_time,
                'weather_enabled': weather_service.enabled
            }
            
        except Exception as e:
            logger.error(f"Ошибка получения статистики: {e}")
            return {
                'metrics': self.metrics,
                'total_users': 0,
                'total_messages': 0,
                'total_chats': 0,
                'active_users': 0,
                'total_admins': 0,
                'uptime': datetime.utcnow() - self.start_time,
                'weather_enabled': weather_service.enabled
            }
    
    # ==================== ОЧИСТКА ====================
    
    async def cleanup(self):
        """Очистка ресурсов"""
        self.started = False
        await self.storage.close()
        logger.info("🛑 MargeletCore остановлен")