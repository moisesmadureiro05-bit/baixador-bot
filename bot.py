"""
Bot baixador de vídeos para Telegram
- Recebe um link (YouTube, Instagram, TikTok, X, etc.), baixa com yt-dlp e devolve o vídeo.
- Funciona em modo webhook (Render grátis) ou polling (se WEBHOOK_URL não for definido).
"""
import asyncio
import logging
import os
import re
import shutil
import tempfile
from pathlib import Path

import yt_dlp
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("bot")

TOKEN = os.environ["BOT_TOKEN"]                      # token do @BotFather
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")      # ex.: https://meu-bot.onrender.com
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET")    # qualquer senha (letras/números)
PORT = int(os.environ.get("PORT", "8080"))
ALLOWED = {int(x) for x in os.environ.get("ALLOWED_USERS", "").split(",") if x.strip()}
MAX_MB = 49                                          # limite do Telegram para bots: 50 MB
URL_RE = re.compile(r"https?://\S+")


def baixar(url: str, pasta: str):
    """Baixa o vídeo (até 720p, mp4) e retorna (caminho, título)."""
    opts = {
        "outtmpl": str(Path(pasta) / "%(title).80s.%(ext)s"),
        "format": "b[ext=mp4][height<=720]/bv*[height<=720]+ba/b[height<=720]/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "max_filesize": MAX_MB * 1024 * 1024,
    }
    cookies = os.environ.get("COOKIES_FILE")
    if cookies and Path(cookies).exists():
        opts["cookiefile"] = cookies
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    arquivos = sorted(Path(pasta).iterdir(), key=lambda p: p.stat().st_size, reverse=True)
    return (arquivos[0] if arquivos else None), (info or {}).get("title", "vídeo")


def autorizado(update: Update) -> bool:
    return not ALLOWED or update.effective_user.id in ALLOWED


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Me mande o link de um vídeo (YouTube, Instagram, TikTok, X...) que eu te devolvo o arquivo.\n"
        "Limite: 50 MB por vídeo. /id mostra seu ID."
    )


async def meu_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Seu ID: {update.effective_user.id}")


async def link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not autorizado(update):
        await update.message.reply_text("🔒 Bot privado.")
        return
    m = URL_RE.search(update.message.text or "")
    if not m:
        await update.message.reply_text("Mande um link começando com http(s)://")
        return

    status = await update.message.reply_text("⏬ Baixando...")
    pasta = tempfile.mkdtemp()
    try:
        arquivo, titulo = await asyncio.to_thread(baixar, m.group(0), pasta)
        if not arquivo or not arquivo.exists():
            await status.edit_text("❌ Vídeo maior que 50 MB ou indisponível.")
            return
        tamanho = arquivo.stat().st_size / 1024 / 1024
        if tamanho > MAX_MB:
            await status.edit_text(f"❌ Vídeo tem {tamanho:.0f} MB — o Telegram só aceita até 50 MB de bots.")
            return
        await status.edit_text(f"📤 Enviando ({tamanho:.1f} MB)...")
        with open(arquivo, "rb") as f:
            await update.message.reply_video(
                f, caption=titulo[:1000], supports_streaming=True,
                read_timeout=180, write_timeout=180,
            )
        await status.delete()
    except Exception as e:
        log.exception("Erro ao baixar")
        await status.edit_text(f"❌ Não consegui baixar.\n{str(e)[:300]}")
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def main():
    app = Application.builder().token(TOKEN).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("id", meu_id))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, link))

    if WEBHOOK_URL:
        app.run_webhook(
            listen="0.0.0.0", port=PORT, url_path="telegram",
            webhook_url=f"{WEBHOOK_URL.rstrip('/')}/telegram",
            secret_token=WEBHOOK_SECRET,
        )
    else:
        app.run_polling()


if __name__ == "__main__":
    main()
