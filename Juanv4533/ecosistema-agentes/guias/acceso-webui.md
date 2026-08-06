# Guía: Acceso a Web UI de OpenClaw-gateway

## Requisitos previos
- Windows con PowerShell (OpenSSH instalado)
- La clave SSH ya generada en `C:\Users\wilso\.ssh\openclaw`
- La clave pública ya copiada en la VM (`~/.ssh/authorized_keys`)
- VM de GCP con IP pública: `136.111.4.85`

## Paso 1: Crear el túnel SSH

Abre **PowerShell** en tu Windows y ejecuta:

```powershell
ssh -i C:\Users\wilso\.ssh\openclaw -L 18789:127.0.0.1:18789 juanvalbuena287@136.111.4.85 -N
```

**Notas:**
- La ventana se quedará "congelada" — eso significa que el túnel está activo
- No cierres esta ventana mientras uses la Web UI
- Si la sesión expira, el túnel se cierra y debes volver a ejecutarlo

## Paso 2: Abrir la Web UI

En tu navegador, abre:

```
http://127.0.0.1:18789/
```

## Paso 3: Autenticarse

La Web UI te pedirá el **Token de la puerta de enlace** (Gateway Token).

Ingresa este token:

```
eab4f5d89234e088ae05693648636bb4b4724134a885e42c
```

## Paso 4: ¡Listo!

Ya deberías ver el **panel de control del Gateway** con:
- Estado del gateway y canales conectados
- Sesiones activas
- Configuración general

---

## Para cerrar

1. Cierra la pestaña del navegador
2. En PowerShell, presiona `Ctrl+C` para terminar el túnel

## Solución de problemas

| Problema | Solución |
|---|---|
| "Connection timed out" al crear el túnel | Verifica que puedas alcanzar la IP `136.111.4.85` desde tu red. Puede necesitar VPN |
| "Permission denied (publickey)" | La clave pública no se copió bien a la VM. Revisa `~/.ssh/authorized_keys` |
| "Token inválido" | Usa exactamente el token de arriba, sin espacios extra |
| " Página no carga" | Verifica que el túnel SSH siga activo (la ventana PowerShell no debe haberse cerrado) |
| El_token no funciona más | Puede haber cambiado si se reinició el gateway. Ejecuta `cat ~/.openclaw/openclaw.json` en la VM para obtener el nuevo token |

---

> ⚠️ **Seguridad:** Este documento contiene información sensible (IP, token de acceso). Guárdalo de forma segura y no lo compartas.
