from typing import List, Dict, Any, Optional
from enum import Enum


class KeyboardType(Enum):
    INLINE = "inline"
    REPLY = "reply"


class Button:
    """Кнопка клавиатуры"""
    
    def __init__(self, text: str, callback_data: Optional[str] = None,
                 url: Optional[str] = None, web_app: Optional[Dict] = None):
        self.text = text
        self.callback_data = callback_data
        self.url = url
        self.web_app = web_app
    
    def to_dict(self) -> Dict[str, Any]:
        """Преобразование в словарь"""
        result = {'text': self.text}
        
        if self.callback_data:
            result['callback_data'] = self.callback_data
        if self.url:
            result['url'] = self.url
        if self.web_app:
            result['web_app'] = self.web_app
        
        return result


class Keyboard:
    """Клавиатура"""
    
    def __init__(self, buttons: List[List[Button]], 
                 keyboard_type: KeyboardType = KeyboardType.INLINE,
                 resize_keyboard: bool = True,
                 one_time_keyboard: bool = False,
                 selective: bool = False):
        self.buttons = buttons
        self.keyboard_type = keyboard_type
        self.resize_keyboard = resize_keyboard
        self.one_time_keyboard = one_time_keyboard
        self.selective = selective
    
    def to_dict(self) -> Dict[str, Any]:
        """Преобразование в словарь для API"""
        keyboard_array = []
        
        for row in self.buttons:
            row_array = []
            for button in row:
                row_array.append(button.to_dict())
            keyboard_array.append(row_array)
        
        if self.keyboard_type == KeyboardType.INLINE:
            return {'inline_keyboard': keyboard_array}
        else:
            return {
                'keyboard': keyboard_array,
                'resize_keyboard': self.resize_keyboard,
                'one_time_keyboard': self.one_time_keyboard,
                'selective': self.selective
            }


class KeyboardManager:
    """Менеджер клавиатур"""
    
    def __init__(self):
        self.templates: Dict[str, Keyboard] = {}
        self._create_default_templates()
    
    def _create_default_templates(self):
        """Создание шаблонов клавиатур по умолчанию"""
        
        # Главное меню
        main_menu = Keyboard(
            buttons=[
                [Button("📊 Статистика", callback_data="stats")],
                [Button("⚙️ Настройки", callback_data="settings")],
                [Button("📞 Поддержка", callback_data="support"),
                 Button("🆘 Помощь", callback_data="help")]
            ],
            keyboard_type=KeyboardType.REPLY,
            resize_keyboard=True
        )
        self.register_template("main_menu", main_menu)
        
        # Inline меню настроек
        settings_menu = Keyboard(
            buttons=[
                [Button("🔔 Уведомления", callback_data="notifications"),
                 Button("🔒 Безопасность", callback_data="security")],
                [Button("🌍 Язык", callback_data="language"),
                 Button("🎨 Тема", callback_data="theme")],
                [Button("⬅️ Назад", callback_data="main_menu")]
            ],
            keyboard_type=KeyboardType.INLINE
        )
        self.register_template("settings_menu", settings_menu)
        
        # Клавиатура помощи
        help_menu = Keyboard(
            buttons=[
                [Button("📚 Команды", callback_data="commands"),
                 Button("❓ FAQ", callback_data="faq")],
                [Button("📞 Связаться", callback_data="contact"),
                 Button("🐛 Отчет об ошибке", callback_data="bug_report")],
                [Button("⬅️ На главную", callback_data="main_menu")]
            ],
            keyboard_type=KeyboardType.INLINE
        )
        self.register_template("help_menu", help_menu)
        
        # Простая reply клавиатура
        simple_reply = Keyboard(
            buttons=[
                [Button("Да"), Button("Нет")],
                [Button("Отмена")]
            ],
            keyboard_type=KeyboardType.REPLY,
            resize_keyboard=True
        )
        self.register_template("simple_reply", simple_reply)
        
        # Клавиатура подтверждения
        confirm_keyboard = Keyboard(
            buttons=[
                [Button("✅ Подтвердить", callback_data="confirm"),
                 Button("❌ Отмена", callback_data="cancel")]
            ],
            keyboard_type=KeyboardType.INLINE
        )
        self.register_template("confirm", confirm_keyboard)
    
    def register_template(self, name: str, keyboard: Keyboard):
        """Регистрация шаблона клавиатуры"""
        self.templates[name] = keyboard
    
    def get_template(self, name: str) -> Optional[Dict[str, Any]]:
        """Получение шаблона клавиатуры"""
        keyboard = self.templates.get(name)
        if keyboard:
            return keyboard.to_dict()
        return None
    
    def create_inline_keyboard(self, buttons: List[List[Dict]]) -> Dict[str, Any]:
        """Создание inline клавиатуры из данных"""
        keyboard_buttons = []
        
        for row in buttons:
            row_buttons = []
            for btn in row:
                button = Button(
                    text=btn.get('text', 'Button'),
                    callback_data=btn.get('callback_data'),
                    url=btn.get('url'),
                    web_app=btn.get('web_app')
                )
                row_buttons.append(button)
            keyboard_buttons.append(row_buttons)
        
        keyboard = Keyboard(
            buttons=keyboard_buttons,
            keyboard_type=KeyboardType.INLINE
        )
        
        return keyboard.to_dict()
    
    def create_reply_keyboard(self, buttons: List[List[Dict]], 
                             resize_keyboard: bool = True,
                             one_time_keyboard: bool = False) -> Dict[str, Any]:
        """Создание reply клавиатуры из данных"""
        keyboard_buttons = []
        
        for row in buttons:
            row_buttons = []
            for btn in row:
                button = Button(text=btn.get('text', 'Button'))
                row_buttons.append(button)
            keyboard_buttons.append(row_buttons)
        
        keyboard = Keyboard(
            buttons=keyboard_buttons,
            keyboard_type=KeyboardType.REPLY,
            resize_keyboard=resize_keyboard,
            one_time_keyboard=one_time_keyboard
        )
        
        return keyboard.to_dict()
    
    def remove_reply_keyboard(self) -> Dict[str, Any]:
        """Удаление reply клавиатуры"""
        return {
            'remove_keyboard': True,
            'selective': False
        }