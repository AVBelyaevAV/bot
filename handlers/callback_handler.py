from typing import Dict, Any, Optional
from loguru import logger

# Убираем прямые импорты классов
# from handlers.weather_handler import WeatherCommandHandler, ForecastCommandHandler

from services.weather_service import weather_service


class CallbackHandler:
    """Обработчик callback данных от inline клавиатур"""
    
    def __init__(self, weather_handler, forecast_handler):
        """Принимаем готовые экземпляры хендлеров"""
        self.weather_handler = weather_handler
        self.forecast_handler = forecast_handler
    
    async def handle_callback(self, callback_data: str, chat_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        """Обработка callback данных"""
        
        logger.info(f"Processing callback: {callback_data} for user {user_id}")
        
        # Главное меню
        if callback_data == "main_menu":
            from core.bot_core import MargeletCore
            core = MargeletCore()
            return await core._handle_menu(chat_id, user_id, "/menu", [])
        
        # Меню помощи
        elif callback_data == "help":
            from core.bot_core import MargeletCore
            core = MargeletCore()
            return await core._handle_help(chat_id, user_id, "/help", [])
        
        elif callback_data == "commands":
            return {
                'text': "📚 *Список команд*\n\n"
                       "/start - Начать работу\n"
                       "/help - Справка\n"
                       "/menu - Главное меню\n"
                       "/settings - Настройки\n"
                       "/weather - Погода\n"
                       "/forecast - Прогноз\n"
                       "/stats - Статистика (админ)",
                'keyboard': 'help_menu',
                'parse_mode': 'Markdown'
            }
        
        elif callback_data == "faq":
            return {
                'text': "❓ *Часто задаваемые вопросы*\n\n"
                       "1. Как пользоваться ботом?\n"
                       "   Используйте команды или кнопки меню\n\n"
                       "2. Как узнать погоду?\n"
                       "   Нажмите /weather или выберите город из меню\n\n"
                       "3. Как изменить настройки?\n"
                       "   Используйте /settings или меню настроек",
                'keyboard': 'help_menu',
                'parse_mode': 'Markdown'
            }
        
        elif callback_data == "contact":
            return {
                'text': "📞 *Связаться с поддержкой*\n\n"
                       "Для связи с администратором используйте:\n"
                       "• Email: admin@margelet.local\n"
                       "• Или оставьте сообщение в общем чате",
                'keyboard': 'help_menu',
                'parse_mode': 'Markdown'
            }
        
        elif callback_data == "bug_report":
            return {
                'text': "🐛 *Сообщить об ошибке*\n\n"
                       "Опишите проблему в сообщении, и администратор получит уведомление.",
                'keyboard': 'help_menu',
                'parse_mode': 'Markdown',
                'next_state': 'waiting_for_bug_report'
            }
        
        # Меню настроек
        elif callback_data == "settings":
            from core.bot_core import MargeletCore
            core = MargeletCore()
            return await core._handle_settings(chat_id, user_id, "/settings", [])
        
        elif callback_data == "notifications":
            return {
                'text': "🔔 *Уведомления*\n\n"
                       "Выберите тип уведомлений:\n"
                       "• 🔔 Все уведомления\n"
                       "• 🔕 Только важные\n"
                       "• 🔇 Отключить",
                'keyboard': 'settings_menu',
                'parse_mode': 'Markdown'
            }
        
        elif callback_data == "security":
            return {
                'text': "🔒 *Безопасность*\n\n"
                       "Настройки конфиденциальности:\n"
                       "• 🛡️ Двухфакторная аутентификация\n"
                       "• 🔐 История входов\n"
                       "• 🚫 Блокировка устройств",
                'keyboard': 'settings_menu',
                'parse_mode': 'Markdown'
            }
        
        elif callback_data == "language":
            return {
                'text': "🌍 *Выберите язык*\n\n"
                       "🇷🇺 Русский\n"
                       "🇬🇧 English\n"
                       "🇩🇪 Deutsch\n"
                       "🇫🇷 Français",
                'keyboard': 'settings_menu',
                'parse_mode': 'Markdown'
            }
        
        elif callback_data == "theme":
            return {
                'text': "🎨 *Выберите тему*\n\n"
                       "☀️ Светлая\n"
                       "🌙 Темная\n"
                       "🔄 Автоматически (системная)",
                'keyboard': 'settings_menu',
                'parse_mode': 'Markdown'
            }
        
        # Меню погоды
        elif callback_data == "weather_menu":
            return await self.weather_handler._show_weather_menu()
        
        elif callback_data == "weather_custom":
            return {
                'text': "🌤️ *Введите название города*\n\n"
                       "Например: `/weather Париж` или `погода Берлин`",
                'keyboard': 'simple_reply',
                'parse_mode': 'Markdown',
                'next_state': 'waiting_for_city'
            }
        
        elif callback_data.startswith("weather_"):
            city_key = callback_data.replace("weather_", "")
            city_map = {
                "moscow": "Москва",
                "spb": "Санкт-Петербург",
                "london": "Лондон",
                "ny": "Нью-Йорк",
                "tokyo": "Токио",
                "dubai": "Дубай",
                "khanty": "Ханты-Мансийск"
            }
            
            city_name = city_map.get(city_key, city_key)
            return await self.weather_handler._get_weather_for_city(city_name)
        
        elif callback_data.startswith("forecast_"):
            city_key = callback_data.replace("forecast_", "")
            city_map = {
                "moscow": "Москва",
                "spb": "Санкт-Петербург",
                "london": "Лондон",
                "ny": "Нью-Йорк",
                "tokyo": "Токио",
                "dubai": "Дубай",
                "khanty": "Ханты-Мансийск"
            }
            city_name = city_map.get(city_key, city_key)
            return await self.forecast_handler._get_forecast_for_city(city_name)
        
        # Статистика (только для админов)
        elif callback_data == "stats":
            from core.bot_core import MargeletCore
            core = MargeletCore()
            return await core._handle_stats(chat_id, user_id, "/stats", [])
        
        # Поддержка
        elif callback_data == "support":
            return {
                'text': "📞 *Поддержка*\n\n"
                       "Как мы можем вам помочь?\n"
                       "• ❓ Вопросы по использованию\n"
                       "• 🐛 Сообщить об ошибке\n"
                       "• 💡 Предложить идею\n"
                       "• 👥 Связаться с администратором",
                'keyboard': 'help_menu',
                'parse_mode': 'Markdown'
            }
        
        return None