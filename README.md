# Vestigo

## Django secret key

Set `DJANGO_SECRET_KEY` in the environment before running Django commands. Do
not commit the secret key.

In PowerShell, set it for the current terminal session with:

```powershell
$env:DJANGO_SECRET_KEY = "your-generated-secret-key"
```

Then run the application from the `vest` directory:

```powershell
python manage.py runserver
```
