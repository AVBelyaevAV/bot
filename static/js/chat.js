// Основные функции для работы с чатом

class ChatManager {
    constructor() {
        this.currentChat = null;
        this.messages = [];
        this.unreadMessages = new Set();
        this.typingUsers = new Map();
        this.connectionStatus = 'disconnected';
        this.retryCount = 0;
        this.maxRetries = 5;
    }
    
    // Инициализация чата
    async initialize(userId) {
        this.userId = userId;
        await this.loadUserChats();
        this.setupEventListeners();
        this.startConnectionMonitor();
    }
    
    // Загрузка чатов пользователя
    async loadUserChats() {
        try {
            const response = await this.apiRequest('/api/chats');
            if (response.ok) {
                const data = await response.json();
                this.chats = data.chats;
                this.renderChatList();
            }
        } catch (error) {
            console.error('Failed to load chats:', error);
            this.showError('Ошибка загрузки чатов');
        }
    }
    
    // Выбор чата
    async selectChat(chatId) {
        if (this.currentChat === chatId) return;
        
        this.currentChat = chatId;
        this.messages = [];
        
        // Обновляем UI
        this.updateActiveChat(chatId);
        this.clearMessageArea();
        this.showLoadingIndicator();
        
        // Загружаем историю сообщений
        await this.loadChatHistory(chatId);
        
        // Подписываемся на обновления
        this.subscribeToChat(chatId);
        
        // Помечаем сообщения как прочитанные
        this.markAsRead(chatId);
    }
    
    // Загрузка истории сообщений
    async loadChatHistory(chatId, limit = 100) {
        try {
            const response = await this.apiRequest(`/api/chat/${chatId}/messages?limit=${limit}`);
            if (response.ok) {
                const data = await response.json();
                this.messages = data.messages;
                this.renderMessages();
                this.scrollToBottom();
            }
        } catch (error) {
            console.error('Failed to load messages:', error);
            this.showError('Ошибка загрузки истории');
        }
    }
    
    // Отправка сообщения
    async sendMessage(text, options = {}) {
        if (!this.currentChat || !text.trim()) return;
        
        const message = {
            chat_id: this.currentChat,
            text: text.trim(),
            timestamp: new Date().toISOString(),
            options: options
        };
        
        // Оптимистичное обновление UI
        this.addMessageToUI(message, true);
        
        try {
            const response = await this.apiRequest(`/api/chat/${this.currentChat}/send`, {
                method: 'POST',
                body: JSON.stringify({ text: text.trim(), ...options })
            });
            
            if (!response.ok) {
                throw new Error('Failed to send message');
            }
            
            const data = await response.json();
            
            // Обновляем сообщение с серверными данными
            if (data.success) {
                this.updateMessageStatus(message, 'sent');
            } else {
                this.updateMessageStatus(message, 'error');
                this.showError('Ошибка отправки сообщения');
            }
            
        } catch (error) {
            console.error('Failed to send message:', error);
            this.updateMessageStatus(message, 'error');
            this.showError('Ошибка отправки сообщения');
        }
    }
    
    // Добавление сообщения в UI
    addMessageToUI(message, isOutgoing = false) {
        const messageElement = this.createMessageElement(message, isOutgoing);
        const container = document.getElementById('chat-messages');
        
        if (container) {
            container.appendChild(messageElement);
            this.scrollToBottom();
            
            // Анимация появления
            setTimeout(() => {
                messageElement.style.opacity = '1';
                messageElement.style.transform = 'translateY(0)';
            }, 10);
        }
    }
    
