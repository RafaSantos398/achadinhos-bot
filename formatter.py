def format_offer(product: dict) -> tuple[str, str]:
    """
    Formata a mensagem da oferta para o Telegram.
    Retorna (mensagem_markdown, url_da_foto)
    """
    title = product.get("title", "Produto")
    price = product.get("price", "")
    original_price = product.get("original_price", "")
    discount = product.get("discount", "")
    free_shipping = product.get("free_shipping", False)
    affiliate_url = product.get("affiliate_url", "")
    platform = product.get("platform", "")
    photo_url = product.get("photo_url", "")

    # Emojis por plataforma
    platform_emoji = "🛒" if platform == "mercadolivre" else "🛍️"
    platform_name = "Mercado Livre" if platform == "mercadolivre" else "Shopee"

    lines = []

    # Cabeçalho
    lines.append(f"🔥 *ACHADINHO DO DIA* {platform_emoji}")
    lines.append("")

    # Título (limitado a 80 chars pra não ficar gigante)
    short_title = title[:80] + "..." if len(title) > 80 else title
    lines.append(f"📦 *{short_title}*")
    lines.append("")

    # Preços
    if original_price:
        lines.append(f"~~{original_price}~~")

    if price:
        lines.append(f"💰 *{price}*")

    if discount:
        lines.append(f"🏷️ {discount}")

    lines.append("")

    # Extras
    if free_shipping:
        lines.append("✅ Frete Grátis")

    lines.append(f"🏪 {platform_name}")
    lines.append("")

    # CTA + link
    lines.append(f"👉 [PEGAR OFERTA AQUI]({affiliate_url})")
    lines.append("")
    lines.append("⚡ _Corre que pode acabar!_")

    message = "\n".join(lines)
    return message, photo_url
