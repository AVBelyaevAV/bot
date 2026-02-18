from typing import List, Dict, Any, Optional
import re
from loguru import logger

from handlers.base_handler import CommandHandler
from services.weather_service import weather_service
from keyboards.base import KeyboardManager


class WeatherCommandHandler(CommandHandler):
    """Обработчик команд для получения погоды"""
    
    def __init__(self):
        super().__init__("weather", "Получить информацию о погоде")
        self.weather_service = weather_service
    
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        """Проверяем, может ли хендлер обработать сообщение"""
        text = message.get('text', '').strip()
        
        # Проверяем команду /weather
        if text.startswith('/weather'):
            return True
        
        # Проверяем сообщения типа "погода Москва" или "weather Moscow"
        text_lower = text.lower()
        weather_patterns = [
            r'^погода\s+(.+)',
            r'^weather\s+(.+)',
            r'^погода$',
            r'^weather$'
        ]
        
        for pattern in weather_patterns:
            if re.match(pattern, text_lower, re.IGNORECASE):
                return True
        
        return False
    
    async def execute_command(self, chat_id: int, user_id: int, args: List[str]) -> Dict[str, Any]:
        """Выполнение команды погоды"""
        
        # Проверяем, включен ли сервис погоды
        if not self.weather_service.enabled:
            return {
                'text': "⚠️ *Сервис погоды временно недоступен*\n\n"
                       "API ключ OpenWeather не настроен. Обратитесь к администратору.",
                'keyboard': 'main_menu',
                'parse_mode': 'Markdown'
            }
        
        # Получаем текст сообщения (для парсинга города)
        message_text = ' '.join(args) if args else ''
        
        # Если нет аргументов, показываем меню выбора города
        if not message_text:
            return await self._show_weather_menu()
        
        # Пытаемся извлечь название города
        city = self._extract_city(message_text)
        
        if not city:
            return {
                'text': "❓ *Не удалось определить город*\n\n"
                       "Пожалуйста, укажите название города:\n"
                       "• `/weather Москва`\n"
                       "• `погода Лондон`\n"
                       "• `/weather New York`",
                'keyboard': 'simple_reply',
                'parse_mode': 'Markdown'
            }
        
        # Получаем погоду для указанного города
        return await self._get_weather_for_city(city)
    
    def _extract_city(self, text: str) -> Optional[str]:
        """Извлечение названия города из текста"""
        if not text:
            return None
        
        text = text.strip()
        
        # Удаляем команды и служебные слова
        patterns_to_remove = [
            r'^/weather\s+',
            r'^погода\s+',
            r'^weather\s+',
            r'^погода$',
            r'^weather$'
        ]
        
        for pattern in patterns_to_remove:
            text = re.sub(pattern, '', text, flags=re.IGNORECASE)
        
        # Убираем лишние пробелы и возвращаем результат
        city = text.strip()
        
        # Если осталась пустая строка, возвращаем None
        if not city or city.lower() in ['погода', 'weather']:
            return None
        
        return city
    
    async def _show_weather_menu(self) -> Dict[str, Any]:
        """Показать меню выбора города для погоды"""
        
        # Создаем inline клавиатуру с популярными городами
        keyboard_manager = KeyboardManager()
        
        popular_cities = [
            [{"text": "⛰️ Ханты-Мансийск", "callback_data": "weather_khanty"}],
            [{"text": "🌆 Москва", "callback_data": "weather_moscow"}],
            [{"text": "🌆 Санкт-Петербург", "callback_data": "weather_spb"}],
            [{"text": "🌇 Лондон", "callback_data": "weather_london"}],
            [{"text": "🏙️ Нью-Йорк", "callback_data": "weather_ny"}],
            [{"text": "🏝️ Токио", "callback_data": "weather_tokyo"}],
            [{"text": "🏜️ Дубай", "callback_data": "weather_dubai"}],
            [{"text": "🌆 Другой город", "callback_data": "weather_custom"}],
            [{"text": "⬅️ Назад в главное меню", "callback_data": "main_menu"}]
        ]
        
        keyboard = keyboard_manager.create_inline_keyboard(popular_cities)
        
        return {
            'text': "🌤️ *Погода*\n\n"
                   "Выберите город из списка или введите название вручную:\n"
                   "`/weather Название_города`\n"
                   "или\n"
                   "`погода Название города`",
            'keyboard': keyboard,
            'parse_mode': 'Markdown',
            'next_state': 'weather_menu'
        }
    
    async def _get_weather_for_city(self, city: str) -> Dict[str, Any]:
        """Получение и форматирование погоды для города"""
        
        # Получаем данные о погоде
        weather_data = await self.weather_service.get_weather_by_city(city)
        
        # Обрабатываем ошибки
        if weather_data is None:
            return {
                'text': "❌ *Ошибка получения данных о погоде*\n\n"
                       "Сервис временно недоступен. Попробуйте позже.",
                'keyboard': 'weather_menu',
                'parse_mode': 'Markdown'
            }
        
        if "error" in weather_data:
            error_msg = weather_data.get("message", "Неизвестная ошибка")
            
            if weather_data["error"] == "not_found":
                return {
                    'text': f"❓ *Город не найден*\n\n"
                           f"'{city}' не найден в базе данных.\n"
                           f"Проверьте название или попробуйте другой город.",
                    'keyboard': 'weather_menu',
                    'parse_mode': 'Markdown'
                }
            else:
                return {
                    'text': f"❌ *Ошибка*\n\n{error_msg}",
                    'keyboard': 'weather_menu',
                    'parse_mode': 'Markdown'
                }
        
        # Форматируем ответ с погодой
        return await self._format_weather_response(weather_data, city)
    
    async def _format_weather_response(self, weather_data: Dict[str, Any], city: str) -> Dict[str, Any]:
        """Форматирование ответа с погодой"""
        
        # Основные данные
        temp = weather_data["temperature"]["current"]
        feels_like = weather_data["temperature"]["feels_like"]
        temp_min = weather_data["temperature"]["min"]
        temp_max = weather_data["temperature"]["max"]
        temp_unit = weather_data["temperature"]["unit"]
        
        description = weather_data["weather_description"]
        weather_icon = weather_data["weather_icon"]
        
        humidity = weather_data["humidity"]
        pressure = weather_data["pressure"]
        
        wind_speed = weather_data["wind"]["speed"]
        wind_speed_unit = weather_data["wind"]["speed_unit"]
        wind_dir = weather_data["wind"]["direction"]
        
        clouds = weather_data["clouds"]
        visibility = weather_data["visibility"]
        
        sunrise = weather_data["sunrise"]
        sunset = weather_data["sunset"]
        
        # Создаем клавиатуру для дополнительных действий
        keyboard_manager = KeyboardManager()
        
        action_buttons = [
            [
                {"text": "📅 Прогноз на 5 дней", "callback_data": f"forecast_{city}"},
                {"text": "🔄 Обновить", "callback_data": f"weather_{city}"}
            ],
            [
                {"text": "⬅️ Назад в меню погоды", "callback_data": "weather_menu"},
                {"text": "🏠 Главное меню", "callback_data": "main_menu"}
            ]
        ]
        
        keyboard = keyboard_manager.create_inline_keyboard(action_buttons)
        
        # Формируем текст сообщения с HTML-форматированием
        response_text = f"<b>{weather_icon} Погода в {weather_data['location']}</b><br>"
        response_text += f"<b>⏰ {weather_data['timestamp']}</b><br><br>"
        
        response_text += f"<b>🌡️ Температура:</b> {temp}{temp_unit} (ощущается как {feels_like}{temp_unit})<br>"
        response_text += f"<b>📉 Мин:</b> {temp_min}{temp_unit} | <b>📈 Макс:</b> {temp_max}{temp_unit}<br><br>"
        
        response_text += f"<b>☁️ {description}</b><br>"
        response_text += f"<b>💧 Влажность:</b> {humidity}%<br>"
        response_text += f"<b>🌪️ Давление:</b> {pressure} гПа<br><br>"
        
        response_text += f"<b>💨 Ветер:</b> {wind_dir}, {wind_speed} {wind_speed_unit}<br>"
        
        if clouds > 0:
            response_text += f"<b>☁️ Облачность:</b> {clouds}%<br>"
        
        if visibility > 0:
            response_text += f"<b>👁️ Видимость:</b> {visibility:.1f} км<br>"
        
        if "rain" in weather_data:
            response_text += f"<b>☔ Дождь:</b> {weather_data['rain']}<br>"
        
        if "snow" in weather_data:
            response_text += f"<b>❄️ Снег:</b> {weather_data['snow']}<br>"
        
        response_text += f"<br><b>🌅 Восход:</b> {sunrise} | <b>🌇 Закат:</b> {sunset}"
        
        return {
            'text': response_text,
            'keyboard': keyboard,
            'parse_mode': 'HTML'
        }


