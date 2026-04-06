import os
import re
import asyncio
import logging
from datetime import datetime, timedelta
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from scraper import scrape_mercadolivre, scrape_shopee
from formatter import format_offer
from queue_manager import add_to_queue, get_next, queue_size, clear_queue, list_queue
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN  = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
ADMIN_ID   = int(os.environ["ADMIN_ID"])

INTERVAL_HOURS = 3

next_post_time: datetime = datetime.now()

# ─────────────────────────────────────────────
# SCHEDULER
# ─────────────────────────────────────────────

async def scheduler(app: Application):
    global next_post_time
    next_post_time = datetime.now()

    while True:
        now = datetime.now()

        if now >= next_post_time:
            item = get_next()

            if item:
                try:
                    message, photo_url = format_offer(item)

                    if photo_url:
                        await app.bot.send_photo(
                            chat_id=CHANNEL_ID,
                            photo=photo_url,
                            caption=message,
                            parse_mode="Markdown"
                        )
                    else:
                        await app.bot.send_message(
                            chat_id=CHANNEL_ID,
                            text=message,
                            parse_mode="Markdown"
                        )

                    next_post_time = datetime.now() + timedelta(hours=INTERVAL_HOURS)
                    restantes = queue_size()

                    logger.info(f"✅ Postado: {item.get('title','')[:40]} | Fila: {restantes}")

                    await app.bot.send_message(
                        chat_id=ADMIN_ID,
                        text=(
                            f"✅ *Post enviado!*\n"
                            f"📦 {item.get('title','')[:50]}\n"
                            f"📋 Restam *{restantes}* na fila\n"
                            f"⏰ Próximo em *{INTERVAL_HOURS}h*"
                        ),
                        parse_mode="Markdown"
                    )

                except Exception as e:
                    logger.error(f"Erro ao postar da fila: {e}")
                    next_post_time = datetime.now() + timedelta(minutes=10)
            else:
                pass

        await asyncio.sleep(60)

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def detect_platform(url: str) -> str:
    if "meli.la" in url:
        return "mercadolivre"
    if "mercadolivre" in url or "mercadolibre" in url or "mlb" in url.lower():
        return "mercadolivre"
    if "shopee" in url:
        return "shopee"
    return "unknown"

def extract_urls(text: str) -> list[str]:
    return re.findall(r'https?://[^\s]+', text)

# ─────────────────────────────────────────────
# COMANDOS
# ─────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        "🤖 *santo_das_ofertas Bot ativo!*\n\n"
        "Envie:\n"
        "1️⃣ Link do produto\n"
        "2️⃣ Link de afiliado (opcional)\n\n"
        "📋 Comandos:\n"
        "/fila — ver fila\n"
        "/listar — listar fila\n"
        "/agora — postar agora\n"
        "/limpar — limpar fila\n"
        "/preview <produto> [afiliado]",
        parse_mode="Markdown"
    )

async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    urls = extract_urls(update.message.text.strip())

    if not urls:
        return

    if len(urls) == 1:
        product_url = urls[0]
        affiliate_url = urls[0]
    else:
        product_url = urls[0]
        affiliate_url = urls[1]

    platform = detect_platform(product_url)
    msg = await update.message.reply_text(f"⏳ Buscando produto ({platform})...")

    try:
        if platform == "mercadolivre":
            product = await scrape_mercadolivre(product_url)
        elif platform == "shopee":
            product = await scrape_shopee(product_url)
        else:
            await msg.edit_text("❌ Plataforma não suportada.")
            return

        product["affiliate_url"] = affiliate_url

        add_to_queue(product)
        total = queue_size()

        await msg.edit_text(
            f"✅ *Adicionado à fila!*\n"
            f"📦 {product.get('title','')[:50]}\n"
            f"📋 Total: *{total}*\n"
            f"⏰ Intervalo: *{INTERVAL_HOURS}h*",
            parse_mode="Markdown"
        )

    except Exception as e:
        await msg.edit_text(f"❌ Erro: {str(e)}")

async def preview(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    urls = extract_urls(" ".join(context.args))

    if not urls:
        await update.message.reply_text("Uso: /preview <produto> [afiliado]")
        return

    if len(urls) == 1:
        product_url = urls[0]
        affiliate_url = urls[0]
    else:
        product_url = urls[0]
        affiliate_url = urls[1]

    platform = detect_platform(product_url)
    await update.message.reply_text(f"⏳ Gerando preview ({platform})...")

    try:
        if platform == "mercadolivre":
            product = await scrape_mercadolivre(product_url)
        elif platform == "shopee":
            product = await scrape_shopee(product_url)
        else:
            await update.message.reply_text("❌ Plataforma não suportada.")
            return

        product["affiliate_url"] = affiliate_url
        message, photo_url = format_offer(product)

        if photo_url:
            await update.message.reply_photo(photo=photo_url, caption=message, parse_mode="Markdown")
        else:
            await update.message.reply_text(message, parse_mode="Markdown")

    except Exception as e:
        await update.message.reply_text(f"❌ Erro: {str(e)}")

async def cmd_fila(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(f"📋 {queue_size()} itens na fila")

async def cmd_listar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    items = list_queue()
    if not items:
        await update.message.reply_text("Fila vazia")
        return

    txt = "\n".join([f"{i+1}. {item['title'][:40]}" for i, item in enumerate(items)])
    await update.message.reply_text(txt)

async def cmd_agora(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    item = get_next()
    if not item:
        await update.message.reply_text("Fila vazia")
        return

    message, photo_url = format_offer(item)

    if photo_url:
        await context.bot.send_photo(chat_id=CHANNEL_ID, photo=photo_url, caption=message, parse_mode="Markdown")
    else:
        await context.bot.send_message(chat_id=CHANNEL_ID, text=message, parse_mode="Markdown")

    await update.message.reply_text("✅ Postado")

async def cmd_limpar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    clear_queue()
    await update.message.reply_text("🗑️ Fila limpa")

# ─────────────────────────────────────────────
# INIT
# ─────────────────────────────────────────────

async def post_init(application: Application):
    asyncio.create_task(scheduler(application))

def main():
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("fila", cmd_fila))
    app.add_handler(CommandHandler("listar", cmd_listar))
    app.add_handler(CommandHandler("agora", cmd_agora))
    app.add_handler(CommandHandler("limpar", cmd_limpar))
    app.add_handler(CommandHandler("preview", preview))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))

    logger.info("🤖 Bot rodando...")
    app.run_polling()

if __name__ == "__main__":
    main()