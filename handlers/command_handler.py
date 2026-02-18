from typing import List, Dict, Any
from handlers.base_handler import CommandHandler
from keyboards.base import KeyboardManager


class StartCommandHandler(CommandHandler):
    """Обработчик команды /start"""
    
    def __init__(self):
        super().__init__("start", "Начало работы с ботом")
    
    async def execute_command(self, chat_id: int, user_id: int, args: List[str]) -> Dict[str, Any]:
        welcome_text = """
        🎉 *Добро пожаловать в Margelet!*
        
        Это демонстрационная версия бота с веб-интерфейсом.
        
        *Основные возможности:*
        • Общение через веб-интерфейс
        • Inline и Reply клавиатуры
        • Управление состояниями диалога
        • Полная история сообщений
        
        Используйте /help для списка команд.
        Используйте /menu для главного меню.
        
        *Начните общение прямо сейчас!* 😊
        """
        
        return {
            'text': welcome_text,
            'keyboard': 'main_menu',  # Главное меню (reply клавиатура)
            'parse_mode': 'Markdown',
            'next_state': 'main_menu'
        }


class HelpCommandHandler(CommandHandler):
    """Обработчик команды /help"""
    
    def __init__(self):
        super().__init__("help", "Справка по командам")
    
    async def execute_command(self, chat_id: int, user_id: int, args: List[str]) -> Dict[str, Any]:
        help_text = """
        🤖 *Справка по командам Margelet*
        
        *Основные команды:*
        /start - Начать работу с ботом
        /help - Эта справка
        /menu - Главное меню
        /settings - Настройки
        
        *Команды администратора:*
        /stats - Статистика бота
        
        *Погода:*
        /weather - Погода в разных городах
        /forecast - Прогноз на 5 дней
        
        *Управление через веб-интерфейс:*
        1. Откройте веб-интерфейс
        2. Выберите чат
        3. Введите сообщение или используйте кнопки
        4. Просматривайте историю в реальном времени
        
        *Поддержка:*
        Для получения дополнительной помощи обратитесь к администратору.
        """
        
        return {
            'text': help_text,
            'keyboard': 'help_menu',  # Меню помощи (inline клавиатура)
            'parse_mode': 'Markdown'
        }


class MenuCommandHandler(CommandHandler):
    """Обработчик команды /menu"""
    
    def __init__(self):
        super().__init__("menu", "Главное меню")
    
    async def execute_command(self, chat_id: int, user_id: int, args: List[str]) -> Dict[str, Any]:
        menu_text = """
        📱 *Главное меню*
        
        Выберите раздел, используя кнопки ниже:
        """
        
        return {
            'text': menu_text,
            'keyboard': 'main_menu',  # Главное меню (reply клавиатура)
            'parse_mode': 'Markdown',
            'next_state': 'main_menu'
        }


class SettingsCommandHandler(CommandHandler):
    """Обработчик команды /settings"""
    
    def __init__(self):
        super().__init__("settings", "Настройки бота")
    
    async def execute_command(self, chat_id: int, user_id: int, args: List[str]) -> Dict[str, Any]:
        settings_text = """
        ⚙️ *Настройки*
        
        Настройте параметры бота, используя кнопки ниже:
        
        • 🔔 Уведомления - включить/отключить уведомления
        • 🔒 Безопасность - настройки конфиденциальности
        • 🌍 Язык - выбрать язык интерфейса
        • 🎨 Тема - светлая/темная тема
        """
        
        return {
            'text': settings_text,
            'keyboard': 'settings_menu',  # Меню настроек (inline клавиатура)
            'parse_mode': 'Markdown',
            'next_state': 'settings'
        }


class StatsCommandHandler(CommandHandler):
    """Обработчик команды /stats (только для администраторов)"""
    
    def __init__(self):
        super().__init__("stats", "Статистика бота (только для админов)")
        self.admin_only = True
    
    async def execute_command(self, chat_id: int, user_id: int, args: List[str]) -> Dict[str, Any]:
        stats_text = """
        📊 *Статистика бота*
        
        *Общая статистика:*
        • Сообщений обработано: 0
        • Команд обработано: 0
        • Ошибок: 0
        
        *Пользователи:*
        • Всего пользователей: 0
        • Активных сейчас: 0
        
        *Чаты и сообщения:*
        • Всего чатов: 0
        • Всего сообщений: 0
        
        *Система:*
        • Время работы: 0ч 0м
        • Статус погоды: ✅ Активна
        """
        
        return {
            'text': stats_text,
            'keyboard': 'main_menu',
            'parse_mode': 'Markdown'
        }