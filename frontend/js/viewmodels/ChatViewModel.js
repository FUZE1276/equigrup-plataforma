/**
 * EQUIGRUP MVVM - VIEWMODEL: ChatViewModel
 * Responsabilidad: Manejo del estado del chat con IA, formateo Markdown, enlaces a documentos y gestión de fuentes.
 */
class ChatViewModel {
    constructor(chatModel) {
        this.model = chatModel || new ChatModel();
        this.messages = [];
        this.isTyping = false;
        this.listeners = [];
    }

    subscribe(listener) {
        this.listeners.push(listener);
    }

    notify() {
        this.listeners.forEach(cb => cb(this));
    }

    escaparHTML(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    /** Solo se permiten enlaces internos o http(s): nunca javascript: u otros esquemas. */
    urlSegura(url) {
        const limpia = (url || '').trim();
        return (/^(https?:\/\/|\/)/i.test(limpia) && !/^\/\//.test(limpia)) ? limpia : '#';
    }

    formatMarkdown(texto) {
        if (!texto) return '';

        let resultado = this.escaparHTML(texto);

        // 1. Títulos Markdown (#, ##, ###) -> encabezado resaltado
        resultado = resultado.replace(/^\s{0,3}#{1,6}\s+(.+?)\s*#*$/gm, '<strong class="chat-heading" style="display:block;font-size:1.05em;margin:6px 0 2px;">$1</strong>');

        // 2. Negrita **texto** -> <strong>texto</strong>
        resultado = resultado.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');

        // 3. Viñetas "* item" o "- item" -> "• item"
        resultado = resultado.replace(/^(\s*)[\*\-]\s+(?=\S)/gm, '$1• ');

        // 4. Cursiva *texto* y código `texto`
        resultado = resultado.replace(/(^|[\s(])\*(?!\s)([^*\n]+?)\*(?=[\s).,;:!?]|$)/gm, '$1<em>$2</em>');
        resultado = resultado.replace(/`([^`\n]+?)`/g, '<code style="background:rgba(148,163,184,0.18);padding:1px 5px;border-radius:4px;">$1</code>');

        // 5. Enlaces Markdown [Texto](URL)
        resultado = resultado.replace(/\[([^\]]*?)\]\(([^)]*?)\)/g, (match, label, url) => {
            let cleanUrl = this.urlSegura(url);
            let isDoc = cleanUrl.includes('/api/documentos') || cleanUrl.includes('/documents') || /\.(pdf|docx?|xlsx?|png|jpe?g)/i.test(cleanUrl) || /\.(pdf|docx?|xlsx?)/i.test(label);
            if (isDoc) {
                return `\n<div class="doc-reference-card"><div class="doc-ref-left"><span class="doc-ref-icon">📄</span><span class="doc-ref-name">${label}</span></div><a href="${cleanUrl}" target="_blank" rel="noopener noreferrer" class="doc-ref-btn">Abrir Documento ↗</a></div>\n`;
            }
            return `<a href="${cleanUrl}" target="_blank" rel="noopener noreferrer" class="chat-custom-link">${label} ↗</a>`;
        });

        // 6. Detectar menciones de archivos en texto plano (.pdf o .docx)
        const docRegex = /(?:^|\n)(?:[\*\-•]\s*)?([a-zA-Z0-9_\-\s,\.áéíóúñÁÉÍÓÚÑ°#]+\.(?:pdf|docx|doc|xlsx))\b(?![^<]*<\/a>)/gi;
        resultado = resultado.replace(docRegex, (match, filename) => {
            let cleanName = filename.trim();
            let fileUrl = `/api/documentos/${encodeURIComponent(cleanName)}`;
            return `\n<div class="doc-reference-card"><div class="doc-ref-left"><span class="doc-ref-icon">📄</span><span class="doc-ref-name">${cleanName}</span></div><a href="${fileUrl}" target="_blank" rel="noopener noreferrer" class="doc-ref-btn">Abrir Documento ↗</a></div>\n`;
        });

        // 7. Saltos de línea
        resultado = resultado.replace(/\n/g, '<br>');

        // Limpiar espaciados alrededor de tarjetas
        resultado = resultado.replace(/(?:<br>\s*)+<div class="doc-reference-card">/g, '<div class="doc-reference-card">');
        resultado = resultado.replace(/<\/div>(?:\s*<br>)+/g, '</div>');

        return resultado;
    }

    async sendMessage(texto) {
        const query = (texto || '').trim();
        if (!query) return;

        // Agregar mensaje del usuario al historial
        this.messages.push({
            role: 'user',
            text: query,
            formattedText: this.escaparHTML(query).replace(/\n/g, '<br>'),
            sources: []
        });

        // Contexto de la conversación: últimos turnos previos a este mensaje
        const historial = this.messages.slice(0, -1).filter(m => !m.isError).slice(-6).map(m => ({
            rol: m.role,
            texto: (m.text || '').slice(0, 1500)
        }));

        this.isTyping = true;
        this.notify();

        try {
            const data = await this.model.enviarMensaje(query, historial);
            this.messages.push({
                role: 'assistant',
                text: data.respuesta || '',
                formattedText: this.formatMarkdown(data.respuesta || 'No se recibió respuesta del asistente.'),
                sources: data.fuentes_consultadas || []
            });
        } catch (e) {
            this.messages.push({
                role: 'assistant',
                isError: true,
                text: `⚠️ Error al procesar solicitud: ${e.message}`,
                formattedText: `⚠️ <strong>Error al procesar solicitud:</strong> ${this.escaparHTML(e.message)}`,
                sources: []
            });
        } finally {
            this.isTyping = false;
            this.notify();
        }
    }
}

// Exportar al ámbito global para la arquitectura MVVM
window.ChatViewModel = ChatViewModel;

