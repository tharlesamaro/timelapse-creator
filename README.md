# 🎬 Timelapse Creator

Script Python para renomear vídeos em ordem cronológica e criar um único vídeo timelapse acelerado. Desenvolvido para macOS com suporte a aceleração por hardware via **VideoToolbox** (ideal para vídeos HEVC/H.265).

---

## ✨ Funcionalidades

- Detecta e ordena vídeos automaticamente pelo timestamp no nome do arquivo
- Renomeia com prefixo sequencial (`0001_`, `0002_`, ...)
- Cria um vídeo timelapse acelerado com duração exata que você definir
- Aceleração por hardware no macOS (VideoToolbox) — muito mais rápido para HEVC
- Processamento paralelo dos vídeos
- Barra de progresso com estimativa de tempo restante

---

## 📋 Requisitos

- macOS (testado no macOS 13+)
- Python 3.9+
- FFmpeg

### Instalando o FFmpeg

```bash
brew install ffmpeg
```

> Se não tiver o Homebrew: [https://brew.sh](https://brew.sh)

---

## 🚀 Como usar

```bash
python timelapse_creator.py
```

O script vai perguntar:

1. **Pasta dos vídeos** — caminho completo ou relativo
2. **Renomear?** — adiciona prefixo sequencial por data/hora
3. **Duração final** — quantos minutos deve ter o vídeo (ex: `1` ou `3`)
4. **Onde salvar** — caminho do arquivo MP4 de saída

---

## 📁 Formatos suportados

`.ts` `.mp4` `.mov` `.mkv` `.avi` `.m4v` `.mts` `.m2ts`

---

## 🔢 Padrão de renomeação

Os vídeos são ordenados pelo timestamp embutido no nome do arquivo (formato `YYYYMMDD_HHMMSS`).

**Antes:**
```
20260308_041418_camera.ts
20260308_072546_camera.ts
20260308_091346_camera.ts
```

**Depois:**
```
0001_20260308_041418_camera.ts
0002_20260308_072546_camera.ts
0003_20260308_091346_camera.ts
```

---

## ⚙️ Configurações avançadas

Você pode ajustar as constantes no início do arquivo `timelapse_creator.py`:

| Constante | Padrão | Descrição |
|---|---|---|
| `MAX_PARALLEL_WORKERS` | `4` | Número de vídeos processados em paralelo |
| `FRAME_JPEG_QUALITY` | `3` | Qualidade dos frames (1–31, menor = melhor) |
| `OUTPUT_FILENAME` | `timelapse_output.mp4` | Nome padrão do arquivo de saída |

---

## 🍎 Nota sobre macOS e aceleração por hardware

No macOS, o script usa automaticamente a **VideoToolbox** para decodificação acelerada por hardware de vídeos HEVC (H.265). Isso pode ser **5–10× mais rápido** do que a decodificação por software, especialmente em Macs com Apple Silicon.

---

## 📝 Licença

MIT
