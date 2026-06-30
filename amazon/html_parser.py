"""从 Amazon HTML 解析商品字段（配合 HTTPS 请求，无需浏览器）。"""
from __future__ import annotations

import re
from typing import List, Optional

from bs4 import BeautifulSoup

ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")


def _text(el) -> str:
    return el.get_text(" ", strip=True) if el else ""


def parse_search_html(html: str) -> List[dict]:
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select(
        'div[data-component-type="s-search-result"][data-asin], '
        'div.s-result-item[data-asin]'
    )
    results: List[dict] = []
    seen: set = set()
    for card in cards:
        asin = (card.get("data-asin") or "").strip()
        if not asin or not ASIN_RE.match(asin) or asin in seen:
            continue
        seen.add(asin)

        title_el = (
            card.select_one("h2 a span.a-text-normal")
            or card.select_one("h2 span.a-text-normal")
            or card.select_one('[data-cy="title-recipe"] span')
            or card.select_one("a.s-link-style span")
            or card.select_one("h2 a span")
        )
        title = _text(title_el)
        if not title:
            link = card.select_one('h2 a[aria-label], a.a-link-normal[aria-label]')
            title = (link.get("aria-label") or "").strip() if link else ""

        link_el = card.select_one("h2 a[href], a.a-link-normal[href]")
        product_url = ""
        if link_el and link_el.get("href"):
            href = link_el["href"]
            product_url = href if href.startswith("http") else f"https://www.amazon.com{href}"

        price_el = card.select_one(".a-price .a-offscreen, .a-price[data-a-color='base'] .a-offscreen")
        price_text = _text(price_el)
        if not price_text:
            whole = card.select_one(".a-price-whole")
            frac = card.select_one(".a-price-fraction")
            if whole:
                price_text = _text(whole) + (_text(frac) if frac else "")

        rating_text = ""
        review_text = ""
        rating_link = card.select_one(
            'a[aria-label*="stars"], a[aria-label*="ratings"], a[aria-label*="out of 5"]'
        )
        if rating_link:
            label = rating_link.get("aria-label") or ""
            rating_text = label
            rm = re.search(r"([\d,]+)\s*ratings?", label, re.I)
            if rm:
                review_text = rm.group(1)
        if not rating_text:
            rating_el = card.select_one("span.a-icon-alt, i.a-icon-star-mini span")
            rating_text = _text(rating_el)
        if not review_text:
            review_el = card.select_one(
                "span.a-size-base.s-underline-text, "
                'a.a-link-normal[href*="customerReviews"] span'
            )
            review_text = _text(review_el)

        img_el = card.select_one("img.s-image")
        image_url = ""
        if img_el:
            image_url = img_el.get("src") or img_el.get("data-src") or ""

        brand_el = card.select_one(".a-size-base-plus.a-color-base")
        brand = _text(brand_el)
        is_prime = bool(card.select_one('i.a-icon-prime, span[aria-label*="Prime"]'))

        results.append({
            "asin": asin,
            "title": title,
            "price_text": price_text,
            "rating_text": rating_text,
            "review_text": review_text,
            "brand": brand,
            "is_prime": is_prime,
            "product_url": product_url,
            "image_url": image_url,
        })
    return results


def parse_detail_html(html: str, *, asin_hint: str = "", marketplace: str = "www.amazon.com") -> Optional[dict]:
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")

    asin_el = soup.select_one("#ASIN")
    asin = (asin_el.get("value") if asin_el else "") or asin_hint
    if not asin:
        m = re.search(r"/dp/([A-Z0-9]{10})", html)
        asin = m.group(1) if m else ""
    if not asin:
        return None

    title = _text(soup.select_one("#productTitle, #title span"))

    price_el = (
        soup.select_one("#corePrice_feature_div .a-offscreen")
        or soup.select_one("#priceblock_ourprice")
        or soup.select_one("#priceblock_dealprice")
        or soup.select_one(".a-price .a-offscreen")
    )
    price_text = _text(price_el)

    list_el = soup.select_one(".a-text-price .a-offscreen, #listPrice .a-offscreen")
    list_price_text = _text(list_el)

    rating_el = soup.select_one("#acrPopover span.a-icon-alt, #averageCustomerReviews span.a-icon-alt")
    rating_text = _text(rating_el)

    review_el = soup.select_one("#acrCustomerReviewText")
    review_text = _text(review_el)

    brand = _text(soup.select_one("#bylineInfo, a#bylineInfo"))
    availability = _text(soup.select_one("#availability span, #outOfStock"))

    bullets = [
        _text(li)
        for li in soup.select("#feature-bullets li span.a-list-item")
        if _text(li)
    ]

    desc_el = soup.select_one("#productDescription, #aplus_feature_div")
    description = _text(desc_el)[:2000]

    crumbs = [_text(a) for a in soup.select("#wayfinding-breadcrumbs_feature_div a") if _text(a)]
    category = " > ".join(crumbs)

    images = []
    for img in soup.select("#altImages img, #imgTagWrapperId img"):
        src = img.get("src") or ""
        if src and "transparent-pixel" not in src:
            images.append(src)

    seller = _text(soup.select_one("#sellerProfileTriggerId, #merchant-info"))
    is_prime = bool(soup.select_one('i.a-icon-prime, span[aria-label*="Prime"]'))

    return {
        "asin": asin,
        "title": title,
        "price_text": price_text,
        "list_price_text": list_price_text,
        "rating_text": rating_text,
        "review_text": review_text,
        "brand": brand,
        "availability": availability,
        "feature_bullets": bullets,
        "description": description,
        "category": category,
        "image_urls": images[:8],
        "seller": seller,
        "is_prime": is_prime,
        "product_url": f"https://{marketplace}/dp/{asin}",
    }
