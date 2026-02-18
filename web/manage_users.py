#!/usr/bin/env python3
"""
Скрипт для управления пользователями Margelet
Использование:
    python manage_users.py create admin2 securepass123 --admin
    python manage_users.py list
    python manage_users.py reset admin2 newpass456
    python manage_users.py delete user1
"""

import asyncio
import argparse
import bcrypt
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, or_
import sys

from database.models import User
from web.app_config import settings


async def create_user(username, password, email=None, full_name=None, is_admin=False):
    """Создание нового пользователя"""
    engine = create_async_engine(settings.DATABASE_URL)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        # Проверяем существование
        result = await session.execute(
            select(User).where(User.username == username)
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            print(f"❌ Пользователь {username} уже существует")
            return False
        
        # Хэшируем пароль
        hashed_password = bcrypt.hashpw(
            password.encode('utf-8'),
            bcrypt.gensalt()
        ).decode('utf-8')
        
        user = User(
            username=username,
            email=email,
            full_name=full_name,
            hashed_password=hashed_password,
            is_active=True,
            is_admin=is_admin,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        session.add(user)
        await session.commit()
        print(f"✅ Пользователь {username} создан")
        print(f"   Роль: {'Администратор' if is_admin else 'Пользователь'}")
        return True


async def list_users():
    """Список всех пользователей"""
    engine = create_async_engine(settings.DATABASE_URL)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        result = await session.execute(select(User))
        users = result.scalars().all()
        
        print(f"\n📋 Всего пользователей: {len(users)}\n")
        print(f"{'ID':<5} {'Имя пользователя':<20} {'Email':<25} {'Роль':<12} {'Статус':<10}")
        print("-" * 80)
        
        for user in users:
            role = "Админ" if user.is_admin else "Пользователь"
            status = "Активен" if user.is_active else "Заблокирован"
            email = user.email or "-"
            print(f"{user.id:<5} {user.username:<20} {email:<25} {role:<12} {status:<10}")
        
        return True


async def reset_password(username, new_password):
    """Сброс пароля пользователя"""
    engine = create_async_engine(settings.DATABASE_URL)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.username == username)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            print(f"❌ Пользователь {username} не найден")
            return False
        
        # Хэшируем новый пароль
        hashed_password = bcrypt.hashpw(
            new_password.encode('utf-8'),
            bcrypt.gensalt()
        ).decode('utf-8')
        
        user.hashed_password = hashed_password
        user.updated_at = datetime.utcnow()
        
        await session.commit()
        print(f"✅ Пароль пользователя {username} сброшен")
        return True


async def delete_user(username):
    """Удаление пользователя"""
    if username == 'admin':
        print("❌ Нельзя удалить администратора по умолчанию")
        return False
    
    engine = create_async_engine(settings.DATABASE_URL)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.username == username)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            print(f"❌ Пользователь {username} не найден")
            return False
        
        await session.delete(user)
        await session.commit()
        print(f"✅ Пользователь {username} удален")
        return True


async def main():
    parser = argparse.ArgumentParser(description='Управление пользователями Margelet')
    subparsers = parser.add_subparsers(dest='command', help='Команды')
    
    # Создание пользователя
    create_parser = subparsers.add_parser('create', help='Создать пользователя')
    create_parser.add_argument('username', help='Имя пользователя')
    create_parser.add_argument('password', help='Пароль')
    create_parser.add_argument('--email', help='Email')
    create_parser.add_argument('--full-name', help='Полное имя')
    create_parser.add_argument('--admin', action='store_true', help='Сделать администратором')
    
    # Список пользователей
    subparsers.add_parser('list', help='Список пользователей')
    
    # Сброс пароля
    reset_parser = subparsers.add_parser('reset', help='Сбросить пароль')
    reset_parser.add_argument('username', help='Имя пользователя')
    reset_parser.add_argument('new_password', help='Новый пароль')
    
    # Удаление пользователя
    delete_parser = subparsers.add_parser('delete', help='Удалить пользователя')
    delete_parser.add_argument('username', help='Имя пользователя')
    
    args = parser.parse_args()
    
    if args.command == 'create':
        await create_user(
            args.username, 
            args.password, 
            args.email, 
            args.full_name, 
            args.admin
        )
    elif args.command == 'list':
        await list_users()
    elif args.command == 'reset':
        await reset_password(args.username, args.new_password)
    elif args.command == 'delete':
        await delete_user(args.username)
    else:
        parser.print_help()

if __name__ == '__main__':
    asyncio.run(main())