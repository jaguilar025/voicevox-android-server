# VOICEVOX en Android con Termux

![VOICEVOX](https://i.ytimg.com/vi/gKEGb7f-iGU/hq720.jpg)

Guía completa para correr VOICEVOX Engine como servidor TTS 24/7 en un teléfono Android, accesible desde cualquier equipo en red local o desde internet mediante un túnel ngrok.

---

## Teléfono de prueba

- Realme GT Master Edition
- Snapdragon 778G
- 8 GB RAM
- 256 GB almacenamiento
- Root no necesario
- Formateo no necesario

---

## Arquitectura general

```
[Cliente: Next.js / curl / cualquier app]
        |
        | HTTPS
        v
[ngrok túnel] ← internet o red local
        |
        v
[server.py — puerto 8000] ← Termux nativo (Android)
        |
        | HTTP localhost:50021
        v
[VOICEVOX Engine] ← proot-distro Ubuntu (dentro de Termux)
```

- El engine de VOICEVOX corre dentro de un entorno Ubuntu emulado via proot-distro.
- server.py actúa como proxy HTTP con autenticación, caché y control de concurrencia.
- ngrok expone el servidor al exterior mediante un túnel HTTPS con dominio fijo gratuito.

---

## Requisitos

- Android 8 o superior (ARM64 / aarch64)
- Al menos 4 GB de RAM (6 GB recomendado)
- Al menos 5 GB de almacenamiento libre
- Termux instalado desde **F-Droid** (no desde Play Store, esa versión está desactualizada)
- Cuenta gratuita en [ngrok.com](https://ngrok.com)

---

## Parte 1 — Instalar Termux y proot-distro

Instalar Termux desde F-Droid.
(Se aconseja deshabilitar Play protect en Google Play para permitir instalación)
Una vez abierto:

```bash
pkg update && pkg upgrade
pkg install proot-distro curl wget unzip
```

Instalar Ubuntu dentro de Termux:

```bash
proot-distro install ubuntu
```

Entrar a Ubuntu:

```bash
proot-distro login ubuntu
```

Dentro de Ubuntu, instalar dependencias:

```bash
apt update && apt upgrade -y
apt install -y p7zip-full curl wget unzip python3 python3-pip
```

---

## Parte 2 — Instalar VOICEVOX Engine

Dentro de proot Ubuntu, descargar el engine para Linux ARM64:

```bash
cd ~
wget https://github.com/VOICEVOX/voicevox_engine/releases/download/0.25.2/voicevox_engine-linux-cpu-arm64-0.25.2.7z.001
```

> Si la descarga se interrumpe, usar `-c` para reanudar:
> ```bash
> wget -c https://github.com/VOICEVOX/voicevox_engine/releases/download/0.25.2/voicevox_engine-linux-cpu-arm64-0.25.2.7z.001
> ```

Extraer el archivo (1.7 GB comprimido, ~2.2 GB extraído):

```bash
7z x voicevox_engine-linux-cpu-arm64-0.25.2.7z.001
```

Dar permisos y probar:

```bash
cd linux-cpu-arm64
chmod +x run
./run --host 0.0.0.0 --port 50021
```

Verificar desde otra sesión de Termux:

```bash
curl http://localhost:50021/version
# Debe responder: "0.25.2"
```

Liberar espacio eliminando el archivo descargado:

```bash
cd ~
rm voicevox_engine-linux-cpu-arm64-0.25.2.7z.001
```

---

## Parte 3 — Instalar ngrok

El túnel ngrok es necesario cuando el cliente (Next.js u otra app) corre fuera de la red local. Permite exponer el servidor del teléfono al internet con una URL HTTPS fija y gratuita.

> **Nota:** ngrok no conecta correctamente desde Termux nativo por un problema de resolución DNS en Android (`connect.ngrok-agent.com` no resuelve). Por esa razón se instala y corre desde dentro de proot Ubuntu, donde la red funciona sin restricciones.

Dentro de proot Ubuntu:

```bash
cd ~
curl -o ngrok.zip https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-arm64.zip
unzip ngrok.zip
```

Conectar con la cuenta de ngrok (el authtoken se obtiene en https://dashboard.ngrok.com/get-started/your-authtoken):

```bash
./ngrok config add-authtoken TU_AUTHTOKEN
```

El dominio fijo gratuito se obtiene en https://dashboard.ngrok.com/domains y tiene el formato:

```
algo-algo-algo.ngrok-free.dev
```

---

## Parte 4 — server.py

server.py es un servidor HTTP en Python que corre en Termux nativo (puerto 8000) y actúa como intermediario entre los clientes y VOICEVOX Engine. Incluye:

- Autenticación por Bearer token
- Caché de archivos WAV por hash de texto+speaker
- Control de concurrencia (lock) para evitar requests paralelos
- Endpoints de gestión del caché

Ubicación: `~/tts-node/server.py`

Ver archivo `server.py` adjunto para el código completo.

### Endpoints

| Método | Endpoint | Auth | Descripción |
|---|---|---|---|
| GET | `/health` | No | Estado del servidor |
| GET | `/cache/stats` | Sí | Archivos en caché y tamaño en MB |
| POST | `/tts` | Sí | Sintetizar texto a WAV |
| POST | `/cache/clear` | Sí | Eliminar todos los archivos de caché |

### Configuración en server.py

```python
VOICEVOX_URL = "http://localhost:50021"  # Engine corre en proot, visible desde Termux
SECRET_TOKEN = "tu-token-secreto"        # Cambiar por un token seguro
CACHE_DIR = "/data/data/com.termux/files/home/tts-cache"
```

Generar un token seguro:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

### Ejemplo de request

```bash
curl -X POST https://tu-dominio.ngrok-free.dev/tts \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer tu-token-secreto" \
  -H "ngrok-skip-browser-warning: true" \
  -d '{"text": "こんにちは", "speaker": 1}' \
  --output salida.wav
```

---

## Parte 5 — Script de inicio

Se creó un script manual para levantar todos los servicios de una vez. No se usa Termux:Boot para evitar complicaciones con procesos bloqueantes en el arranque automático.

Ubicación: `~/start-voicevox.sh`

```bash
#!/data/data/com.termux/files/usr/bin/bash

termux-wake-lock

# 1. VOICEVOX Engine en proot Ubuntu
proot-distro login ubuntu -- bash -c "
  cd ~/linux-cpu-arm64 && ./run --host 0.0.0.0 --port 50021
" &

# 2. Esperar que el engine arranque completamente
sleep 20

# 3. server.py en Termux nativo
python3 ~/tts-node/server.py &

# 4. ngrok en proot Ubuntu
proot-distro login ubuntu -- bash -c "
  cd ~ && ./ngrok http --url=tu-dominio.ngrok-free.dev 8000
" &
```

Dar permisos:

```bash
chmod +x ~/start-voicevox.sh
```

### Cómo iniciar después de reiniciar el teléfono

1. Abrir Termux
2. Ejecutar el script:

```bash
bash ~/start-voicevox.sh
```

3. El script se queda corriendo mostrando los logs del engine. Abrir una segunda sesión deslizando desde la izquierda → New Session para seguir usando Termux.

4. Después de ~30 segundos verificar que todo está activo:

```bash
curl https://tu-dominio.ngrok-free.dev/health -H "ngrok-skip-browser-warning: true"
# Debe responder: ok
```

### Cómo detener todo

```bash
pkill -f server.py
pkill -f ngrok
pkill -f "./run"
pkill -f "voicevox_engine"
```

---

## Parte 6 — Integración con Next.js

### Variables de entorno

```env
VOICEVOX_URL=https://tu-dominio.ngrok-free.dev
VOICEVOX_TOKEN=tu-token-secreto
```

Para uso en red local (Tauri u otra app en la misma red), no se necesita ngrok ni server.py:

```env
VOICEVOX_URL=http://192.168.0.40:50021
```

### Headers requeridos

Todas las llamadas a través de ngrok requieren el header `ngrok-skip-browser-warning` para evitar la página de advertencia de ngrok.

### Route de síntesis (App Router)

```typescript
import { NextRequest, NextResponse } from 'next/server'
import axios from 'axios'

const HEADERS = {
  'ngrok-skip-browser-warning': 'true',
  'Authorization': `Bearer ${process.env.VOICEVOX_TOKEN}`
}

export async function POST(req: NextRequest) {
  try {
    const { text, speaker } = await req.json()

    const responseSynthesis = await axios.post(
      `${process.env.VOICEVOX_URL}/tts`,
      { text, speaker },
      {
        responseType: 'arraybuffer',
        headers: { ...HEADERS, 'Content-Type': 'application/json' }
      }
    )

    const base64Data = Buffer.from(responseSynthesis.data, 'binary').toString('base64')
    return NextResponse.json({ response: base64Data })

  } catch (error) {
    console.log('error', error)
    return NextResponse.json({ error: 'Error al sintetizar voz' }, { status: 500 })
  }
}
```

### Health check

```typescript
import { NextResponse } from 'next/server'
import axios from 'axios'

export async function GET() {
  try {
    await axios.get(`${process.env.VOICEVOX_URL}/health`, {
      headers: { 'ngrok-skip-browser-warning': 'true' }
    })
    return NextResponse.json({ status: 'ok' })
  } catch (error) {
    return NextResponse.json({ status: 'error' }, { status: 500 })
  }
}
```

---

## Consideraciones para uso 24/7

- Conectar el teléfono al cargador permanentemente.
- En Ajustes → Batería: desactivar optimización de batería para Termux.
- Asignar IP fija al teléfono desde el router por dirección MAC para que la IP local no cambie.
- El dominio de ngrok es fijo y gratuito, no cambia entre reinicios.
- El caché de audio se acumula en `~/tts-cache/`. Usar `/cache/stats` para monitorear el tamaño y `/cache/clear` para limpiar si es necesario.

---

## Speakers disponibles

Ver todos los personajes y sus IDs directamente en red local:

```bash
curl http://192.168.0.40:50021/speakers | python3 -m json.tool | grep -E '"name"|"id"'
```

---

## Notas técnicas

- El engine de VOICEVOX corre en modo CPU (sin GPU). Una síntesis típica tarda 1-4 segundos en ARM64. Con caché, las palabras ya generadas se sirven instantáneamente.
- proot-distro crea un entorno Linux completo sin necesidad de root. El engine ve el sistema de archivos de Ubuntu pero comparte la red con Termux nativo, por eso `localhost:50021` es accesible desde ambos lados.
- ngrok corre dentro de proot Ubuntu porque Android bloquea la resolución DNS de Termux nativo hacia los servidores de ngrok (`connect.ngrok-agent.com`).
- El lock en server.py previene requests paralelos ya que el engine en CPU no puede procesar múltiples síntesis simultáneamente de forma eficiente.