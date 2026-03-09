#!/usr/bin/env python3
"""
Timelapse Creator
Renomeia vídeos em ordem cronológica e cria um único vídeo acelerado.

Requisitos:
  - Python 3.9+
  - ffmpeg instalado (brew install ffmpeg)

Uso:
  python timelapse_creator.py
"""

import os
import re
import sys
import shutil
import subprocess
import concurrent.futures
import time
from pathlib import Path


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

SUPPORTED_EXTENSIONS = {".ts", ".mp4", ".mov", ".mkv", ".avi", ".m4v", ".mts", ".m2ts"}
TEMP_FRAMES_DIR_NAME = ".timelapse_frames_temp"
OUTPUT_FILENAME = "timelapse_output.mp4"
MAX_PARALLEL_WORKERS = 4
FRAME_JPEG_QUALITY = 3  # 1-31, menor = melhor qualidade


# ---------------------------------------------------------------------------
# Interface com o usuário
# ---------------------------------------------------------------------------

def print_header() -> None:
    """Exibe o cabeçalho do programa."""
    print("\n" + "=" * 55)
    print("          🎬  Timelapse Creator")
    print("=" * 55 + "\n")


def ask_video_folder() -> Path:
    """
    Solicita ao usuário o caminho da pasta com os vídeos.

    :return: Caminho validado da pasta.
    """
    while True:
        raw_path = input("📁 Caminho da pasta com os vídeos: ").strip()
        folder = Path(raw_path.strip("'\"")).expanduser().resolve()

        if folder.is_dir():
            return folder

        print(f"   ❌ Pasta não encontrada: {folder}\n")


def ask_yes_no(question: str) -> bool:
    """
    Faz uma pergunta de sim/não ao usuário.

    :param question: Pergunta a ser exibida.
    :return: True para sim, False para não.
    """
    while True:
        answer = input(f"{question} (s/n): ").strip().lower()
        if answer in ("s", "sim", "y", "yes"):
            return True
        if answer in ("n", "nao", "não", "no"):
            return False
        print("   Por favor, responda s ou n.\n")


def ask_output_duration() -> float:
    """
    Solicita a duração desejada para o vídeo final em minutos.

    :return: Duração em segundos.
    """
    while True:
        raw = input("⏱️  Duração desejada do vídeo final (em minutos, ex: 3 ou 1.5): ").strip()
        try:
            minutes = float(raw.replace(",", "."))
            if minutes > 0:
                return minutes * 60
            print("   ❌ A duração deve ser maior que zero.\n")
        except ValueError:
            print("   ❌ Valor inválido. Use números como 1, 3 ou 1.5\n")


def ask_output_path(default_folder: Path) -> Path:
    """
    Solicita o caminho de saída do vídeo final.

    :param default_folder: Pasta padrão para salvar o arquivo.
    :return: Caminho completo do arquivo de saída.
    """
    default = default_folder / OUTPUT_FILENAME
    raw = input(f"💾 Onde salvar o vídeo final? (Enter para: {default}): ").strip()

    if not raw:
        return default

    output_path = Path(raw.strip("'\"")).expanduser().resolve()

    if output_path.is_dir():
        return output_path / OUTPUT_FILENAME

    if not output_path.suffix:
        return output_path.with_suffix(".mp4")

    return output_path


# ---------------------------------------------------------------------------
# Descoberta e ordenação de vídeos
# ---------------------------------------------------------------------------

TIMESTAMP_PATTERN = re.compile(r"(\d{8}_\d{6})")


def extract_timestamp_from_filename(filename: str) -> str:
    """
    Extrai o timestamp embutido no nome do arquivo (formato YYYYMMDD_HHMMSS).
    Retorna o nome original se nenhum timestamp for encontrado.

    :param filename: Nome do arquivo.
    :return: Timestamp extraído ou nome original como fallback.
    """
    match = TIMESTAMP_PATTERN.search(filename)
    return match.group(1) if match else filename


def find_video_files(folder: Path) -> list[Path]:
    """
    Encontra e ordena os arquivos de vídeo da pasta por timestamp no nome.

    :param folder: Pasta onde procurar os vídeos.
    :return: Lista de caminhos ordenados cronologicamente.
    """
    video_files = [
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
        and not f.name.startswith(".")
        and f.name != OUTPUT_FILENAME
    ]

    video_files.sort(key=lambda f: extract_timestamp_from_filename(f.name))
    return video_files


# ---------------------------------------------------------------------------
# Renomeação de arquivos
# ---------------------------------------------------------------------------

