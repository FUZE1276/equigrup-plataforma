# Asistente Inteligente Equigrup (Equi)

Sistema integral de gestión técnica para **Equigrup S.A.S.**: portal web institucional, blog y banner autogestionables, catálogo de proyectos, **contratos, herramientas e inventario** sobre **PostgreSQL**, y chatbot de ingeniería con IA local mediante **Ollama** y búsqueda en manuales técnicos (RAG).

---

## 🗄️ Base de datos PostgreSQL (primera vez)

1. Instale PostgreSQL 16 o superior para Windows (https://www.postgresql.org/download/windows/).
2. Cree el usuario y la base de datos (en *SQL Shell (psql)* como usuario `postgres`):
   ```sql
   CREATE USER equigrup WITH PASSWORD 'cambie_esta_clave' CREATEDB;
   CREATE DATABASE equigrup OWNER equigrup;
   ```
3. Copie `.env.example` como `.env` y complete `POSTGRES_PASSWORD` (o `DATABASE_URL`).
4. Instale las dependencias: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
5. Migre los datos de la versión anterior (SQLite) y cargue los datos iniciales de gestión:
   ```powershell
   .\.venv\Scripts\python.exe scripts\migrar_sqlite_a_postgres.py
   .\.venv\Scripts\python.exe scripts\cargar_datos_iniciales.py
   ```
   El esquema SQL completo está en `database/schema_postgresql.sql` (se regenera con `scripts/generar_esquema_sql.py`).
   Para cargar herramientas, materiales o contratos desde Excel/CSV use las plantillas de `data/plantillas/` y
   `scripts/importar_csv.py`.

---

## 🚀 Inicio Rápido

### Opción 1: Con el script automático (Recomendado)
Haz doble clic sobre el archivo:
```bash
iniciar_servidor.bat
```
o en PowerShell:
```powershell
.\iniciar_servidor.ps1
```

Este script:
1. Verifica que el servicio de **Ollama** esté corriendo (y lo inicia si no lo está).
2. Inicia el servidor FastAPI en `http://127.0.0.1:8080`.
3. Abre el navegador en el portal web.

### Opción 2: Desde la terminal
```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8080 --reload
```
o directamente (usa el puerto `PORT` del archivo `.env`, 8080 por defecto):
```powershell
.\.venv\Scripts\python.exe main.py
```

---

## 🌐 Enlaces del Sistema

- **Portal Web Institucional (público):** [http://127.0.0.1:8080](http://127.0.0.1:8080)
- **Portal Administrativo y Chat Equi (requiere sesión):** [http://127.0.0.1:8080/admin](http://127.0.0.1:8080/admin)
- **Documentación de la API (Swagger):** [http://127.0.0.1:8080/docs](http://127.0.0.1:8080/docs)

---

## 🧱 Arquitectura

| Capa | Ubicación | Responsabilidad |
|------|-----------|-----------------|
| API REST | `main.py` | Rutas, validación de datos, sesiones y subida de archivos |
| Asistente | `app/agent/agent.py` | Clasifica la consulta, reúne el contexto real y redacta con Ollama |
| Herramientas | `app/tools/` | Acciones que Equi ejecuta en la BD (proyectos) y consultas de contratos, herramientas e inventario |
| Gestión | `app/api/gestion.py`, `app/database/gestion.py` | API REST y reglas de negocio de contratos, herramientas (asignación a proyectos) e inventario (movimientos) |
| RAG | `app/rag/` | Búsqueda en manuales (ChromaDB) e índice de documentos técnicos |
| Datos | `app/database/` | Modelos SQLAlchemy y operaciones CRUD sobre PostgreSQL |
| Seguridad | `app/auth/` | Contraseñas, sesiones firmadas, límite de intentos y correo OTP |
| Frontend | `frontend/` | Portal público (`index.html`) y panel administrativo MVVM (`admin.html`) |

### ¿Cómo responde Equi?
1. **Clasifica la consulta**: catálogo de proyectos, duda técnica o acción (crear/editar).
2. **Reúne datos reales**: proyectos de la base de datos y/o fragmentos de los manuales.
3. **Ollama redacta** la respuesta usando únicamente ese contexto (las cifras del catálogo se calculan en vivo).
4. **Modo sin IA**: si Ollama está apagado, Equi responde igual con los datos reales de la BD y los manuales. El indicador de la barra lateral muestra el estado real del motor de IA.

---

## 🔐 Seguridad

- **Rutas públicas:** portal web, lectura del blog y del catálogo, imágenes publicadas.
- **Rutas protegidas (requieren sesión):** chat, crear/editar/eliminar proyectos y publicaciones, subir archivos y abrir informes o manuales técnicos.
- Contraseñas con **PBKDF2-SHA256** y sal aleatoria (los hashes antiguos se actualizan solos al iniciar sesión).
- Sesión en **cookie HttpOnly firmada** (HMAC-SHA256) con expiración; "Recordar sesión" la conserva 7 días.
- Bloqueo temporal tras 5 intentos fallidos de acceso o de código de verificación.
- La recuperación de contraseña solo envía el código al **correo registrado** de la cuenta.
- Subida de archivos con nombres seguros, tipos permitidos y tamaño máximo.

---

## ⚙️ Variables en `.env`

```ini
# Correo para códigos de recuperación (contraseña de aplicación de Gmail)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USER=tu_correo@gmail.com
SMTP_PASSWORD=contraseña_de_aplicacion
SMTP_FROM_NAME=Equigrup Seguridad

# Asistente de IA (Ollama)
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.2:latest
OLLAMA_NUM_CTX=8192          # opcional: tamaño de contexto del modelo

# Servidor
PORT=8080

# Base de datos PostgreSQL (obligatoria): DATABASE_URL o las variables POSTGRES_*
DATABASE_URL=postgresql://equigrup:clave@127.0.0.1:5432/equigrup

# Opcionales
SECRET_KEY=                  # si se deja vacío se genera sola en data/.secret_key
SESSION_HOURS=12             # duración de la sesión sin "Recordar sesión"
MAX_UPLOAD_MB=300            # tamaño máximo por archivo
```

Si no hay SMTP configurado, el código de recuperación se imprime en la consola del servidor (y se muestra en pantalla solo cuando se usa desde el mismo equipo).

---

## 🤖 Comandos útiles de Ollama

```powershell
ollama list              # modelos descargados
ollama pull llama3.2     # descargar o actualizar el modelo
ollama serve             # iniciar el servicio si está detenido
ollama pull llama3.2:1b  # modelo más ligero (luego ajusta OLLAMA_MODEL en .env)
```

---

## ✅ Pruebas

```powershell
# Pruebas automáticas de la API (no requieren servidor ni Ollama; usan la base PostgreSQL <base>_test)
.\.venv\Scripts\python.exe tests\test_api.py

# Demostración de la búsqueda inteligente y la clasificación de consultas
.\.venv\Scripts\python.exe tests\test_smart_search.py

# Prueba de extremo a extremo contra el servidor encendido
.\.venv\Scripts\python.exe tests\test_pipeline.py
```

---

## 📏 Validación (evaluacion/)

| Carpeta | Qué mide | Cómo se ejecuta |
|---|---|---|
| `evaluacion/recuperacion/` | Precisión de recuperación de Equi (Hit@k, Precisión@k, Recall@k, F1, MRR) sobre el conjunto de referencia | `python evaluacion\recuperacion\evaluar_recuperacion.py` |
| `evaluacion/sus/` | Usabilidad (System Usability Scale) a partir de los formularios aplicados | `python evaluacion\sus\calcular_sus.py` |
| `evaluacion/eficiencia/` | Tiempos y pasos del proceso anterior frente al sistema nuevo | `python evaluacion\eficiencia\medir_sistema_nuevo.py --usuario <admin>` y `python evaluacion\eficiencia\analizar_eficiencia.py` |

Ver `evaluacion/README.md` para el protocolo completo.
