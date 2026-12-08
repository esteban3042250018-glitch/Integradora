# Configuración de PostgreSQL y SFTP

La aplicación usa PostgreSQL para los datos compartidos y SFTP para publicar
documentos Word, PDF y adjuntos en el servidor. Agrega estos valores al `.env`
junto a `main.py` o al ejecutable instalado; no reemplaces las demás variables
existentes:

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
```

Solicita los datos de conexión y la huella de clave del servidor al
administrador. Verifica la huella por un canal confiable antes de agregarla:
la aplicación rechaza conexiones cuando la clave del servidor no coincide.
La huella puede estar en formato OpenSSH `SHA256:...` o MD5 hexadecimal
separado por dos puntos.

Los archivos principales se publican en `SFTP_REMOTE_DIR` mientras el oficio
está en estado Creado. Al aprobarlo y enviarlo, se trasladan a las carpetas
configuradas para esos estados. Al registrar el acuse, el oficio principal
permanece en Enviado y solo el comprobante se guarda en la carpeta de Acuse.
Los adjuntos de aprobación, acuse y envío también se guardan en sus carpetas
correspondientes, por defecto en
`/var/www/documentos_aprobado`, `/var/www/documentos_acuse` y
`/var/www/documentos_enviado`. Si el administrador usa otras rutas, configúralas:

```dotenv
SFTP_REMOTE_DIR_APROBADO=/ruta/documentos_aprobado
SFTP_REMOTE_DIR_ACUSE=/ruta/documentos_acuse
SFTP_REMOTE_DIR_ENVIADO=/ruta/documentos_enviado
```

La cuenta SFTP necesita permisos de lectura y escritura en todas las carpetas
configuradas. No se realiza una conexión real al servidor durante las pruebas
del proyecto.