def rename_videos_sequentially(video_files: list[Path]) -> list[Path]:
    """
    Renomeia os vídeos com prefixo sequencial baseado na ordem cronológica.
    Ex: 0001_20240308_041418_video.mp4

    :param video_files: Lista de vídeos ordenados.
    :return: Lista com os novos caminhos renomeados.
    """
    renamed_files = []

    for index, video_path in enumerate(video_files, start=1):
        filename = video_path.name

        # Remove prefixo numérico existente antes de adicionar o novo
        filename_without_prefix = re.sub(r"^\d{4}_", "", filename)
        new_name = f"{index:04d}_{filename_without_prefix}"
        new_path = video_path.parent / new_name

        if video_path != new_path:
            video_path.rename(new_path)

        renamed_files.append(new_path)

    return renamed_files


# ---------------------------------------------------------------------------
# Extração de frames
# ---------------------------------------------------------------------------

def get_video_duration(video_path: Path) -> float:
    """
    Obtém a duração de um vídeo em segundos via ffprobe.

    :param video_path: Caminho do arquivo de vídeo.
    :return: Duração em segundos.
    """
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(video_path)
        ],
        capture_output=True,
        text=True
    )
    return float(result.stdout.strip())


def get_total_duration(video_files: list[Path]) -> float:
    """
    Soma a duração total de todos os vídeos.

    :param video_files: Lista de vídeos.
    :return: Duração total em segundos.
    """
    total = sum(get_video_duration(f) for f in video_files)
    return total


def is_macos() -> bool:
    """Verifica se o sistema operacional é macOS."""
    return sys.platform == "darwin"


def build_ffmpeg_decode_args() -> list[str]:
    """
    Retorna os argumentos de decodificação para o ffmpeg.
    Usa VideoToolbox no macOS para aceleração por hardware.

    :return: Lista de argumentos ffmpeg.
    """
    if is_macos():
        return ["-hwaccel", "videotoolbox"]
    return ["-skip_frame", "noref"]


def extract_iframes_from_file(args: tuple) -> int:
    """
    Extrai I-frames (keyframes) de um arquivo de vídeo para imagens JPEG.

    :param args: Tupla com (índice do arquivo, caminho do vídeo, pasta de saída).
    :return: Número de frames extraídos.
    """
    file_index, video_path, frames_dir = args
    output_pattern = str(frames_dir / f"f{file_index:04d}_%04d.jpg")
    decode_args = build_ffmpeg_decode_args()

    cmd = (
        ["ffmpeg", "-y"]
        + decode_args
        + ["-threads", "1", "-i", str(video_path)]
        + [
            "-vf", "select='eq(pict_type,PICT_TYPE_I)',setpts=N/TB/30",
            "-vsync", "vfr",
            f"-q:v", str(FRAME_JPEG_QUALITY),
            output_pattern,
            "-nostats", "-loglevel", "error"
        ]
    )

    subprocess.run(cmd, check=True)

    extracted = list(frames_dir.glob(f"f{file_index:04d}_*.jpg"))
    return len(extracted)


def extract_all_frames(video_files: list[Path], frames_dir: Path) -> int:
    """
    Extrai I-frames de todos os vídeos em paralelo.

    :param video_files: Lista de vídeos ordenados.
    :param frames_dir: Pasta onde os frames serão salvos.
    :return: Total de frames extraídos.
    """
    total_files = len(video_files)
    completed = 0
    total_frames = 0

    args_list = [
        (index, video_path, frames_dir)
        for index, video_path in enumerate(video_files)
    ]

    print(f"\n⚙️  Extraindo frames de {total_files} vídeos ({MAX_PARALLEL_WORKERS} em paralelo)...")
    print("   Isso pode levar alguns minutos dependendo do hardware.\n")

    start_time = time.time()

    with concurrent.futures.ProcessPoolExecutor(max_workers=MAX_PARALLEL_WORKERS) as executor:
        futures = {executor.submit(extract_iframes_from_file, args): args for args in args_list}

        for future in concurrent.futures.as_completed(futures):
            n_frames = future.result()
            total_frames += n_frames
            completed += 1
            elapsed = time.time() - start_time
            estimated_total = (elapsed / completed) * total_files
            remaining = max(0, estimated_total - elapsed)
            print(
                f"   [{completed:3d}/{total_files}] "
                f"{remaining/60:.1f} min restantes — "
                f"{total_frames} frames extraídos",
                end="\r"
            )

    elapsed_total = time.time() - start_time
    print(f"\n\n✅ Extração concluída em {elapsed_total/60:.1f} minutos — {total_frames} frames no total")
    return total_frames


