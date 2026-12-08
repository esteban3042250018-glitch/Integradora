# Acceso local y Correspondencia de Gmail

## Inicio de sesión local

Ejecuta una vez `database\local_auth.sql` en la base PostgreSQL compartida.
Después, desde la carpeta de la aplicación, ejecuta:

```powershell
python database\configurar_credencial_local.py
```

El programa solicita el ID del empleado y la contraseña dos veces, sin
mostrarla. La contraseña se guarda como hash PBKDF2; nunca se almacena en texto
plano. El empleado debe estar activo y asignado a un área activa.

## Gmail

1. Habilita Gmail API en Google Cloud y crea un cliente OAuth para una
   aplicación de escritorio.
2. Guarda el JSON del cliente OAuth junto a `main.py` o al ejecutable instalado
   con el nombre `gmail_oauth_client.json`. No lo agregues al repositorio.
3. Agrega estas variables a `.env` sin reemplazar las demás configuraciones:

   ```dotenv
   GMAIL_OAUTH_CLIENT_FILE=gmail_oauth_client.json
   GMAIL_ACCOUNT_EMAIL=cuenta@ejemplo.com
   ```

La aplicación solicita únicamente `gmail.readonly`. La primera autorización
abre el navegador y el token se guarda en `%LOCALAPPDATA%\GestionInstitucional`.
La bandeja de Gmail solo aparece para cuentas asignadas a Dirección,
Informática o Departamento de Servicios Administrativos y Técnicos. Los
correos de remitentes de LinkedIn se excluyen. Microsoft Word sigue siendo la
opción de edición de oficios; esta integración reemplaza únicamente el correo
de Microsoft.