    // Создание элемента сообщения
    createMessageElement(message, isOutgoing) {
        const div = document.createElement('div');
        div.className = `message ${isOutgoing ? 'outgoing' : 'incoming'}`;
        div.dataset.messageId = message.id || Date.now();
        
        // Форматируем время
        const time = new Date(message.timestamp).toLocaleTimeString([], {
            hour: '2-digit',
            minute: '2-digit'
        });
        
        // Статус сообщения
        let statusIcon = '';
        if (isOutgoing) {
            if (message.status === 'sent') {
                statusIcon = '<i class="fas fa-check ms-1" style="font-size: 10px;"></i>';
            } else if (message.status === 'error') {
                statusIcon = '<i class="fas fa-exclamation-triangle ms-1 text-danger" style="font-size: 10px;"></i>';
            }
        }
        
        div.innerHTML = `
            <div class="message-bubble">
                <div class="message-text">${this.escapeHtml(message.text)}</div>
                ${message.options?.keyboard ? this.renderKeyboard(message.options.keyboard) : ''}
            </div>
            <div class="message-time">
                ${time}
                ${statusIcon}
            </div>
        `;
        
        // Начальные стили для анимации
        div.style.opacity = '0';
        div.style.transform = 'translateY(10px)';
        div.style.transition = 'opacity 0.3s, transform 0.3s';
        
        // Добавляем обработчики для клавиатуры
        if (message.options?.keyboard) {
            setTimeout(() => {
                this.attachKeyboardHandlers(div);
            }, 100);
        }
        
        return div;
    }
    
    // Рендер клавиатуры
    renderKeyboard(keyboardData) {
        if (!keyboardData) return '';
        
        if (keyboardData.inline_keyboard) {
            return this.renderInlineKeyboard(keyboardData.inline_keyboard);
        } else if (keyboardData.keyboard) {
            return this.renderReplyKeyboard(keyboardData.keyboard);
        }
        
        return '';
    }
    
    // Inline клавиатура
    renderInlineKeyboard(buttons) {
        let html = '<div class="inline-keyboard mt-2">';
        
        buttons.forEach(row => {
            row.forEach(button => {
                const dataAttr = button.callback_data ? `data-callback="${this.escapeHtml(button.callback_data)}"` : '';
                const urlAttr = button.url ? `data-url="${this.escapeHtml(button.url)}"` : '';
                
                html += `
                    <button type="button" class="inline-btn" ${dataAttr} ${urlAttr}>
                        ${this.escapeHtml(button.text)}
                    </button>
                `;
            });
        });
        
        html += '</div>';
        return html;
    }
    
    // Reply клавиатура
    renderReplyKeyboard(buttons) {
        let html = '<div class="reply-keyboard mt-2">';
        
        buttons.forEach(row => {
            row.forEach(button => {
                html += `
                    <button type="button" class="reply-btn">
                        ${this.escapeHtml(button.text)}
                    </button>
                `;
            });
        });
        
        html += '</div>';
        return html;
    }
    
    // Прикрепление обработчиков к клавиатуре
    attachKeyboardHandlers(container) {
        // Inline кнопки
        container.querySelectorAll('.inline-btn').forEach(button => {
            button.addEventListener('click', (e) => {
                const callback = button.dataset.callback;
                const url = button.dataset.url;
                
                if (url) {
                    window.open(url, '_blank');
                } else if (callback) {
                    this.handleCallback(callback);
                }
                
                e.preventDefault();
            });
        });
        
        // Reply кнопки
        container.querySelectorAll('.reply-btn').forEach(button => {
            button.addEventListener('click', (e) => {
                const text = button.textContent.trim();
                this.sendMessage(text);
                e.preventDefault();
            });
        });
    }
    
    // Обработка callback
    async handleCallback(callbackData) {
        if (!this.currentChat) return;
        
        try {
            const response = await this.apiRequest(`/api/chat/${this.currentChat}/callback`, {
                method: 'POST',
                body: JSON.stringify({ callback_data: callbackData })
            });
            
            if (response.ok) {
                const data = await response.json();
                if (data.text) {
                    this.addMessageToUI({
                        text: data.text,
                        timestamp: new Date().toISOString()
                    }, false);
                }
            }
        } catch (error) {
            console.error('Failed to handle callback:', error);
        }
    }
    
