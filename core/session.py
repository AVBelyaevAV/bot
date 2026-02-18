import uuid
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Optional, Any
from loguru import logger


class SessionManager:
    """Управление сессиями пользователей"""
    
    def __init__(self):
        self.sessions: Dict[str, Dict] = {}  # session_id -> session_data
        self.user_sessions: Dict[int, list] = {}  # user_id -> [session_ids]
    
    def create_session(self, user_id: int, user_data: Dict[str, Any], 
                      user_agent: str = "", ip_address: str = "") -> str:
        """Создание новой сессии"""
        session_id = str(uuid.uuid4())
        
        session_data = {
            'user_id': user_id,
            'user_data': user_data,
            'user_agent': user_agent,
            'ip_address': ip_address,
            'created_at': datetime.utcnow(),
            'last_activity': datetime.utcnow(),
            'expires_at': datetime.utcnow() + timedelta(days=7)
        }
        
        self.sessions[session_id] = session_data
        
        # Связываем сессию с пользователем
        if user_id not in self.user_sessions:
            self.user_sessions[user_id] = []
        
        self.user_sessions[user_id].append(session_id)
        
        logger.debug(f"Создана сессия {session_id} для пользователя {user_id}")
        return session_id
    
    def validate_session(self, session_id: str) -> Optional[Dict]:
        """Валидация сессии"""
        if session_id not in self.sessions:
            return None
        
        session = self.sessions[session_id]
        
        # Проверка истечения срока
        if datetime.utcnow() > session['expires_at']:
            self.destroy_session(session_id)
            return None
        
        # Обновляем время последней активности
        session['last_activity'] = datetime.utcnow()
        
        return session
    
    def destroy_session(self, session_id: str):
        """Уничтожение сессии"""
        if session_id in self.sessions:
            user_id = self.sessions[session_id]['user_id']
            
            # Удаляем из списка сессий пользователя
            if user_id in self.user_sessions and session_id in self.user_sessions[user_id]:
                self.user_sessions[user_id].remove(session_id)
                
                # Если у пользователя больше нет сессий
                if not self.user_sessions[user_id]:
                    del self.user_sessions[user_id]
            
            # Удаляем сессию
            del self.sessions[session_id]
            
            logger.debug(f"Сессия {session_id} уничтожена")
    
    def destroy_user_sessions(self, user_id: int):
        """Уничтожение всех сессий пользователя"""
        if user_id in self.user_sessions:
            for session_id in self.user_sessions[user_id][:]:  # Копия списка
                self.destroy_session(session_id)
            
            logger.debug(f"Все сессии пользователя {user_id} уничтожены")
    
    def get_user_sessions(self, user_id: int) -> list:
        """Получение всех сессий пользователя"""
        return self.user_sessions.get(user_id, [])
    
    def cleanup_expired_sessions(self):
        """Очистка просроченных сессий"""
        expired_sessions = []
        
        for session_id, session in self.sessions.items():
            if datetime.utcnow() > session['expires_at']:
                expired_sessions.append(session_id)
        
        for session_id in expired_sessions:
            self.destroy_session(session_id)
        
        if expired_sessions:
            logger.info(f"Очищено {len(expired_sessions)} просроченных сессий")
    
    def get_active_sessions_count(self) -> int:
        """Количество активных сессий"""
        return len(self.sessions)