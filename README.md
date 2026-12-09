# Gestión Institucional — Control Documental

Aplicación de escritorio para administrar folios y oficios institucionales.
Permite redactar documentos en Microsoft Word, generar PDF y dar seguimiento a
los estados del oficio desde una misma interfaz.

## Funciones

- Inicio de sesión con correo institucional y contraseña local.
- Reserva de folios y recuperación de borradores.
- Edición del oficio en Microsoft Word y sincronización de los cambios con la
  aplicación.
- Generación y publicación de documentos y adjuntos en el servidor SFTP.
- Consulta de oficios, historial de estados, reportes y notificaciones.
- Administración de áreas, usuarios y permisos según las asignaciones activas.
- Integración opcional de solo lectura con Gmail.

## Requisitos

- Windows para el flujo completo de edición en Microsoft Word.
- Python 3.10 o posterior.
- Microsoft Word de escritorio.
- Acceso a la instancia PostgreSQL institucional y al servidor SFTP.
- Google Cloud y credenciales OAuth de escritorio si se habilita Gmail.

La aplicación depende de la disponibilidad de los datos, estructuras y permisos
que necesita cada módulo en el servidor PostgreSQL. Confirma con la persona
responsable de la base qué funciones están listas para usarse; este proyecto no
configura ni completa automáticamente el entorno de la base.

## Instalación y configuración

Desde PowerShell, en la carpeta del proyecto:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Crea un archivo `.env` junto a `main.py` con los datos proporcionados por el
administrador. No uses valores reales en el repositorio:

```dotenv
POSTGRES_HOST=nombre-o-direccion-del-servidor
POSTGRES_PORT=5432
POSTGRES_DB=nombre_de_la_base
POSTGRES_USER=usuario
POSTGRES_PASSWORD=contraseña
POSTGRES_SSLMODE=require

SFTP_HOST=nombre-o-direccion-del-servidor
SFTP_PORT=22
SFTP_USER=usuario_sftp
SFTP_PASSWORD=contraseña_sftp
SFTP_REMOTE_DIR=/ruta/absoluta/oficios
SFTP_HOST_KEY_FINGERPRINT=SHA256:huella_verificada
SFTP_REMOTE_DIR_APROBADO=/ruta/documentos_aprobado
SFTP_REMOTE_DIR_ACUSE=/ruta/documentos_acuse
SFTP_REMOTE_DIR_ENVIADO=/ruta/documentos_enviado
```

Verifica la huella del servidor SFTP por un canal confiable antes de usarla.
Consulta [SFTP_SETUP.md](SFTP_SETUP.md) para los detalles de conexión y
almacenamiento.

Para habilitar Gmail, configura un cliente OAuth de escritorio y las variables
indicadas en [GMAIL_SETUP.md](GMAIL_SETUP.md). El archivo de credenciales OAuth
y el token son privados: no los subas al repositorio.

## Ejecución

Con el entorno virtual activado, inicia la aplicación:

```powershell
python main.py
```

Microsoft Word debe estar instalado para abrir y editar los oficios. La
aplicación guarda la configuración de conexión en `.env`; en esta versión de
escritorio, PostgreSQL y SFTP se utilizan mediante conexiones directas, no a
través de una API REST.

## Pruebas

Desde la carpeta del proyecto:

```powershell
python -m unittest discover -s tests
```

Las pruebas automatizadas no requieren conectarse a los servidores reales.