    // Обновление статуса сообщения
    updateMessageStatus(message, status) {
        const messageElement = document.querySelector(`[data-message-id="${message.id || message.timestamp}"]`);
        if (!messageElement) return;
        
        const timeElement = messageElement.querySelector('.message-time');
        if (timeElement) {
            // Удаляем старые иконки статуса
            const oldIcons = timeElement.querySelectorAll('i');
            oldIcons.forEach(icon => icon.remove());
            
            // Добавляем новую иконку
            let statusIcon = '';
            if (status === 'sent') {
                statusIcon = '<i class="fas fa-check ms-1" style="font-size: 10px;"></i>';
            } else if (status === 'error') {
                statusIcon = '<i class="fas fa-exclamation-triangle ms-1 text-danger" style="font-size: 10px;"></i>';
            }
            
            timeElement.insertAdjacentHTML('beforeend', statusIcon);
        }
        
        // Обновляем статус в массиве сообщений
        const msgIndex = this.messages.findIndex(m => 
            (m.id && m.id === message.id) || 
            (m.timestamp === message.timestamp)
        );
        if (msgIndex !== -1) {
            this.messages[msgIndex].status = status;
        }
    }
    
    // Рендер всех сообщений
    renderMessages() {
        const container = document.getElementById('chat-messages');
        if (!container) return;
        
        container.innerHTML = '';
        
        if (this.messages.length === 0) {
            container.innerHTML = `
                <div class="text-center py-5 text-muted">
                    <i class="fas fa-comment-dots fa-2x mb-3"></i>
                    <h5>Нет сообщений</h5>
                    <p>Начните общение первым!</p>
                </div>
            `;
            return;
        }
        
        let lastDate = null;
        
        this.messages.forEach(message => {
            const messageDate = new Date(message.timestamp);
            const currentDate = messageDate.toLocaleDateString();
            
            // Добавляем разделитель даты
            if (currentDate !== lastDate) {
                const dateDivider = document.createElement('div');
                dateDivider.className = 'text-center my-3';
                dateDivider.innerHTML = `<span class="badge bg-secondary">${this.formatDate(messageDate)}</span>`;
                container.appendChild(dateDivider);
                lastDate = currentDate;
            }
            
            const messageElement = this.createMessageElement(message, message.is_outgoing);
            container.appendChild(messageElement);
        });
        
        // Активируем все клавиатуры
        setTimeout(() => {
            this.attachAllKeyboardHandlers();
        }, 100);
    }
    
    // Прикрепление обработчиков ко всем клавиатурам
    attachAllKeyboardHandlers() {
        document.querySelectorAll('.message').forEach(messageElement => {
            this.attachKeyboardHandlers(messageElement);
        });
    }
    
    // Обновление активного чата в UI
    updateActiveChat(chatId) {
        // Обновляем список чатов
        document.querySelectorAll('.chat-item').forEach(item => {
            item.classList.remove('active');
            if (parseInt(item.dataset.chatId) === chatId) {
                item.classList.add('active');
            }
        });
        
        // Обновляем заголовок чата
        const chat = this.chats?.find(c => c.chat_id === chatId);
        if (chat) {
            document.getElementById('current-chat-title').textContent = chat.title;
            document.getElementById('current-chat-status').textContent = 'онлайн';
        }
    }
    
    // Очистка области сообщений
    clearMessageArea() {
        const container = document.getElementById('chat-messages');
        if (container) {
            container.innerHTML = '';
        }
    }
    
    // Показать индикатор загрузки
    showLoadingIndicator() {
        const container = document.getElementById('chat-messages');
        if (container) {
            container.innerHTML = `
                <div class="text-center py-5">
                    <div class="loading mx-auto"></div>
                    <p class="mt-3 text-muted">Загрузка сообщений...</p>
                </div>
            `;
        }
    }
    
    // Прокрутка вниз
    scrollToBottom() {
        const container = document.getElementById('chat-messages');
        if (container) {
            setTimeout(() => {
                container.scrollTop = container.scrollHeight;
            }, 100);
        }
    }
    
