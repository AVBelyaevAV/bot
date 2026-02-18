from typing import Dict, Any
import random
from handlers.base_handler import MessageHandler, StateHandler


class GreetingHandler(MessageHandler):
    """Обработчик приветственных сообщений"""
    
    def __init__(self):
        super().__init__()
    
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        text = message.get('text', '').lower()
        greetings = [
            'привет', 'здравствуй', 'hello', 'hi', 'хай',
            'добрый день', 'доброе утро', 'добрый вечер',
            'start', 'начать'
        ]
        
        return any(greeting in text for greeting in greetings)
    
    async def process_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        responses = [
            "Привет! Рад вас видеть! 😊",
            "Здравствуйте! Как ваши дела?",
            "Приветствую! Чем могу помочь?",
            "Привет! Готов к работе! 🚀"
        ]
        
        return {
            'text': random.choice(responses),
            'keyboard': 'main_menu'
        }


class ThanksHandler(MessageHandler):
    """Обработчик благодарностей"""
    
    def __init__(self):
        super().__init__()
    
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        text = message.get('text', '').lower()
        thanks_words = [
            'спасибо', 'благодарю', 'thanks', 'thank you',
            'мерси', 'пасиб', 'от души'
        ]
        
        return any(word in text for word in thanks_words)
    
    async def process_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        responses = [
            "Пожалуйста! Всегда рад помочь! 😊",
            "Не за что! Обращайтесь!",
            "Рад был помочь! 👍",
            "Спасибо вам за обращение! 🙏"
        ]
        
        return {
            'text': random.choice(responses)
        }


class NameRequestHandler(StateHandler):
    """Обработчик запроса имени (состояние waiting_for_name)"""
    
    def __init__(self):
        super().__init__("waiting_for_name", "Запрос имени пользователя")
    
    async def handle_state(self, message: Dict[str, Any]) -> Dict[str, Any]:
        name = message.get('text', '').strip()
        
        if len(name) < 2:
            return {
                'text': "Пожалуйста, введите ваше имя (минимум 2 символа):",
                'next_state': 'waiting_for_name'
            }
        
        return {
            'text': f"Очень приятно, {name}! 😊 Теперь я знаю, как к вам обращаться.",
            'keyboard': 'main_menu',
            'next_state': 'main_menu',
            'user_data': {'name': name}
        }


class EmailRequestHandler(StateHandler):
    """Обработчик запроса email (состояние waiting_for_email)"""
    
    def __init__(self):
        super().__init__("waiting_for_email", "Запрос email пользователя")
    
    async def handle_state(self, message: Dict[str, Any]) -> Dict[str, Any]:
        email = message.get('text', '').strip().lower()
        
        # Простая валидация email
        if '@' not in email or '.' not in email:
            return {
                'text': "Пожалуйста, введите корректный email адрес:",
                'next_state': 'waiting_for_email'
            }
        
        return {
            'text': f"Email {email} сохранен. Спасибо!",
            'keyboard': 'main_menu',
            'next_state': 'main_menu',
            'user_data': {'email': email}
        }


class DefaultMessageHandler(MessageHandler):
    """Обработчик сообщений по умолчанию"""
    
    def __init__(self):
        super().__init__()
        self.priority = 100  # Низкий приоритет
    
    async def can_handle(self, message: Dict[str, Any]) -> bool:
        # Этот хендлер обрабатывает все сообщения
        return message.get('message_type') == 'text'
    
    async def process_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        text = message.get('text', '')
        
        # Интеллектуальные ответы
        responses = {
            'как дела': ["Отлично! А у вас?", "Прекрасно! Спасибо что спросили! 😊"],
            'что делаешь': ["Общаюсь с вами! 😊", "Помогаю пользователям!"],
            'кто ты': ["Я Margelet - бот с веб-интерфейсом!", "Ваш виртуальный помощник!"],
            'помощь': ["Используйте /help для списка команд!", "Чем именно могу помочь?"],
            'меню': ["Используйте /menu для главного меню!", "Открываю меню..."],
        }
        
        text_lower = text.lower()
        for key, response_list in responses.items():
            if key in text_lower:
                return {
                    'text': random.choice(response_list),
                    'keyboard': 'main_menu'
                }
        
        # Дефолтные ответы
        default_responses = [
            "Понял вас! 😊",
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