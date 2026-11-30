# Protocolo de validación integral (Objetivo específico 5)

Todos los resultados se calculan con scripts reproducibles a partir de archivos
de datos que se conservan como evidencia. No se escriben resultados a mano.

## 1. Precisión de recuperación del asistente Equi

1. Un ingeniero de Equigrup revisa `recuperacion/conjunto_referencia.json`: para cada
   pregunta confirma que los documentos indicados contienen la respuesta, corrige lo
   necesario y marca `"validado": true` y su nombre en `"validado_por"`.
2. Con la base vectorial construida (scripts de `app/rag/`), ejecute:
   `python evaluacion/recuperacion/evaluar_recuperacion.py --solo-validados`
3. El script guarda en `recuperacion/resultados/` el detalle por pregunta (CSV), el
   resumen (JSON) y la tabla Markdown que se copia al informe.

## 2. Usabilidad (SUS)

1. Imprima `sus/Formulario_SUS_Equigrup.docx`. Cada participante realiza primero las
   tareas del guion (Apéndice A del informe) y luego diligencia y firma el formulario.
2. Transcriba las respuestas, sin modificarlas, en `sus/respuestas_sus.csv`
   (una fila por participante; `ejemplo_formato_sus.csv` muestra el formato).
3. Ejecute `python evaluacion/sus/calcular_sus.py`. Conserve los formularios firmados
   y los archivos de `sus/resultados/` como soporte auditable.

## 3. Eficiencia: proceso anterior frente al sistema nuevo

1. Las tareas están definidas en `eficiencia/tareas_benchmark.csv`.
2. **Proceso anterior:** un integrante del personal realiza cada tarea como se hacía
   antes (carpetas, llamadas, hojas de control) mientras otra persona cronometra desde
   la solicitud hasta obtener la respuesta y cuenta los pasos. Se registra en
   `eficiencia/mediciones.csv` con `metodo = Anterior` (mínimo 5 repeticiones por tarea).
3. **Sistema nuevo:** se repite la tarea en la plataforma y se registra con
   `metodo = Nuevo`. Las tareas que se resuelven por el chat se pueden medir de forma
   automática con `python evaluacion/eficiencia/medir_sistema_nuevo.py --usuario <admin>`.
4. Ejecute `python evaluacion/eficiencia/analizar_eficiencia.py` para obtener la
   reducción de tiempo y de pasos por tarea (con prueba U de Mann-Whitney si hay al
   menos 5 mediciones por método).