    // Подписка на обновления чата
    subscribeToChat(chatId) {
        if (this.websocket && this.websocket.readyState === WebSocket.OPEN) {
            this.websocket.send(JSON.stringify({
                type: 'subscribe_chat',
                chat_id: chatId
            }));
        }
    }
    
    // Пометить сообщения как прочитанные
    markAsRead(chatId) {
        // Обновляем локальный счетчик непрочитанных
        if (this.unreadMessages.has(chatId)) {
            this.unreadMessages.delete(chatId);
            this.updateUnreadCount();
        }
        
        // Отправляем на сервер
        if (this.websocket && this.websocket.readyState === WebSocket.OPEN) {
            this.websocket.send(JSON.stringify({
                type: 'mark_read',
                chat_id: chatId
            }));
        }
    }
    
    // Обновление счетчика непрочитанных
    updateUnreadCount() {
        const totalUnread = this.unreadMessages.size;
        
        // Обновляем badge в заголовке
        const badge = document.querySelector('.unread-badge-global');
        if (badge) {
            if (totalUnread > 0) {
                badge.textContent = totalUnread;
                badge.style.display = 'inline-block';
            } else {
                badge.style.display = 'none';
            }
        }
        
        // Обновляем счетчики в списке чатов
        this.chats?.forEach(chat => {
            const chatItem = document.querySelector(`.chat-item[data-chat-id="${chat.chat_id}"]`);
            if (chatItem) {
                const badge = chatItem.querySelector('.unread-badge');
                if (this.unreadMessages.has(chat.chat_id)) {
                    if (!badge) {
                        const badgeElement = document.createElement('span');
                        badgeElement.className = 'unread-badge';
                        badgeElement.textContent = '1';
                        chatItem.querySelector('.text-end').appendChild(badgeElement);
                    }
                } else if (badge) {
                    badge.remove();
                }
            }
        });
    }
    