class ForecastCommandHandler(CommandHandler):
    """Обработчик команд для получения прогноза погоды"""
    
    def __init__(self):
        super().__init__("forecast", "Получить прогноз погоды на 5 дней")
        self.weather_service = weather_service
    
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        """Проверяем, может ли хендлер обработать сообщение"""
        text = message.get('text', '').strip()
        
        # Проверяем команду /forecast
        if text.startswith('/forecast'):
            return True
        
        # Проверяем сообщения типа "прогноз Москва" или "forecast Moscow"
        text_lower = text.lower()
        forecast_patterns = [
            r'^прогноз\s+(.+)',
            r'^forecast\s+(.+)',
            r'^прогноз$',
            r'^forecast$'
        ]
        
        for pattern in forecast_patterns:
            if re.match(pattern, text_lower, re.IGNORECASE):
                return True
        
        return False
    
    async def execute_command(self, chat_id: int, user_id: int, args: List[str]) -> Dict[str, Any]:
        """Выполнение команды прогноза погоды"""
        
        # Проверяем, включен ли сервис погоды
        if not self.weather_service.enabled:
            return {
                'text': "⚠️ *Сервис погоды временно недоступен*\n\n"
                       "API ключ OpenWeather не настроен. Обратитесь к администратору.",
                'keyboard': 'main_menu',
                'parse_mode': 'Markdown'
            }
        
        # Получаем текст сообщения (для парсинга города)
        message_text = ' '.join(args) if args else ''
        
        # Если нет аргументов, показываем меню выбора города
        if not message_text:
            return await self._show_forecast_menu()
        
        # Пытаемся извлечь название города
        city = self._extract_city(message_text)
        
        if not city:
            return {
                'text': "❓ *Не удалось определить город*\n\n"
                       "Пожалуйста, укажите название города:\n"
                       "• `/forecast Москва`\n"
                       "• `прогноз Лондон`\n"
                       "• `/forecast New York`",
                'keyboard': 'simple_reply',
                'parse_mode': 'Markdown'
            }
        
        # Получаем прогноз для указанного города
        return await self._get_forecast_for_city(city)
    
    def _extract_city(self, text: str) -> Optional[str]:
        """Извлечение названия города из текста"""
        if not text:
            return None
        
        text = text.strip()
        
        # Удаляем команды и служебные слова
        patterns_to_remove = [
            r'^/forecast\s+',
            r'^прогноз\s+',
            r'^forecast\s+',
            r'^прогноз$',
            r'^forecast$'
        ]
        
        for pattern in patterns_to_remove:
            text = re.sub(pattern, '', text, flags=re.IGNORECASE)
        
        # Убираем лишние пробелы и возвращаем результат
        city = text.strip()
        
        # Если осталась пустая строка, возвращаем None
        if not city or city.lower() in ['прогноз', 'forecast']:
            return None
        
        return city
    
    async def _show_forecast_menu(self) -> Dict[str, Any]:
        """Показать меню выбора города для прогноза"""
        
        # Создаем inline клавиатуру с популярными городами
        keyboard_manager = KeyboardManager()
        
        popular_cities = [
            [{"text": "⛰️ Ханты-Мансийск", "callback_data": "forecast_khanty"}],
            [{"text": "🌆 Москва", "callback_data": "forecast_moscow"}],
            [{"text": "🌆 Санкт-Петербург", "callback_data": "forecast_spb"}],
            [{"text": "🌇 Лондон", "callback_data": "forecast_london"}],
            [{"text": "🏙️ Нью-Йорк", "callback_data": "forecast_ny"}],
            [{"text": "🏝️ Токио", "callback_data": "forecast_tokyo"}],
            [{"text": "🏜️ Дубай", "callback_data": "forecast_dubai"}],
            [{"text": "🌆 Другой город", "callback_data": "weather_custom"}],
            [{"text": "⬅️ Назад в главное меню", "callback_data": "main_menu"}]
        ]
        
        keyboard = keyboard_manager.create_inline_keyboard(popular_cities)
        
        return {
            'text': "📅 *Прогноз погоды*\n\n"
                   "Выберите город из списка или введите название вручную:\n"
                   "`/forecast Название_города`\n"
                   "или\n"
                   "`прогноз Название города`",
            'keyboard': keyboard,
            'parse_mode': 'Markdown',
            'next_state': 'forecast_menu'
        }
    
    async def _get_forecast_for_city(self, city: str) -> Dict[str, Any]:
        """Получение и форматирование прогноза для города"""
        
        # Получаем данные прогноза
        forecast_data = await self.weather_service.get_forecast(city, days=5)
        
        # Обрабатываем ошибки
        if forecast_data is None:
            return {
                'text': "❌ *Ошибка получения данных прогноза*\n\n"
                       "Сервис временно недоступен. Попробуйте позже.",
                'keyboard': 'weather_menu',
                'parse_mode': 'Markdown'
            }
        
        # Форматируем ответ с прогнозом
        return await self._format_forecast_response(forecast_data, city)
    
    async def _format_forecast_response(self, forecast_data: Dict[str, Any], city: str) -> Dict[str, Any]:
        """Форматирование ответа с прогнозом"""
        
        temp_unit = forecast_data["temp_unit"]
        
        # Создаем клавиатуру для дополнительных действий
        keyboard_manager = KeyboardManager()
        
        action_buttons = [
            [
                {"text": "🌤️ Текущая погода", "callback_data": f"weather_{city}"},
                {"text": "🔄 Обновить", "callback_data": f"forecast_{city}"}
            ],
            [
                {"text": "⬅️ Назад в меню прогноза", "callback_data": "weather_menu"},
                {"text": "🏠 Главное меню", "callback_data": "main_menu"}
            ]
        ]
        
        keyboard = keyboard_manager.create_inline_keyboard(action_buttons)
        
        # Формируем текст сообщения с HTML-форматированием
        response_text = f"<b>📅 Прогноз погоды на 5 дней</b><br>"
        response_text += f"<b>🏙️ {forecast_data['location']}</b><br><br>"
        
        # Краткий прогноз по дням
        for day in forecast_data['daily'][:5]:
            response_text += f"<b>{day['day']}, {day['date']}</b> {day['weather_icon']} "
            response_text += f"{day['temp_min']}{temp_unit}..{day['temp_max']}{temp_unit}<br>"
        
        response_text += "<br>"
        
        # Подробный прогноз на сегодня (первые 3 записи)
        if forecast_data['forecasts']:
            response_text += "<b>Подробно на сегодня:</b><br>"
            for item in forecast_data['forecasts'][:3]:
                response_text += f"{item['time']} - {item['weather_icon']} {item['temp']}{temp_unit} "
                response_text += f"({item['weather_description']})<br>"
        
        return {
            'text': response_text,
            'keyboard': keyboard,
            'parse_mode': 'HTML'
        }


class WeatherCallbackHandler:
    """Обработчик callback данных для погоды"""
    
    def __init__(self, weather_handler: WeatherCommandHandler, forecast_handler: ForecastCommandHandler):
        self.weather_handler = weather_handler
        self.forecast_handler = forecast_handler
    
    async def handle_callback(self, callback_data: str, chat_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        """Обработка callback данных для погоды"""
        
        logger.info(f"Weather callback handler processing: {callback_data}")
        
        if callback_data == "weather_menu":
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
        
        return None