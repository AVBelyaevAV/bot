from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, 
    DateTime, ForeignKey, JSON, BigInteger
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()

class User(Base):
    """Пользователь системы"""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=True)
    full_name = Column(String(255), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Связи
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    messages = relationship("Message", back_populates="user", cascade="all, delete-orphan")

class Session(Base):
    """Сессия пользователя"""
    __tablename__ = "sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    session_token = Column(String(255), unique=True, index=True, nullable=False)
    user_agent = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_activity = Column(DateTime, default=datetime.utcnow)
    
    # Связи
    user = relationship("User", back_populates="sessions")

class BotUser(Base):
    """Пользователь бота (чата)"""
    __tablename__ = "bot_users"
    
    id = Column(BigInteger, primary_key=True)  # Telegram-like ID
    username = Column(String(100), nullable=True)
    first_name = Column(String(255), nullable=True)
    last_name = Column(String(255), nullable=True)
    language_code = Column(String(10), default="ru")
    is_bot = Column(Boolean, default=False)
    state = Column(String(100), default="start")
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_activity = Column(DateTime, default=datetime.utcnow)
    
    # Связи
    messages = relationship("Message", back_populates="bot_user", cascade="all, delete-orphan")
    chat_members = relationship("ChatMember", back_populates="bot_user")

class Chat(Base):
    """Чат/беседа"""
    __tablename__ = "chats"
    
    id = Column(BigInteger, primary_key=True)
    type = Column(String(50), default="private")  # private, group, channel
    title = Column(String(255), nullable=True)
    username = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Связи
    messages = relationship("Message", back_populates="chat", cascade="all, delete-orphan")
    members = relationship("ChatMember", back_populates="chat", cascade="all, delete-orphan")

class ChatMember(Base):
    """Участник чата"""
    __tablename__ = "chat_members"
    
    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(BigInteger, ForeignKey("chats.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("bot_users.id"), nullable=False)
    role = Column(String(50), default="member")  # creator, administrator, member
    status = Column(String(50), default="member")  # creator, administrator, member, left, kicked
    extra_data = Column(JSON, default={})
    joined_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Связи
    chat = relationship("Chat", back_populates="members")
    bot_user = relationship("BotUser", back_populates="chat_members")

class Message(Base):
    """Сообщение"""
    __tablename__ = "messages"
    
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(BigInteger, nullable=False)  # Original message ID
    chat_id = Column(BigInteger, ForeignKey("chats.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("bot_users.id"), nullable=True)
    from_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # Если отправлено через веб
    
    text = Column(Text, nullable=True)
    message_type = Column(String(50), default="text")  # text, command, photo, document, etc.
    media_path = Column(String(500), nullable=True)
    reply_markup = Column(JSON, nullable=True)  # Keyboard data
    extra_data = Column(JSON, default={})
    
    is_outgoing = Column(Boolean, default=False)
    is_delivered = Column(Boolean, default=True)
    is_read = Column(Boolean, default=False)
    
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Связи
    chat = relationship("Chat", back_populates="messages")
    bot_user = relationship("BotUser", back_populates="messages")
    user = relationship("User", back_populates="messages")

class KeyboardTemplate(Base):
    """Шаблон клавиатуры"""
    __tablename__ = "keyboard_templates"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    template_type = Column(String(50), default="inline")  # inline, reply
    buttons = Column(JSON, nullable=False)  # [[{text, callback_data, url}]]
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class BotCommand(Base):
    """Команда бота"""
    __tablename__ = "bot_commands"
    
    id = Column(Integer, primary_key=True, index=True)
    command = Column(String(100), nullable=False)  # /start, /help
    description = Column(String(255), nullable=False)
    handler_function = Column(String(255), nullable=False)  # function name to call
    is_active = Column(Boolean, default=True)
    admin_only = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)