# C:\Margelet\services\weather_service.py

import aiohttp
import asyncio
import os
from typing import Dict, Any, Optional, List
from datetime import datetime
from loguru import logger
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()


class WeatherService:
    """Сервис для получения данных о погоде через OpenWeather API"""
    
    BASE_URL = "https://api.openweathermap.org/data/2.5"
    
    def __init__(self):
        # Загружаем API ключ из переменных окружения
        self.api_key = os.getenv("OPENWEATHER_API_KEY", "")
        self.enabled = bool(self.api_key) and self.api_key != "your_api_key_here"
        
        if self.enabled:
            logger.info(f"✅ Weather service initialized with OpenWeather API (key: {self.api_key[:5]}...)")
        else:
            logger.warning("⚠️ Weather service disabled - no valid API key provided")
            logger.warning("   To enable weather, add OPENWEATHER_API_KEY to .env file")
    
    async def get_weather_by_city(self, city: str, units: str = "metric") -> Optional[Dict[str, Any]]:
        """
        Получение погоды по названию города
        
        Args:
            city: Название города
            units: Единицы измерения (metric - °C, imperial - °F, standard - K)
            
        Returns:
            Словарь с данными о погоде или None при ошибке
        """
        if not self.enabled:
            return {"error": "disabled", "message": "Сервис погоды отключен"}
        
        url = f"{self.BASE_URL}/weather"
        params = {
            "q": city,
            "appid": self.api_key,
            "units": units,
            "lang": "ru"
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=10) as response:
                    if response.status == 200:
                        data = await response.json()
                        return self._format_weather_data(data, units)
                    elif response.status == 404:
                        logger.warning(f"City not found: {city}")
                        return {"error": "not_found", "message": f"Город '{city}' не найден"}
                    elif response.status == 401:
                        logger.error("Invalid API key")
                        return {"error": "auth_error", "message": "Ошибка авторизации API"}
                    else:
                        error_data = await response.text()
                        logger.error(f"OpenWeather API error: {response.status} - {error_data}")
                        return {"error": "api_error", "message": f"Ошибка API: {response.status}"}
        except asyncio.TimeoutError:
            logger.error(f"Timeout while fetching weather for {city}")
            return {"error": "timeout", "message": "Превышено время ожидания ответа"}
        except Exception as e:
            logger.error(f"Error fetching weather: {e}")
            return {"error": "unknown", "message": str(e)}
    
    async def get_weather_by_coords(self, lat: float, lon: float, units: str = "metric") -> Optional[Dict[str, Any]]:
        """
        Получение погоды по координатам
        """
        if not self.enabled:
            return None
        
        url = f"{self.BASE_URL}/weather"
        params = {
            "lat": lat,
            "lon": lon,
            "appid": self.api_key,
            "units": units,
            "lang": "ru"
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=10) as response:
                    if response.status == 200:
                        data = await response.json()
                        return self._format_weather_data(data, units)
                    else:
                        logger.error(f"OpenWeather API error: {response.status}")
                        return None
        except Exception as e:
            logger.error(f"Error fetching weather by coords: {e}")
            return None
    
    async def get_forecast(self, city: str, days: int = 5, units: str = "metric") -> Optional[Dict[str, Any]]:
        """
        Получение прогноза погоды на несколько дней
        """
        if not self.enabled:
            return None
        
        url = f"{self.BASE_URL}/forecast"
        params = {
            "q": city,
            "appid": self.api_key,
            "units": units,
            "lang": "ru",
            "cnt": days * 8  # 8 записей в день (каждые 3 часа)
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=10) as response:
                    if response.status == 200:
                        data = await response.json()
                        return self._format_forecast_data(data, units, days)
                    else:
                        logger.error(f"OpenWeather API error: {response.status}")
                        return None
        except Exception as e:
            logger.error(f"Error fetching forecast: {e}")
            return None
    
    def _format_weather_data(self, data: Dict, units: str) -> Dict[str, Any]:
        """Форматирование данных о текущей погоде"""
        # Определяем единицы измерения
        temp_unit = "°C" if units == "metric" else "°F" if units == "imperial" else "K"
        speed_unit = "м/с" if units == "metric" else "миль/ч"
        
        # Основные данные
        weather = data["weather"][0]
        main = data["main"]
        wind = data["wind"]
        sys = data.get("sys", {})
        
        # Иконка погоды (эмодзи)
        weather_icon = self._get_weather_emoji(weather["id"])
        
        # Восход и закат
        sunrise = datetime.fromtimestamp(sys.get("sunrise", 0)).strftime("%H:%M") if sys.get("sunrise") else "—"
        sunset = datetime.fromtimestamp(sys.get("sunset", 0)).strftime("%H:%M") if sys.get("sunset") else "—"
        
        # Страна
        country = sys.get("country", "")
        city = data.get("name", "")
        
        result = {
            "location": f"{city}, {country}" if country else city,
            "city": city,
            "country": country,
            "weather_main": weather["main"],
            "weather_description": weather["description"].capitalize(),
            "weather_icon": weather_icon,
            "weather_id": weather["id"],
            "temperature": {
                "current": round(main["temp"]),
                "feels_like": round(main["feels_like"]),
                "min": round(main["temp_min"]),
                "max": round(main["temp_max"]),
                "unit": temp_unit
            },
            "humidity": main["humidity"],
            "pressure": main["pressure"],
            "wind": {
                "speed": wind["speed"],
                "speed_unit": speed_unit,
                "gust": wind.get("gust"),
                "direction": self._get_wind_direction(wind.get("deg", 0))
            },
            "clouds": data.get("clouds", {}).get("all", 0),
            "visibility": data.get("visibility", 0) / 1000,  # в км
            "sunrise": sunrise,
            "sunset": sunset,
            "timezone": data.get("timezone", 0),
            "timestamp": datetime.now().strftime("%H:%M")
        }
        
        # Добавляем дождь/снег если есть
        if "rain" in data:
            rain = data["rain"].get("1h", 0)
            if rain > 0:
                result["rain"] = f"{rain} мм"
        
        if "snow" in data:
            snow = data["snow"].get("1h", 0)
            if snow > 0:
                result["snow"] = f"{snow} мм"
        
        return result
    
    def _format_forecast_data(self, data: Dict, units: str, days: int) -> Dict[str, Any]:
        """Форматирование данных прогноза"""
        temp_unit = "°C" if units == "metric" else "°F" if units == "imperial" else "K"
        
        city = data["city"]["name"]
        country = data["city"].get("country", "")
        
        forecasts = []
        current_date = None
        daily_forecast = {}
        
        for item in data["list"]:
            dt = datetime.fromtimestamp(item["dt"])
            date_str = dt.strftime("%Y-%m-%d")
            time_str = dt.strftime("%H:%M")
            
            weather = item["weather"][0]
            
            forecast_item = {
                "datetime": dt,
                "date": dt.strftime("%d.%m"),
                "day": self._get_weekday_ru(dt.weekday()),
                "time": time_str,
                "temp": round(item["main"]["temp"]),
                "feels_like": round(item["main"]["feels_like"]),
                "temp_min": round(item["main"]["temp_min"]),
                "temp_max": round(item["main"]["temp_max"]),
                "weather_main": weather["main"],
                "weather_description": weather["description"].capitalize(),
                "weather_icon": self._get_weather_emoji(weather["id"]),
                "weather_id": weather["id"],
                "humidity": item["main"]["humidity"],
                "wind_speed": item["wind"]["speed"],
                "clouds": item["clouds"]["all"],
                "pop": round(item.get("pop", 0) * 100)  # вероятность осадков в %
            }
            
            forecasts.append(forecast_item)
            
            # Группируем по дням для краткого прогноза
            if date_str not in daily_forecast:
                daily_forecast[date_str] = {
                    "date": dt.strftime("%d.%m"),
                    "day": self._get_weekday_ru(dt.weekday()),
                    "temp_min": forecast_item["temp_min"],
                    "temp_max": forecast_item["temp_max"],
                    "weather_icon": forecast_item["weather_icon"],
                    "weather_main": forecast_item["weather_main"],
                    "weather_id": forecast_item["weather_id"]
                }
            else:
                daily_forecast[date_str]["temp_min"] = min(daily_forecast[date_str]["temp_min"], forecast_item["temp_min"])
                daily_forecast[date_str]["temp_max"] = max(daily_forecast[date_str]["temp_max"], forecast_item["temp_max"])
        
        return {
            "location": f"{city}, {country}" if country else city,
            "city": city,
            "country": country,
            "forecasts": forecasts[:days * 8],  # Ограничиваем количество
            "daily": list(daily_forecast.values())[:days],
            "temp_unit": temp_unit
        }
    
    def _get_weather_emoji(self, weather_id: int) -> str:
        """Получение эмодзи по коду погоды OpenWeather"""
        if 200 <= weather_id < 300:  # Гроза
            return "⛈️"
        elif 300 <= weather_id < 400:  # Морось
            return "🌧️"
        elif 500 <= weather_id < 600:  # Дождь
            return "☔"
        elif 600 <= weather_id < 700:  # Снег
            return "❄️"
        elif 700 <= weather_id < 800:  # Туман, дымка
            return "🌫️"
        elif weather_id == 800:  # Ясно
            return "☀️"
        elif 801 <= weather_id < 900:  # Облачно
            return "☁️"
        else:
            return "🌡️"
    
    def _get_wind_direction(self, degrees: int) -> str:
        """Получение направления ветра"""
        directions = ["⬆️ Северный", "↗️ Северо-восточный", "➡️ Восточный", "↘️ Юго-восточный",
                     "⬇️ Южный", "↙️ Юго-западный", "⬅️ Западный", "↖️ Северо-западный"]
        index = round(degrees / 45) % 8
        return directions[index]
    
    def _get_weekday_ru(self, weekday: int) -> str:
        """Получение названия дня недели на русском"""
        weekdays = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
        return weekdays[weekday]


# Глобальный экземпляр сервиса погоды
weather_service = WeatherService()