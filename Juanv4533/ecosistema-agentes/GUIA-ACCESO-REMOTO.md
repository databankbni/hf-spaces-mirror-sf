# 🔑 Guía: Acceso a OpenClaw Web UI desde cualquier red

## Problema
El ISP en Colombia bloquea el tráfico saliente a Google Cloud. No funciona SSH directo (ni ping, ni puerto 22, ni 2222).

## Solución: Túnel IAP de Google Cloud

---

### PASO 1: En Windows (una sola vez)

Instalar gcloud CLI:
```
winget install Google.CloudSDK
```

Autenticar:
```
gcloud auth login
```

Configurar proyecto:
```
gcloud config set project gen-lang-client-0871919906
gcloud config set compute/region us-central1
gcloud config set compute/zone us-central1-a
```

---

### PASO 2: En la consola de GCP (después de cada reinicio de VM)

Verificar que OpenClaw escucha en todas las interfaces:
```bash
openclaw config set gateway.bind lan
openclaw gateway restart
```

Conectar por la consola web de GCP (botón SSH en Compute Engine) y ejecutar esos dos comandos.

---

### PASO 3: En Windows (cada vez que quieras usar OpenClaw)

Crear el túnel IAP:
```
gcloud compute start-iap-tunnel servidor-openclaw-agentes 18789 --local-host-port=localhost:18789 --zone=us-central1-a
```

Abrir navegador:
```
http://localhost:18789
```

---

## Verificación rápida

| Qué | Comando | Valor esperado |
|-----|---------|----------------|
| OpenClaw escuchando | `ss -tlnp \| grep 18789` (en VM) | `0.0.0.0:18789` |
| Bind correcto | `openclaw config get gateway.bind` (en VM) | `lan` |
| API IAP | `gcloud services list --enabled` (en Windows) | `iap.googleapis.com` |
| Rol IAP | IAM en GCP Console | `IAP-secured Tunnel User` |
| Firewall | VPC → Firewall en GCP | `allow-iap-openclaw` → `tcp:18789` desde `35.235.240.0/20` |

---

## Troubleshooting

- **"failed to connect to backend"** → Verificar que `gateway.bind` sea `lan` y reiniciar OpenClaw
- **"Permission denied" en gcloud** → Verificar roles IAM (`iap.tunnelResourceAccessor` + `compute.instanceAdmin.v1`)
- **Timeout en túnel IAP** → Verificar regla de firewall para puerto 18789 desde `35.235.240.0/20`
- **No se abre el navegador** → Verificar que el túnel esté activo (debe decir "Listening on port [18789]")