    // Рендер списка чатов
    renderChatList() {
        const container = document.getElementById('chats-list');
        if (!container) return;
        
        if (!this.chats || this.chats.length === 0) {
            container.innerHTML = `
                <div class="text-center py-5 text-muted">
                    <i class="fas fa-comments fa-2x mb-3"></i>
                    <p>Чатов пока нет</p>
                    <button class="btn btn-primary btn-sm mt-2" onclick="chatManager.createNewChat()">
                        Создать первый чат
                    </button>
                </div>
            `;
            return;
        }
        
        let html = '';
        
        // Сортируем по последней активности
        const sortedChats = [...this.chats].sort((a, b) => 
            new Date(b.last_activity) - new Date(a.last_activity)
        );
        
        sortedChats.forEach(chat => {
            const lastMessageTime = new Date(chat.last_activity).toLocaleTimeString([], { 
                hour: '2-digit', 
                minute: '2-digit' 
            });
            
            const isActive = chat.chat_id === this.currentChat;
            const hasUnread = this.unreadMessages.has(chat.chat_id);
            
            html += `
                <div class="chat-item ${isActive ? 'active' : ''}" 
                     data-chat-id="${chat.chat_id}"
                     onclick="chatManager.selectChat(${chat.chat_id})">
                    <div class="d-flex align-items-center">
                        <div class="chat-avatar me-3">
                            ${chat.title.charAt(0).toUpperCase()}
                        </div>
                        <div class="flex-grow-1">
                            <div class="d-flex justify-content-between align-items-start">
                                <div>
                                    <strong class="d-block">${this.escapeHtml(chat.title)}</strong>
                                    <small class="text-muted text-truncate d-block" style="max-width: 200px;">
                                        ${this.escapeHtml(chat.last_message || 'Нет сообщений')}
                                    </small>
                                </div>
                                <div class="text-end">
                                    <small class="text-muted d-block">${lastMessageTime}</small>
                                    ${hasUnread ? 
                                        `<span class="unread-badge">1</span>` : ''}
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        });
        
        container.innerHTML = html;
    }
    
    // Создание нового чата
    async createNewChat() {
        const chatName = prompt('Введите название нового чата:');
        if (!chatName || !chatName.trim()) return;
        
        try {
            const response = await this.apiRequest('/api/chats', {
                method: 'POST',
                body: JSON.stringify({
                    title: chatName.trim(),
                    type: 'private'
                })
            });
            
            if (response.ok) {
                const data = await response.json();
                await this.loadUserChats();
                await this.selectChat(data.chat_id);
                
                // Отправляем приветственное сообщение
                setTimeout(() => {
                    this.sendMessage(`Чат "${chatName}" создан! Начните общение.`);
                }, 500);
            }
        } catch (error) {
            console.error('Failed to create chat:', error);
            this.showError('Ошибка создания чата');
        }
    }
    
    // Установка WebSocket соединения
    setupWebSocket() {
        const token = localStorage.getItem('auth_token');
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws?token=${token}`;
        
        this.websocket = new WebSocket(wsUrl);
        
        this.websocket.onopen = () => {
            console.log('WebSocket connected');
            this.connectionStatus = 'connected';
            this.retryCount = 0;
            this.updateConnectionStatus();
            
            // Подписываемся на текущий чат
            if (this.currentChat) {
                this.subscribeToChat(this.currentChat);
            }
        };
        
        this.websocket.onclose = (event) => {
            console.log('WebSocket disconnected:', event.code, event.reason);
            this.connectionStatus = 'disconnected';
            this.updateConnectionStatus();
            
            // Попытка переподключения
            this.attemptReconnect();
        };
        
        this.websocket.onerror = (error) => {
            console.error('WebSocket error:', error);
            this.connectionStatus = 'error';
            this.updateConnectionStatus();
        };
        
        this.websocket.onmessage = (event) => {
            try {
                const message = JSON.parse(event.data);
                this.handleWebSocketMessage(message);
            } catch (error) {
                console.error('Error parsing WebSocket message:', error);
            }
        };
    }
    
    // Попытка переподключения
    attemptReconnect() {
        if (this.retryCount >= this.maxRetries) {
            console.log('Max reconnection attempts reached');
            return;
        }
        
        this.retryCount++;
        const delay = Math.min(1000 * Math.pow(2, this.retryCount), 30000);
        
        console.log(`Reconnecting in ${delay}ms (attempt ${this.retryCount})`);
        
        setTimeout(() => {
            if (this.connectionStatus !== 'connected') {
                this.setupWebSocket();
            }
        }, delay);
    }
    
    // Обработка сообщений WebSocket
    handleWebSocketMessage(message) {
        switch (message.type) {
            case 'new_message':
                this.handleNewMessage(message);
                break;
                
            case 'message_update':
                this.handleMessageUpdate(message);
                break;
                
            case 'typing_indicator':
                this.handleTypingIndicator(message);
                break;
                
            case 'chat_update':
                this.handleChatUpdate(message);
                break;
                
            case 'system':
                this.showSystemNotification(message.message);
                break;
                
            default:
                console.log('Unknown message type:', message.type);
        }
    }
    
    // Обработка нового сообщения
    handleNewMessage(message) {
        const { chat_id, message: msgData } = message;
        
        // Добавляем в массив сообщений
        if (!this.messages.some(m => m.id === msgData.id)) {
            this.messages.push({
                ...msgData,
                is_outgoing: false
            });
        }
        
        // Если это текущий чат, показываем сообщение
        if (chat_id === this.currentChat) {
            this.addMessageToUI(msgData, false);
        } else {
            // Добавляем в непрочитанные
            this.unreadMessages.add(chat_id);
            this.updateUnreadCount();
            
            // Обновляем список чатов
            this.updateChatInList(chat_id, msgData);
        }
    }
    
    // Обновление сообщения
    handleMessageUpdate(message) {
        const { message_id, updates } = message;
        
        // Находим сообщение в массиве
        const msgIndex = this.messages.findIndex(m => m.id === message_id);
        if (msgIndex !== -1) {
            // Обновляем сообщение
            this.messages[msgIndex] = {
                ...this.messages[msgIndex],
                ...updates
            };
            
            // Обновляем в UI
            this.updateMessageInUI(message_id, updates);
        }
    }
    
    // Индикатор набора текста
    handleTypingIndicator(message) {
        const { chat_id, user_id, username, is_typing } = message;
        
        if (chat_id !== this.currentChat || user_id === this.userId) {
            return;
        }
        
        if (is_typing) {
            this.typingUsers.set(user_id, {
                username,
                timestamp: Date.now()
            });
        } else {
            this.typingUsers.delete(user_id);
        }
        
        this.updateTypingIndicator();
    }
    
    // Обновление индикатора набора текста
    updateTypingIndicator() {
        const indicator = document.getElementById('typing-indicator');
        const userSpan = document.getElementById('typing-user');
        
        if (this.typingUsers.size === 0) {
            if (indicator) {
                indicator.style.display = 'none';
            }
            return;
        }
        
        // Удаляем старые записи (старше 5 секунд)
        const now = Date.now();
        for (const [userId, data] of this.typingUsers.entries()) {
            if (now - data.timestamp > 5000) {
                this.typingUsers.delete(userId);
            }
        }
        
        if (this.typingUsers.size === 0) {
            if (indicator) {
                indicator.style.display = 'none';
            }
            return;
        }
        
        // Формируем текст
        const users = Array.from(this.typingUsers.values());
        let text = '';
        
        if (users.length === 1) {
            text = `${users[0].username} печатает...`;
        } else if (users.length === 2) {
            text = `${users[0].username} и ${users[1].username} печатают...`;
        } else {
            text = `${users.length} человека печатают...`;
        }
        
        if (indicator && userSpan) {
            userSpan.textContent = text;
            indicator.style.display = 'block';
        }
    }
    
    // Обновление информации о чате
    handleChatUpdate(message) {
        const { chat_id, updates } = message;
        
        // Находим чат в массиве
        const chatIndex = this.chats?.findIndex(c => c.chat_id === chat_id);
        if (chatIndex !== -1 && this.chats) {
            // Обновляем чат
            this.chats[chatIndex] = {
                ...this.chats[chatIndex],
                ...updates
            };
            
            // Обновляем в UI
            this.updateChatInList(chat_id, updates);
        }
    }
    
    // Обновление чата в списке
    updateChatInList(chatId, updates) {
        const chatItem = document.querySelector(`.chat-item[data-chat-id="${chatId}"]`);
        if (!chatItem) return;
        
        // Обновляем последнее сообщение
        if (updates.last_message) {
            const lastMessageElement = chatItem.querySelector('small.text-truncate');
            if (lastMessageElement) {
                lastMessageElement.textContent = this.escapeHtml(updates.last_message);
            }
        }
        
        // Обновляем время
        if (updates.last_activity) {
            const timeElement = chatItem.querySelector('.text-end small');
            if (timeElement) {
                const time = new Date(updates.last_activity).toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit'
                });
                timeElement.textContent = time;
            }
        }
        
        // Обновляем заголовок
        if (updates.title && chatId === this.currentChat) {
            document.getElementById('current-chat-title').textContent = updates.title;
        }
    }
    
