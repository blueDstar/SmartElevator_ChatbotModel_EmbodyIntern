// ===== DOM Elements =====
const chatMessages = document.getElementById('chatMessages');
const messageInput = document.getElementById('messageInput');
const sendBtn = document.getElementById('sendBtn');
const clearBtn = document.getElementById('clearBtn');

// ===== State =====
let isLoading = false;
const sessionId = 'session_' + Date.now();

// ===== Initialize =====
function init() {
    // Auto-resize textarea
    messageInput.addEventListener('input', autoResizeTextarea);

    // Enable/disable send button based on input
    messageInput.addEventListener('input', updateSendButton);

    // Send message on Enter (Shift+Enter for new line)
    messageInput.addEventListener('keydown', handleKeyDown);

    // Send button click
    sendBtn.addEventListener('click', sendMessage);

    // Clear chat
    clearBtn.addEventListener('click', clearChat);

    // Focus input on load
    messageInput.focus();
}

// ===== Auto-resize Textarea =====
function autoResizeTextarea() {
    messageInput.style.height = 'auto';
    messageInput.style.height = Math.min(messageInput.scrollHeight, 150) + 'px';
}

// ===== Update Send Button State =====
function updateSendButton() {
    const hasContent = messageInput.value.trim().length > 0;
    sendBtn.disabled = !hasContent || isLoading;
}

// ===== Handle Keyboard Input =====
function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        if (!sendBtn.disabled) {
            sendMessage();
        }
    }
}

// ===== Send Message =====
async function sendMessage() {
    const message = messageInput.value.trim();
    if (!message || isLoading) return;

    // Clear input
    messageInput.value = '';
    autoResizeTextarea();
    updateSendButton();

    // Remove welcome message if present
    const welcomeMessage = chatMessages.querySelector('.welcome-message');
    if (welcomeMessage) {
        welcomeMessage.remove();
    }

    // Add user message
    addMessage(message, 'user');

    // Show typing indicator
    showTypingIndicator();

    isLoading = true;
    updateSendButton();

    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                message: message,
                session_id: sessionId
            })
        });

        const data = await response.json();

        // Remove typing indicator
        hideTypingIndicator();

        if (data.success) {
            addMessage(data.message, 'assistant');
        } else {
            showError(data.error || 'Đã có lỗi xảy ra. Vui lòng thử lại.');
        }
    } catch (error) {
        hideTypingIndicator();
        showError('Không thể kết nối đến server. Vui lòng kiểm tra kết nối.');
        console.error('Error:', error);
    } finally {
        isLoading = false;
        updateSendButton();
        messageInput.focus();
    }
}

// ===== Add Message to Chat =====
function addMessage(content, role) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${role}`;

    const avatar = role === 'user' ? '👤' : '🤖';

    // Format content with basic markdown-like support
    const formattedContent = formatMessage(content);

    messageDiv.innerHTML = `
        <div class="message-avatar">${avatar}</div>
        <div class="message-content">${formattedContent}</div>
    `;

    chatMessages.appendChild(messageDiv);
    scrollToBottom();
}

// ===== Format Message =====
function formatMessage(content) {
    // Escape HTML
    let formatted = content
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');

    // Code blocks
    formatted = formatted.replace(/```(\w*)\n?([\s\S]*?)```/g, (match, lang, code) => {
        return `<pre><code>${code.trim()}</code></pre>`;
    });

    // Inline code
    formatted = formatted.replace(/`([^`]+)`/g, '<code>$1</code>');

    // Bold
    formatted = formatted.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');

    // Italic
    formatted = formatted.replace(/\*([^*]+)\*/g, '<em>$1</em>');

    // Line breaks
    formatted = formatted.replace(/\n/g, '<br>');

    // Wrap in paragraphs
    formatted = `<p>${formatted}</p>`;

    return formatted;
}

// ===== Typing Indicator =====
function showTypingIndicator() {
    const indicator = document.createElement('div');
    indicator.className = 'typing-indicator';
    indicator.id = 'typingIndicator';
    indicator.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div class="typing-dots">
            <span></span>
            <span></span>
            <span></span>
        </div>
    `;
    chatMessages.appendChild(indicator);
    scrollToBottom();
}

function hideTypingIndicator() {
    const indicator = document.getElementById('typingIndicator');
    if (indicator) {
        indicator.remove();
    }
}

// ===== Show Error =====
function showError(message) {
    const errorDiv = document.createElement('div');
    errorDiv.className = 'error-message';
    errorDiv.textContent = message;
    chatMessages.appendChild(errorDiv);
    scrollToBottom();

    // Auto-remove after 5 seconds
    setTimeout(() => {
        errorDiv.remove();
    }, 5000);
}

// ===== Clear Chat =====
async function clearChat() {
    // Confirm before clearing
    if (chatMessages.children.length > 1 ||
        !chatMessages.querySelector('.welcome-message')) {

        // Clear UI
        chatMessages.innerHTML = `
            <div class="welcome-message">
                <div class="welcome-icon">👋</div>
                <h2>Xin chào!</h2>
                <p>Tôi là Gemini, trợ lý AI của bạn. Hãy hỏi tôi bất cứ điều gì!</p>
            </div>
        `;

        // Clear server-side history
        try {
            await fetch('/api/clear', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    session_id: sessionId
                })
            });
        } catch (error) {
            console.error('Error clearing history:', error);
        }
    }

    messageInput.focus();
}

// ===== Scroll to Bottom =====
function scrollToBottom() {
    requestAnimationFrame(() => {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    });
}

// ===== Start App =====
document.addEventListener('DOMContentLoaded', init);
