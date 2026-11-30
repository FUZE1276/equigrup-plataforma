-- Esquema relacional de la plataforma Equigrup (PostgreSQL)
-- Generado automáticamente desde app/database/models.py con scripts/generar_esquema_sql.py
-- Uso: psql -U equigrup -d equigrup -f database/schema_postgresql.sql

CREATE TABLE codigos_recuperacion (
	id SERIAL NOT NULL, 
	email VARCHAR(150) NOT NULL, 
	codigo VARCHAR(10) NOT NULL, 
	expira_en TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	usado INTEGER, 
	creado_en TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_codigos_recuperacion_email ON codigos_recuperacion (email);
CREATE INDEX ix_codigos_recuperacion_id ON codigos_recuperacion (id);

CREATE TABLE contratos (
	id SERIAL NOT NULL, 
	numero VARCHAR(80) NOT NULL, 
	tipo VARCHAR(40) NOT NULL, 
	cliente VARCHAR(150) NOT NULL, 
	objeto TEXT, 
	fecha_inicio DATE, 
	fecha_fin DATE, 
	valor NUMERIC(16, 2), 
	moneda VARCHAR(3) NOT NULL, 
	estado VARCHAR(30) NOT NULL, 
	documento_url VARCHAR(500), 
	observaciones TEXT, 
	creado_en TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_contratos_valor_no_negativo CHECK (valor IS NULL OR valor >= 0), 
	CONSTRAINT ck_contratos_fechas CHECK (fecha_fin IS NULL OR fecha_inicio IS NULL OR fecha_fin >= fecha_inicio)
);
CREATE INDEX ix_contratos_cliente ON contratos (cliente);
CREATE INDEX ix_contratos_id ON contratos (id);
CREATE UNIQUE INDEX ix_contratos_numero ON contratos (numero);

CREATE TABLE herramientas (
	id SERIAL NOT NULL, 
	codigo VARCHAR(40) NOT NULL, 
	nombre VARCHAR(150) NOT NULL, 
	categoria VARCHAR(60) NOT NULL, 
	marca VARCHAR(80), 
	modelo VARCHAR(80), 
	numero_serie VARCHAR(80), 
	estado VARCHAR(30) NOT NULL, 
	ubicacion VARCHAR(120), 
	fecha_calibracion DATE, 
	proxima_calibracion DATE, 
	fuente VARCHAR(250), 
	observaciones TEXT, 
	creado_en TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_herramientas_codigo ON herramientas (codigo);
CREATE INDEX ix_herramientas_id ON herramientas (id);
CREATE INDEX ix_herramientas_nombre ON herramientas (nombre);

CREATE TABLE inventario (
	id SERIAL NOT NULL, 
	codigo VARCHAR(40) NOT NULL, 
	nombre VARCHAR(150) NOT NULL, 
	categoria VARCHAR(60) NOT NULL, 
	unidad VARCHAR(20) NOT NULL, 
	cantidad NUMERIC(14, 3) NOT NULL, 
	stock_minimo NUMERIC(14, 3) NOT NULL, 
	ubicacion VARCHAR(120), 
	proveedor VARCHAR(150), 
	costo_unitario NUMERIC(16, 2), 
	fuente VARCHAR(250), 
	observaciones TEXT, 
	actualizado_en TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_inventario_cantidad_no_negativa CHECK (cantidad >= 0), 
	CONSTRAINT ck_inventario_minimo_no_negativo CHECK (stock_minimo >= 0)
);
CREATE UNIQUE INDEX ix_inventario_codigo ON inventario (codigo);
CREATE INDEX ix_inventario_id ON inventario (id);
CREATE INDEX ix_inventario_nombre ON inventario (nombre);

CREATE TABLE usuarios (
	id SERIAL NOT NULL, 
	username VARCHAR(100) NOT NULL, 
	email VARCHAR(150) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	nombre_completo VARCHAR(150), 
	rol VARCHAR(50), 
	activo INTEGER, 
	creado_en TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_usuarios_email ON usuarios (email);
CREATE INDEX ix_usuarios_id ON usuarios (id);
CREATE UNIQUE INDEX ix_usuarios_username ON usuarios (username);

CREATE TABLE proyectos (
	id SERIAL NOT NULL, 
	titulo VARCHAR(200) NOT NULL, 
	cliente VARCHAR(150), 
	ubicacion VARCHAR(150), 
	categoria VARCHAR(100), 
	estado VARCHAR(50), 
	maquinaria VARCHAR(200), 
	descripcion TEXT, 
	imagen_url VARCHAR(500), 
	creado_por VARCHAR(100), 
	creado_en TIMESTAMP WITHOUT TIME ZONE, 
	contrato_id INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contrato_id) REFERENCES contratos (id) ON DELETE SET NULL
);
CREATE INDEX ix_proyectos_contrato_id ON proyectos (contrato_id);
CREATE INDEX ix_proyectos_id ON proyectos (id);
CREATE INDEX ix_proyectos_titulo ON proyectos (titulo);

CREATE TABLE asignaciones_herramienta (
	id SERIAL NOT NULL, 
	herramienta_id INTEGER NOT NULL, 
	proyecto_id INTEGER NOT NULL, 
	responsable VARCHAR(120), 
	fecha_salida DATE NOT NULL, 
	fecha_retorno DATE, 
	observaciones TEXT, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_asignacion_fechas CHECK (fecha_retorno IS NULL OR fecha_retorno >= fecha_salida), 
	FOREIGN KEY(herramienta_id) REFERENCES herramientas (id) ON DELETE CASCADE, 
	FOREIGN KEY(proyecto_id) REFERENCES proyectos (id) ON DELETE CASCADE
);
CREATE INDEX ix_asignaciones_herramienta_herramienta_id ON asignaciones_herramienta (herramienta_id);
CREATE INDEX ix_asignaciones_herramienta_id ON asignaciones_herramienta (id);
CREATE INDEX ix_asignaciones_herramienta_proyecto_id ON asignaciones_herramienta (proyecto_id);

CREATE TABLE movimientos_inventario (
	id SERIAL NOT NULL, 
	item_id INTEGER NOT NULL, 
	proyecto_id INTEGER, 
	tipo VARCHAR(10) NOT NULL, 
	cantidad NUMERIC(14, 3) NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	responsable VARCHAR(120), 
	observaciones TEXT, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_movimiento_tipo CHECK (tipo IN ('Entrada', 'Salida', 'Ajuste')), 
	CONSTRAINT ck_movimiento_cantidad CHECK (cantidad > 0 OR tipo = 'Ajuste'), 
	FOREIGN KEY(item_id) REFERENCES inventario (id) ON DELETE CASCADE, 
	FOREIGN KEY(proyecto_id) REFERENCES proyectos (id) ON DELETE SET NULL
);
CREATE INDEX ix_movimientos_inventario_id ON movimientos_inventario (id);
CREATE INDEX ix_movimientos_inventario_item_id ON movimientos_inventario (item_id);
CREATE INDEX ix_movimientos_inventario_proyecto_id ON movimientos_inventario (proyecto_id);

CREATE TABLE multimedia (
	id SERIAL NOT NULL, 
	proyecto_id INTEGER, 
	titulo VARCHAR(150), 
	tipo VARCHAR(50), 
	archivo_url VARCHAR(500) NOT NULL, 
	seccion VARCHAR(100), 
	subido_en TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(proyecto_id) REFERENCES proyectos (id)
);
CREATE INDEX ix_multimedia_id ON multimedia (id);

CREATE TABLE publicaciones_blog (
	id SERIAL NOT NULL, 
	proyecto_id INTEGER, 
	titulo VARCHAR(250) NOT NULL, 
	resumen VARCHAR(500), 
	contenido TEXT NOT NULL, 
	multimedia_url VARCHAR(500), 
	tipo_multimedia VARCHAR(50), 
	es_banner INTEGER, 
	categoria VARCHAR(100), 
	publicado INTEGER, 
	autor VARCHAR(100), 
	creado_en TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(proyecto_id) REFERENCES proyectos (id)
);
CREATE INDEX ix_publicaciones_blog_id ON publicaciones_blog (id);
