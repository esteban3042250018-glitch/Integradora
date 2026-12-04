# Gestión Institucional – Sistema de Control de Correspondencia (CVDR Durango)

Proyecto integrador de **Programación Orientada a Objetos** – Universidad Tecnológica de Durango.
Aplicación de escritorio en Python (arquitectura MVC) para reservar folios únicos, redactar oficios en
Microsoft Word, generar el PDF con el membrete institucional, dar seguimiento al estado del oficio
(Creado → Aprobado → Enviado → Acusado), generar reportes ZIP y consultar la correspondencia recibida
(Gmail, solo lectura).

## Equipo Halcones Dev.

| Integrante | Rol |
|---|---|
| Aguirre Aguilar Esteban | Desarrollador Backend |
| Cruz Rodríguez Jaime | Desarrollador Backend |
| Flores Castro Omar Gabriel | Desarrollador Front-End |
| Guzmán Aguirre Ana Sofía | Desarrollador Front-End |
| Ramírez Ramos Juan Fernando | Desarrollador Backend |

**Instructor:** Ing. Pedro Said Vara Chacón · **Grupo:** 4B BIS

## Prerrequisitos

| Requisito | Detalle |
|---|---|
| Sistema operativo | Windows (la edición de oficios usa Word de escritorio mediante `pywin32`) |
| Microsoft Word | Instalado en el equipo cliente |
| Python | **3.14** (versión con la que se desarrolló y probó) |
| PostgreSQL | Servidor accesible desde el equipo (se usa PostgreSQL con autorización del instructor) |
| Servidor SFTP | Para publicar los DOCX/PDF (ver `SFTP_SETUP.md`) |
| Cuenta de Google | Opcional, solo para la bandeja de Correspondencia (ver `GMAIL_SETUP.md`) |

Librerías de Python (se instalan con `requirements.txt`): `customtkinter`, `Pillow`, `python-decouple`,
`pg8000` (conector de PostgreSQL), `paramiko` (SFTP), `google-api-python-client`, `google-auth-oauthlib`,
`python-docx`, `reportlab`, `tkinterdnd2` y `pywin32`.

## Instalación paso a paso

```powershell
# 1. Clonar el repositorio
git clone https://github.com/esteban3042250018-glitch/Integradora.git
cd Integradora

# 2. Crear y activar un entorno virtual
python -m venv venv
venv\Scripts\activate

# 3. Instalar dependencias
pip install -r requirements.txt
```

## Base de datos (PostgreSQL)

1. Crear la base de datos vacía:

   ```powershell
   psql -h localhost -U postgres -c "CREATE DATABASE correspondencia_cvdr;"
   ```

2. Cargar la estructura de tablas y los datos iniciales (esquemas `correspondencia` y `personalizacion`):

   ```powershell
   psql -h localhost -U postgres -d correspondencia_cvdr -f database/estructura.sql
   ```

3. Crear la contraseña del usuario administrador de demostración (ID 1, correo `admin@demo.local`).
   El programa pide la contraseña (mínimo 12 caracteres) sin mostrarla:

   ```powershell
   python database\configurar_credencial_local.py
   ```

   Para entrar a la aplicación se usa `admin@demo.local` y la contraseña que se acaba de crear.

> El sistema **no elimina información**: las bajas de áreas y usuarios son lógicas (`activo = FALSE`).

## Configuración (`.env`)

Crear un archivo `.env` junto a `main.py` (no se sube al repositorio):

```dotenv
# PostgreSQL
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=correspondencia_cvdr
POSTGRES_USER=postgres
POSTGRES_PASSWORD=su_contraseña
POSTGRES_SSLMODE=disable        # usar "require" si el servidor tiene SSL

# SFTP (servidor de archivos)
SFTP_HOST=direccion-del-servidor
SFTP_PORT=22
SFTP_USER=usuario_sftp
SFTP_PASSWORD=contraseña_sftp
SFTP_REMOTE_DIR=/ruta/absoluta/oficios
SFTP_REMOTE_DIR_APROBADO=/ruta/documentos_aprobado
SFTP_REMOTE_DIR_ENVIADO=/ruta/documentos_enviado
SFTP_REMOTE_DIR_ACUSE=/ruta/documentos_acuse
SFTP_HOST_KEY_FINGERPRINT=SHA256:huella_del_servidor

# Gmail (opcional)
GMAIL_ACCOUNT_EMAIL=cuenta@ejemplo.com
GMAIL_OAUTH_CLIENT_FILE=gmail_oauth_client.json
```

- **Huella del servidor SFTP:** identifica al servidor para que la aplicación rechace conexiones a un
  equipo falso. Se obtiene en el servidor (Linux) con
  `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. Más detalle en `SFTP_SETUP.md`.
- **Gmail:** requiere un cliente OAuth de escritorio de Google Cloud guardado como
  `gmail_oauth_client.json`; la primera vez se abre el navegador para autorizar. Ver `GMAIL_SETUP.md`.

## Ejecutar la aplicación

```powershell
venv\Scripts\activate
python main.py
```

## Pruebas automatizadas

```powershell
python -m unittest discover -s tests
```

(14 módulos de prueba con `unittest`; no se conectan al servidor real.)

## Estructura del proyecto (MVC)

```
main.py          Controlador principal (navegación y permisos por pantalla)
model/           Entidades, reglas de negocio, acceso a PostgreSQL y Gmail
views/           Interfaz gráfica (CustomTkinter)
controller/      Word, PDF, SFTP, reportes y configuración
database/        Scripts SQL y utilidad de credenciales
tests/           Pruebas unitarias
```

## Documentación

La documentación final del proyecto (diagramas UML, arquitectura, base de datos y manual de usuario)
se entrega en el archivo PDF correspondiente.