    // Обновление сообщения в UI
    updateMessageInUI(messageId, updates) {
        const messageElement = document.querySelector(`[data-message-id="${messageId}"]`);
        if (!messageElement) return;
        
        if (updates.text) {
            const textElement = messageElement.querySelector('.message-text');
            if (textElement) {
                textElement.textContent = this.escapeHtml(updates.text);
            }
        }
        
        if (updates.status) {
            this.updateMessageStatus({ id: messageId }, updates.status);
        }
    }
    
    // Обновление статуса подключения
    updateConnectionStatus() {
        const statusElement = document.getElementById('connection-status');
        if (!statusElement) return;
        
        const textElement = document.getElementById('connection-text');
        
        const statusConfig = {
            'connected': { text: 'Подключено', class: 'connected' },
            'disconnected': { text: 'Отключено', class: 'disconnected' },
            'connecting': { text: 'Подключение...', class: 'connecting' },
            'error': { text: 'Ошибка', class: 'disconnected' }
        };
        
        const config = statusConfig[this.connectionStatus] || statusConfig.disconnected;
        
        statusElement.className = `connection-status ${config.class}`;
        if (textElement) {
            textElement.textContent = config.text;
        }
    }
    
    // Мониторинг соединения
    startConnectionMonitor() {
        // Ping каждые 30 секунд
        setInterval(() => {
            if (this.websocket && this.websocket.readyState === WebSocket.OPEN) {
                this.websocket.send(JSON.stringify({ type: 'ping' }));
            }
        }, 30000);
        
        // Проверка непрочитанных каждую минуту
        setInterval(() => {
            this.updateTypingIndicator();
        }, 1000);
    }
    
