"""从 Amazon 搜索页 DOM 提取商品卡片。"""


def parse_search_products_js() -> str:
    """在浏览器内执行，返回商品列表 JSON 字符串。"""
    return """
    () => {
        const results = [];
        const cards = document.querySelectorAll(
            'div[data-component-type="s-search-result"][data-asin]:not([data-asin=""]), ' +
            'div.s-result-item[data-asin]:not([data-asin=""])'
        );
        for (const card of cards) {
            const asin = card.getAttribute('data-asin');
            if (!asin) continue;

            const titleEl =
                card.querySelector('h2 a span.a-text-normal') ||
                card.querySelector('h2 span.a-text-normal') ||
                card.querySelector('[data-cy="title-recipe"] span') ||
                card.querySelector('a.s-link-style span') ||
                card.querySelector('h2 a span');
            let title = titleEl ? titleEl.textContent.trim() : '';
            if (!title) {
                const link = card.querySelector('h2 a[aria-label], a.a-link-normal[aria-label]');
                title = link ? (link.getAttribute('aria-label') || '').trim() : '';
            }

            const linkEl = card.querySelector('h2 a[href], a.a-link-normal[href]');
            let productUrl = linkEl ? linkEl.href : '';
            if (productUrl && productUrl.startsWith('/')) {
                productUrl = window.location.origin + productUrl;
            }

            let priceText = '';
            const offscreen = card.querySelector('.a-price .a-offscreen, .a-price[data-a-color="base"] .a-offscreen');
            if (offscreen) {
                priceText = offscreen.textContent.trim();
            } else {
                const whole = card.querySelector('.a-price-whole');
                const frac = card.querySelector('.a-price-fraction');
                if (whole) {
                    priceText = whole.textContent.trim() + (frac ? frac.textContent.trim() : '');
                }
            }
            if (!priceText) {
                const fallback = card.querySelector('.a-color-base, .a-price');
                priceText = fallback ? fallback.textContent.trim() : '';
            }

            let ratingText = '';
            let reviewText = '';
            const ratingLink = card.querySelector(
                'a[aria-label*="stars"], a[aria-label*="ratings"], a[aria-label*="out of 5"]'
            );
            if (ratingLink) {
                const label = ratingLink.getAttribute('aria-label') || '';
                if (label) {
                    ratingText = label;
                    const rm = label.match(/([\d,]+)\s*ratings?/i);
                    if (rm) reviewText = rm[1];
                }
            }
            if (!ratingText) {
                const ratingEl = card.querySelector('span.a-icon-alt, i.a-icon-star-mini span');
                ratingText = ratingEl ? ratingEl.textContent.trim() : '';
            }
            if (!reviewText) {
                const reviewEl = card.querySelector(
                    'span.a-size-base.s-underline-text, a.a-link-normal[href*="customerReviews"] span, ' +
                    'span[aria-label*="stars"] + span, a[aria-label*="ratings"] span'
                );
                reviewText = reviewEl ? reviewEl.textContent.trim() : '';
            }

            const imgEl = card.querySelector('img.s-image');
            const imageUrl = imgEl ? (imgEl.src || imgEl.getAttribute('src') || '') : '';

            const brandEl = card.querySelector('.a-size-base-plus.a-color-base');
            const brand = brandEl ? brandEl.textContent.trim() : '';

            const primeEl = card.querySelector('i.a-icon-prime, span[aria-label*="Prime"]');
            const isPrime = !!primeEl;

            results.push({
                asin,
                title,
                price_text: priceText,
                rating_text: ratingText,
                review_text: reviewText,
                brand,
                is_prime: isPrime,
                product_url: productUrl,
                image_url: imageUrl,
            });
        }
        return JSON.stringify(results);
    }
    """


def parse_product_detail_js() -> str:
    """在商品详情页执行，返回单条商品 JSON 字符串。"""
    return """
    () => {
        const asin =
            (document.querySelector('#ASIN') && document.querySelector('#ASIN').value) ||
            (window.location.pathname.match(/\\/dp\\/([A-Z0-9]{10})/) || [])[1] ||
            '';

        const titleEl = document.querySelector('#productTitle, #title span');
        const title = titleEl ? titleEl.textContent.trim() : '';

        const priceEl =
            document.querySelector('#corePrice_feature_div .a-offscreen') ||
            document.querySelector('#priceblock_ourprice') ||
            document.querySelector('#priceblock_dealprice') ||
            document.querySelector('.a-price .a-offscreen');
        const priceText = priceEl ? priceEl.textContent.trim() : '';

        const listEl = document.querySelector('.a-text-price .a-offscreen, #listPrice .a-offscreen');
        const listPriceText = listEl ? listEl.textContent.trim() : '';

        const ratingEl =
            document.querySelector('#acrPopover span.a-icon-alt') ||
            document.querySelector('#averageCustomerReviews span.a-icon-alt');
        const ratingText = ratingEl ? ratingEl.textContent.trim() : '';

        const reviewEl = document.querySelector('#acrCustomerReviewText');
        const reviewText = reviewEl ? reviewEl.textContent.trim() : '';

        const brandEl = document.querySelector('#bylineInfo, a#bylineInfo');
        const brand = brandEl ? brandEl.textContent.trim() : '';

        const availEl = document.querySelector('#availability span, #outOfStock');
        const availability = availEl ? availEl.textContent.trim() : '';

        const bullets = Array.from(document.querySelectorAll('#feature-bullets li span.a-list-item'))
            .map(el => el.textContent.trim())
            .filter(Boolean);

        const descEl = document.querySelector('#productDescription, #aplus_feature_div');
        const description = descEl ? descEl.textContent.trim().slice(0, 2000) : '';

        const crumbs = Array.from(document.querySelectorAll('#wayfinding-breadcrumbs_feature_div a'))
            .map(a => a.textContent.trim())
            .filter(Boolean);
        const category = crumbs.join(' > ');

        const images = Array.from(document.querySelectorAll('#altImages img, #imgTagWrapperId img'))
            .map(img => img.src || img.getAttribute('src') || '')
            .filter(src => src && !src.includes('transparent-pixel'));

        const sellerEl = document.querySelector('#sellerProfileTriggerId, #merchant-info');
        const seller = sellerEl ? sellerEl.textContent.trim() : '';

        const primeEl = document.querySelector('i.a-icon-prime, span[aria-label*="Prime"]');
        const isPrime = !!primeEl;

        return JSON.stringify({
            asin,
            title,
            price_text: priceText,
            list_price_text: listPriceText,
            rating_text: ratingText,
            review_text: reviewText,
            brand,
            availability,
            feature_bullets: bullets,
            description,
            category,
            image_urls: images.slice(0, 8),
            seller,
            is_prime: isPrime,
            product_url: window.location.href.split('?')[0],
        });
    }
    """
