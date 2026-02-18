from typing import Type, TypeVar, Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.future import select
from sqlalchemy import or_, and_
from loguru import logger

from database.models import Base

T = TypeVar('T', bound=Base)


class StorageManager:
    """Управление базой данных"""
    
    def __init__(self, database_url: str):
        self.database_url = database_url
        self.engine = None
        self.async_session_maker = None
    
    async def initialize(self):
        """Инициализация базы данных"""
        try:
            # Создаем движок
            self.engine = create_async_engine(
                self.database_url,
                echo=False,
                future=True
            )
            
            # Создаем фабрику сессий
            self.async_session_maker = async_sessionmaker(
                self.engine,
                class_=AsyncSession,
                expire_on_commit=False
            )
            
            # Создаем таблицы
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            
            logger.info(f"База данных инициализирована: {self.database_url}")
            
        except Exception as e:
            logger.error(f"Ошибка инициализации базы данных: {e}")
            raise
    
    def session(self):
        """Контекстный менеджер для сессии"""
        return DatabaseSession(self.async_session_maker)
    
    async def close(self):
        """Закрытие соединения с базой данных"""
        if self.engine:
            await self.engine.dispose()
            logger.info("Соединение с базой данных закрыто")


class DatabaseSession:
    """Контекстный менеджер для работы с базой данных"""
    
    def __init__(self, session_maker):
        self.session_maker = session_maker
        self.session: Optional[AsyncSession] = None
    
    async def __aenter__(self):
        self.session = self.session_maker()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            if exc_type:
                await self.session.rollback()
            else:
                await self.session.commit()
            await self.session.close()
    
    async def add(self, obj: Base):
        """Добавление объекта"""
        self.session.add(obj)
        await self.session.flush()
        return obj
    
    async def get_one(self, model: Type[T], filters: Optional[Dict] = None) -> Optional[T]:
        """Получение одного объекта"""
        query = select(model)
        
        if filters:
            query = self._apply_filters(query, model, filters)
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def get_all(self, model: Type[T], filters: Optional[Dict] = None,
                     order_by: Optional[str] = None, limit: Optional[int] = None,
                     offset: Optional[int] = None, descending: bool = False) -> List[T]:
        """Получение всех объектов"""
        query = select(model)
        
        if filters:
            query = self._apply_filters(query, model, filters)
        
        if order_by:
            column = getattr(model, order_by)
            if descending:
                query = query.order_by(column.desc())
            else:
                query = query.order_by(column)
        
        if limit:
            query = query.limit(limit)
        
        if offset:
            query = query.offset(offset)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def count(self, model: Type[T], filters: Optional[Dict] = None) -> int:
        """Подсчет количества объектов"""
        query = select(model)
        
        if filters:
            query = self._apply_filters(query, model, filters)
        
        result = await self.session.execute(query)
        return len(result.scalars().all())
    
    async def update(self, model: Type[T], filters: Dict, data: Dict) -> int:
        """Обновление объектов"""
        query = select(model)
        query = self._apply_filters(query, model, filters)
        
        result = await self.session.execute(query)
        objects = result.scalars().all()
        
        updated_count = 0
        for obj in objects:
            for key, value in data.items():
                if hasattr(obj, key):
                    setattr(obj, key, value)
                    updated_count += 1
        
        await self.session.flush()
        return updated_count
    
    async def delete(self, model: Type[T], filters: Dict) -> int:
        """Удаление объектов"""
        query = select(model)
        query = self._apply_filters(query, model, filters)
        
        result = await self.session.execute(query)
        objects = result.scalars().all()
        
        deleted_count = 0
        for obj in objects:
            await self.session.delete(obj)
            deleted_count += 1
        
        await self.session.flush()
        return deleted_count

    async def delete_object(self, obj: Base):
        """Удаление конкретного объекта"""
        await self.session.delete(obj)
        await self.session.flush()
    
    def _apply_filters(self, query, model: Type[T], filters: Dict):
        """Применение фильтров к запросу"""
        conditions = []
        
        for key, value in filters.items():
            if key == 'or':
                # Обработка OR условий
                or_conditions = []
                for condition in value:
                    for field, val in condition.items():
                        column = getattr(model, field)
                        if isinstance(val, tuple):
                            operator, val2 = val
                            if operator == '>=':
                                or_conditions.append(column >= val2)
                            elif operator == '<=':
                                or_conditions.append(column <= val2)
                            elif operator == '>':
                                or_conditions.append(column > val2)
                            elif operator == '<':
                                or_conditions.append(column < val2)
                            elif operator == '!=':
                                or_conditions.append(column != val2)
                            elif operator == 'in':
                                or_conditions.append(column.in_(val2))
                            elif operator == 'like':
                                or_conditions.append(column.like(val2))
                            elif operator == 'ilike':
                                or_conditions.append(column.ilike(val2))
                        else:
                            or_conditions.append(column == val)
                conditions.append(or_(*or_conditions))
            else:
                column = getattr(model, key)
                
                if isinstance(value, tuple):
                    # Поддержка операторов: ('>=', value), ('<=', value), ('!=', value)
                    operator, val = value
                    if operator == '>=':
                        conditions.append(column >= val)
                    elif operator == '<=':
                        conditions.append(column <= val)
                    elif operator == '>':
                        conditions.append(column > val)
                    elif operator == '<':
                        conditions.append(column < val)
                    elif operator == '!=':
                        conditions.append(column != val)
                    elif operator == 'in':
                        conditions.append(column.in_(val))
                    elif operator == 'like':
                        conditions.append(column.like(val))
                    elif operator == 'ilike':
                        conditions.append(column.ilike(val))
                elif isinstance(value, list):
                    # Множественные значения
                    conditions.append(column.in_(value))
                else:
                    # Точное совпадение
                    conditions.append(column == value)
        
        if conditions:
            query = query.where(and_(*conditions))
        
        return query