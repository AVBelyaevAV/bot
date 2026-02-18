#!/usr/bin/env python3
"""
Margelet - Telegram-like Bot Web Interface
Главный файл приложения
"""

import asyncio
import signal
import sys
from contextlib import asynccontextmanager
from loguru import logger

from web.app_config import settings
from core.bot_core import MargeletCore
from core.storage import StorageManager
from web.server import MargeletWebServer
from web.auth import init_auth_manager

# Импорт хендлеров команд
from handlers.command_handler import (
    StartCommandHandler,
    HelpCommandHandler,
    MenuCommandHandler,
    SettingsCommandHandler,
    StatsCommandHandler
)

# Импорт хендлеров сообщений
from handlers.message_handler import (
    GreetingHandler,
    ThanksHandler,
    DefaultMessageHandler
)

# Импорт хендлеров погоды
from handlers.weather_handler import (
    WeatherCommandHandler,
    ForecastCommandHandler,
    WeatherCallbackHandler
)

# Импорт сервиса погоды
from services.weather_service import weather_service


@asynccontextmanager
async def lifespan():
    """Управление жизненным циклом приложения"""
    logger.info("🚀 Запуск Margelet...")
    
    # Проверка наличия API ключа для погоды
    if weather_service.enabled:
        logger.info("✅ Weather service initialized with OpenWeather API")
    else:
        logger.warning("⚠️ Weather service disabled - no API key provided")
        logger.warning("   To enable weather, add OPENWEATHER_API_KEY to .env file")
    
    # Инициализация
    bot = MargeletCore({
        'database_url': settings.DATABASE_URL,
        'app_name': settings.APP_NAME
    })
    
    # Инициализация базы данных
    storage = StorageManager(settings.DATABASE_URL)
    await storage.initialize()
    
    # Инициализация аутентификации
    auth_manager = init_auth_manager(storage)
    
    # Регистрация хендлеров
    await register_handlers(bot)
    
    # Инициализация ядра бота
    await bot.initialize()
    
    # Создание веб-сервера
    web_server = MargeletWebServer(bot)
    
    # Сохранение ссылок для использования
    yield {
        'bot': bot,
        'storage': storage,
        'web_server': web_server
    }
    
    # Завершение работы
    logger.info("🛑 Остановка Margelet...")
    await bot.cleanup()


async def register_handlers(bot: MargeletCore):
    """Регистрация хендлеров"""
    
    # Создаем экземпляры хендлеров
    start_handler = StartCommandHandler()
    help_handler = HelpCommandHandler()
    menu_handler = MenuCommandHandler()
    settings_handler = SettingsCommandHandler()
    stats_handler = StatsCommandHandler()
    
    # Создаем хендлеры погоды
    weather_handler = WeatherCommandHandler()
    forecast_handler = ForecastCommandHandler()
    
    # Сохраняем хендлеры в боте для использования в callback
    bot.weather_handler = weather_handler
    bot.forecast_handler = forecast_handler
    bot.weather_callback_handler = WeatherCallbackHandler(weather_handler, forecast_handler)
    
    # Регистрация команд (веб-интерфейс)
    bot.register_command(
        command='/start',
        handler=bot._handle_start,
        description='Начало работы с ботом',
        admin_only=False
    )
    
    bot.register_command(
        command='/help',
        handler=bot._handle_help,
        description='Справка по командам',
        admin_only=False
    )
    
    bot.register_command(
        command='/menu',
        handler=bot._handle_menu,
        description='Главное меню',
        admin_only=False
    )
    
    bot.register_command(
        command='/settings',
        handler=bot._handle_settings,
        description='Настройки бота',
        admin_only=False
    )
    
    bot.register_command(
        command='/stats',
        handler=bot._handle_stats,
        description='Статистика бота',
        admin_only=True
    )
    
    # Регистрация команд погоды
    bot.register_command(
        command='/weather',
        handler=bot._handle_weather,
        description='🌤️ Получить информацию о погоде',
        admin_only=False
    )
    
    bot.register_command(
        command='/forecast',
        handler=bot._handle_forecast,
        description='📅 Прогноз погоды на 5 дней',
        admin_only=False
    )
    
    # Регистрация обработчиков сообщений
    bot.register_handler(GreetingHandler())
    bot.register_handler(ThanksHandler())
    
    # Регистрация обработчиков состояний
    # (будут добавлены позже при необходимости)
    
    # Default handler всегда последний (низкий приоритет)
    bot.register_handler(DefaultMessageHandler())
    
    # Выводим информацию о зарегистрированных командах
    commands_info = []
    for cmd, data in bot.command_handlers.items():
        admin_only = "👑" if data.get('admin_only') else ""
        commands_info.append(f"  {cmd} {admin_only} - {data.get('description', '')}")
    
    logger.info(f"✅ Зарегистрировано {len(bot.command_handlers)} команд:")
    for cmd_info in commands_info:
        logger.debug(cmd_info)
    
    # Информация о статусе погоды
    if weather_service.enabled:
        logger.info("✅ Weather commands registered successfully")
    else:
        logger.warning("⚠️ Weather commands registered but service is disabled")
        logger.warning("   Add OPENWEATHER_API_KEY to .env to enable weather functionality")


async def main():
    """Основная функция приложения"""
    # Настройка логирования
    logger.remove()
    logger.add(
        sys.stdout,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        level="DEBUG" if settings.DEBUG else "INFO"
    )
    logger.add(
        "logs/margelet.log",
        rotation="500 MB",
        retention="10 days",
        level="INFO"
    )
    
    # Вывод информации о запуске
    logger.info("=" * 60)
    logger.info(f"📱 {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"🌐 http://{settings.HOST}:{settings.PORT}")
    logger.info(f"📊 Debug mode: {settings.DEBUG}")
    logger.info("=" * 60)
    
    async with lifespan() as context:
        bot = context['bot']
        web_server = context['web_server']
        
        # Запуск веб-сервера
        await web_server.run()


def handle_shutdown(signum, frame):
    """Обработка сигналов завершения"""
    logger.info(f"Получен сигнал {signum}, завершение работы...")
    sys.exit(0)


if __name__ == "__main__":
    # Обработка сигналов
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)
    
    # Запуск приложения
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Приложение остановлено пользователем")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)