# ---------------------------------------------------------------------------
# Compilação do vídeo final
# ---------------------------------------------------------------------------

def build_frames_concat_file(frames_dir: Path, frame_duration: float) -> Path:
    """
    Gera o arquivo de lista de frames para o concat demuxer do ffmpeg.

    :param frames_dir: Pasta com os frames JPEG.
    :param frame_duration: Duração de cada frame em segundos.
    :return: Caminho do arquivo de lista gerado.
    """
    all_frames = sorted(frames_dir.glob("*.jpg"))
    concat_file_path = frames_dir / "frames.txt"

    with open(concat_file_path, "w") as concat_file:
        for frame_path in all_frames:
            concat_file.write(f"file '{frame_path}'\n")
            concat_file.write(f"duration {frame_duration:.6f}\n")

    return concat_file_path


def compile_frames_to_video(
    frames_dir: Path,
    total_frames: int,
    target_duration_seconds: float,
    output_path: Path
) -> None:
    """
    Compila os frames JPEG extraídos em um único vídeo MP4.

    :param frames_dir: Pasta contendo os frames JPEG.
    :param total_frames: Número total de frames disponíveis.
    :param target_duration_seconds: Duração desejada do vídeo final em segundos.
    :param output_path: Caminho do arquivo MP4 de saída.
    """
    output_fps = total_frames / target_duration_seconds
    frame_duration = 1.0 / output_fps

    print(f"\n🎞️  Compilando vídeo: {total_frames} frames a {output_fps:.2f} fps")
    print(f"   Duração alvo: {target_duration_seconds/60:.1f} minuto(s)\n")

    concat_file_path = build_frames_concat_file(frames_dir, frame_duration)

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_file_path),
        "-vsync", "cfr",
        "-r", "30",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-an",
        "-movflags", "+faststart",
        str(output_path)
    ]

    subprocess.run(cmd, check=True)


# ---------------------------------------------------------------------------
# Verificação de dependências
# ---------------------------------------------------------------------------

def check_dependencies() -> None:
    """
    Verifica se ffmpeg e ffprobe estão instalados.
    Encerra o programa com mensagem de erro se não estiverem.
    """
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            print(f"❌ '{tool}' não encontrado.")
            print("   Instale via Homebrew: brew install ffmpeg")
            sys.exit(1)


# ---------------------------------------------------------------------------
# Fluxo principal
# ---------------------------------------------------------------------------

def main() -> None:
    print_header()
    check_dependencies()

    # 1. Pasta dos vídeos
    folder = ask_video_folder()
    video_files = find_video_files(folder)

    if not video_files:
        print(f"\n❌ Nenhum vídeo encontrado em: {folder}")
        print(f"   Extensões suportadas: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")
        sys.exit(1)

    total_duration_seconds = get_total_duration(video_files)
    print(f"\n✅ {len(video_files)} vídeo(s) encontrado(s)")
    print(f"   Duração total: {total_duration_seconds/60:.1f} minutos")

    # 2. Renomear vídeos
    should_rename = ask_yes_no("\n🔄 Deseja renomear os vídeos com prefixo sequencial (0001_, 0002_...)?")
    if should_rename:
        video_files = rename_videos_sequentially(video_files)
        print(f"   ✅ {len(video_files)} vídeo(s) renomeado(s)")

    # 3. Duração do vídeo final
    print()
    target_duration = ask_output_duration()
    speed_factor = total_duration_seconds / target_duration
    print(f"   Fator de aceleração: {speed_factor:.1f}x")

    # 4. Caminho de saída
    print()
    output_path = ask_output_path(folder)

    # 5. Pasta temporária de frames
    frames_dir = folder / TEMP_FRAMES_DIR_NAME
    frames_dir.mkdir(exist_ok=True)

    try:
        # 6. Extrair frames
        total_frames = extract_all_frames(video_files, frames_dir)

        if total_frames == 0:
            print("\n❌ Nenhum frame foi extraído. Verifique os arquivos de vídeo.")
            sys.exit(1)

        # 7. Compilar vídeo final
        compile_frames_to_video(frames_dir, total_frames, target_duration, output_path)

        print(f"\n🎉 Vídeo criado com sucesso!")
        print(f"   Arquivo: {output_path}")
        print(f"   Duração: {target_duration/60:.1f} minuto(s)\n")

    finally:
        # 8. Limpeza dos frames temporários
        shutil.rmtree(frames_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
