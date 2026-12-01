# Gestión Institucional — Control Documental

Aplicación de escritorio para consultar correo de Microsoft 365, reservar folios,
capturar oficios y generar PDF. La navegación entre interfaces se mantiene dentro
de una sola ventana. La numeración, los borradores, estados y rutas de PDF se
guardan en la base PostgreSQL local configurada para este equipo; la aplicación
ya no usa `documentos.json` para operar. Los PDF se generan localmente y se
guardan en la carpeta de documentos de este equipo; PostgreSQL conserva la ruta
local. Los adjuntos y documentos DOCX también permanecen en este equipo.
Los oficios se redactan en Microsoft Word de escritorio. Al sincronizar un
archivo `.docx`, la aplicación conserva
párrafos, títulos, tablas, listas anidadas, negritas, cursivas, subrayados,
tachado, subíndices, superíndices, enlaces e imágenes rasterizadas. SmartArt,
gráficos, cuadros de texto y otros objetos propios de Word sin representación
equivalente pueden simplificarse al generar el PDF. Los archivos `.doc`
heredados deben guardarse primero como `.docx`. El documento conserva el
membrete activo de `personalizacion.membrete`; guarda los cambios en Word y
pulsa **Sincronizar cambios** antes de guardar el oficio. Los PDF se generan
localmente y no se guardan como binarios en PostgreSQL.
Los borradores se respaldan automáticamente en PostgreSQL y puedes retomarlos
con **Retomar borrador**. La campana muestra avisos cuando se genera un PDF;
cada aviso se marca como leído individualmente. Las rutas de los PDF y sus
adjuntos apuntan a archivos de este equipo; avisos y borradores se guardan en
la base PostgreSQL configurada. El archivo `.docx` no se guarda en PostgreSQL;
el contenido que sí se puede recuperar allí es el último que la
aplicación guardó o sincronizó desde Word.
En **Configuración** puedes cambiar la plantilla del folio (incluidos sus
dígitos, fuente y tamaño), consultar el siguiente consecutivo y registrar un
reinicio sin borrar su historial. También puedes consultar, reemplazar o
desactivar el membrete activo; puedes arrastrar una imagen a la vista previa,
revisarla y confirmarla antes de aplicarla. El archivo de imagen original no
se modifica. Los bloques del formato de folio se separan automáticamente con
un guion; los separadores antiguos se normalizan al cargar el formato. Si
`tkinterdnd2` no está disponible, Configuración sigue abriendo y puedes usar
el botón para seleccionar la imagen; instala los requisitos y reinicia la
aplicación para habilitar arrastrar y soltar.

## Requisitos

- Python 3.10 o posterior.
- Las dependencias listadas en `requirements.txt`.
- Microsoft Word de escritorio instalado si se usará esa opción.
- Una aplicación de Microsoft Entra configurada como cliente público y con los
  permisos de Microsoft Graph que solicita el inicio de sesión.

## Configuración

1. Instala las dependencias:

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. Verifica que `.env` contenga `MICROSOFT_AUTH_API` con el ID de cliente de la
   aplicación de Microsoft Entra. Si `.env` no existe, créalo a partir de
   `.env.example`.
3. Configura `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`,
   `POSTGRES_PASSWORD` y `POSTGRES_DB` en `.env`.
4. Apunta esas variables a la base PostgreSQL local de este equipo, que debe
   tener previamente los esquemas `correspondencia` y `personalizacion`.
   Las reservas se coordinan en `personalizacion.configuracion_folios`; solo
   se comparten entre equipos que apunten a la misma base.
   La aplicación solo se conecta y consulta/modifica esa base; no ejecuta ni
   instala archivos SQL.
5. Ejecuta una vez `database\notifications.sql` contra esa base para crear las
   tablas de avisos si aún no existen. `CVDR_MAILBOX_EMAIL` selecciona un buzón
   compartido y requiere el permiso delegado `Mail.ReadWrite.Shared`.
   Microsoft Entra debe permitir `Mail.ReadWrite`, que se usa para marcar un
   mensaje como leído al abrir sus detalles;
   `CVDR_MAX_MESSAGES` limita la consulta (300 por defecto, máximo 1000), y
   `CVDR_FOLIO_REGEX` permite adaptar la detección de folios. El dashboard
   muestra solo los mensajes cuyo asunto contiene un folio reconocido con el
   formato actual o uno guardado en el historial; sus contadores reflejan la
   cantidad de resultados encontrados, no el límite máximo de consulta.
6. Ejecuta `database\personalizacion.sql` para habilitar el historial de
   configuración de folios, asegurar que solo haya un membrete activo y
   registrar los valores predeterminados si aún no existen. Solo modifica el
   esquema `personalizacion`; no altera `correspondencia`.
7. Asegúrate de que la base local tenga el esquema de correspondencia usado por
   el catálogo de áreas, empleados, estados de oficios, aprobaciones y acuses.
   `database\correspondencia.sql` incluye la tabla de borradores que usa la
   aplicación; la aplicación no ejecuta scripts SQL automáticamente.
   Para importar rutas del historial local, ejecuta una vez desde `codigo_local`:

   ```powershell
   python database\migrar_documentos_json.py
   ```

   La importación es idempotente, no borra el JSON y solo actualiza rutas de
   archivos PDF existentes cuyos folios ya estén en `oficios_envio`.
La carpeta local de trabajo se crea automáticamente. Para usar otra
ubicación, establece `GESTION_INSTITUCIONAL_DOCUMENTS_DIR` en `.env`.
El **Dashboard** institucional resume los oficios activos por estado vigente
y permite consultar archivos e historial. **Enviados** muestra los oficios de
las áreas asignadas al usuario, permite registrar aprobaciones y acuses, y
gestionar los estados; las cuentas con permiso pueden administrar áreas y
usuarios desde **Áreas y usuarios**.

Para probar la recuperación, inicia sesión, crea un documento y empieza a
capturar sus datos. La aplicación los respalda después de una pausa breve y
sincroniza el contenido de Word al pulsar **Sincronizar cambios**. Si se cierra
inesperadamente, vuelve a iniciar sesión con la misma cuenta en esta
computadora y pulsa **Retomar borrador**. Los cambios de Word que no se guardaron
con Ctrl+S y no se sincronizaron con la aplicación no pueden garantizarse.
Los avisos y borradores de esta instalación se guardan en la base PostgreSQL
local; los documentos se mantienen en el almacenamiento de este equipo.

La primera autenticación crea una caché local de Microsoft en
`token_cache.bin`. No compartas ni agregues esa caché a Git.

## Ejecución

Abre la carpeta `codigo_local` en Visual Studio Code, selecciona el intérprete de
Python del proyecto e instala sus dependencias:

```powershell
python -m pip install -r requirements.txt
```

Después abre `main.py` y pulsa **F5** con la configuración
**Gestión Institucional (Python)**. También puedes ejecutarlo desde la terminal
integrada con `python main.py`.

El contenido del oficio, estado y metadatos de PDF se guardan en PostgreSQL;
los archivos PDF/DOCX permanecen en el almacenamiento local. La aplicación
usa las tablas `correspondencia.borradores`,
`correspondencia.folios_anuales`, `correspondencia.notificaciones`,
`correspondencia.notificaciones_leidas` y los catálogos de membrete y folios
definidos en el esquema PostgreSQL completo. No requiere tablas `asuntos` ni
`oficios_documentos`.
