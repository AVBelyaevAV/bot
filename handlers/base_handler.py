from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from datetime import datetime


class BaseHandler(ABC):
    """Базовый класс для хендлеров"""
    
    def __init__(self, name: str, description: str = ""):
        self.name = name
        self.description = description
        self.priority = 0  # Приоритет обработки (меньше = выше)
    
    @abstractmethod
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        """Может ли хендлер обработать сообщение"""
        pass
    
    @abstractmethod
    async def handle(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Обработка сообщения"""
        pass
    
    async def process(self, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Основной метод обработки"""
        if await self.can_handle(message):
            return await self.handle(message)
        return None


class CommandHandler(BaseHandler):
    """Хендлер команд"""
    
    def __init__(self, command: str, description: str = "", admin_only: bool = False):
        super().__init__(f"command_{command}", description)
        self.command = command
        self.admin_only = admin_only
    
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        text = message.get('text', '').strip()
        return text.startswith(f'/{self.command}')
    
    async def handle(self, message: Dict[str, Any]) -> Dict[str, Any]:
        chat_id = message.get('chat_id')
        user_id = message.get('user_id')
        text = message.get('text', '')
        
        # Разбиваем команду на части
        parts = text.split()
        command = parts[0]
        args = parts[1:] if len(parts) > 1 else []
        
        # Проверка прав администратора
        if self.admin_only:
            # Здесь должна быть проверка прав пользователя
            # Для демо всегда разрешаем
            pass
        
        return await self.execute_command(chat_id, user_id, args)
    
    @abstractmethod
    async def execute_command(self, chat_id: int, user_id: int, args: List[str]) -> Dict[str, Any]:
        """Выполнение команды"""
        pass


class MessageHandler(BaseHandler):
    """Хендлер текстовых сообщений"""
    
    def __init__(self, pattern: str = "", description: str = ""):
        super().__init__("message_handler", description)
        self.pattern = pattern.lower()
    
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        if message.get('message_type') != 'text':
            return False
        
        text = message.get('text', '').lower()
        
        if not self.pattern:
            return True
        
        return self.pattern in text
    
    async def handle(self, message: Dict[str, Any]) -> Dict[str, Any]:
        return await self.process_message(message)
    
    @abstractmethod
    async def process_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Обработка сообщения"""
        pass


class StateHandler(BaseHandler):
    """Хендлер состояний пользователя"""
    
    def __init__(self, state: str, description: str = ""):
        super().__init__(f"state_{state}", description)
        self.state = state
    
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        # В реальном приложении нужно получить состояние пользователя
        # Для демо всегда возвращаем True если состояние совпадает
        user_state = message.get('user_state', 'start')
        return user_state == self.state
    
    async def handle(self, message: Dict[str, Any]) -> Dict[str, Any]:
        return await self.handle_state(message)
    
    @abstractmethod
    async def handle_state(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Обработка сообщения в определенном состоянии"""
        pass