    // Настройка обработчиков событий
    setupEventListeners() {
        // Отправка сообщения по Enter
        const messageInput = document.getElementById('message-input');
        if (messageInput) {
            messageInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    const text = messageInput.value.trim();
                    if (text) {
                        this.sendMessage(text);
                        messageInput.value = '';
                    }
                }
            });
            
            messageInput.addEventListener('input', () => {
                // Отправка статуса "печатает"
                if (this.websocket && this.websocket.readyState === WebSocket.OPEN && this.currentChat) {
                    this.websocket.send(JSON.stringify({
                        type: 'typing',
                        chat_id: this.currentChat,
                        is_typing: true
                    }));
                }
            });
        }
        
        // Кнопка отправки
        const sendButton = document.getElementById('send-btn');
        if (sendButton) {
            sendButton.addEventListener('click', () => {
                if (messageInput) {
                    const text = messageInput.value.trim();
                    if (text) {
                        this.sendMessage(text);
                        messageInput.value = '';
                    }
                }
            });
        }
        
        // Обработка видимости страницы
        document.addEventListener('visibilitychange', () => {
            if (document.hidden) {
                // Страница скрыта, отправляем статус "не печатает"
                if (this.websocket && this.websocket.readyState === WebSocket.OPEN && this.currentChat) {
                    this.websocket.send(JSON.stringify({
                        type: 'typing',
                        chat_id: this.currentChat,
                        is_typing: false
                    }));
                }
            }
        });
    }
    
    // Вспомогательные методы
    async apiRequest(endpoint, options = {}) {
        const token = localStorage.getItem('auth_token');
        
        const defaultOptions = {
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            }
        };
        
        const mergedOptions = { ...defaultOptions, ...options };
        
        return fetch(endpoint, mergedOptions);
    }
    
    showError(message) {
        console.error('Error:', message);
        // Можно добавить toast-уведомление
        alert(message);
    }
    
    showSystemNotification(message) {
        console.log('System:', message);
        // Можно добавить системное уведомление
    }
    
    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
    
    formatDate(date) {
        const today = new Date();
        const yesterday = new Date(today);
        yesterday.setDate(yesterday.getDate() - 1);
        
        if (date.toDateString() === today.toDateString()) {
            return 'Сегодня';
        } else if (date.toDateString() === yesterday.toDateString()) {
            return 'Вчера';
        } else {
            return date.toLocaleDateString('ru-RU', {
                day: 'numeric',
                month: 'long',
                year: 'numeric'
            });
        }
    }
}

// Глобальный экземпляр менеджера чата
window.chatManager = new ChatManager();

// Инициализация при загрузке страницы
document.addEventListener('DOMContentLoaded', async () => {
    // Получаем информацию о пользователе
    const token = localStorage.getItem('auth_token');
    if (!token) {
        window.location.href = '/login';
        return;
    }
    
    try {
        const response = await fetch('/api/auth/me', {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });
        
        if (!response.ok) {
            throw new Error('Not authenticated');
        }
        
        const user = await response.json();
        
        // Инициализируем менеджер чата
        await chatManager.initialize(user.id);
        
        // Настраиваем WebSocket
        chatManager.setupWebSocket();
        
    } catch (error) {
        console.error('Initialization error:', error);
        window.location.href = '/login';
    }
});