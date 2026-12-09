const shop = document.querySelector('.shop-store');
if (shop) {
    const cards = [...shop.querySelectorAll('[data-product]')];
    const catalog = JSON.parse(document.getElementById('shop-catalog').textContent);
    const products = new Map(Object.entries(catalog).map(([id, product]) => [id, {
        ...product, image: new URL(`/static/images/${product.image}`, location.origin).href
    }]));
    const bag = new Map();
    const storageKey = 'dees-preview-bag-v1';
    try {
        const saved = JSON.parse(sessionStorage.getItem(storageKey) || '{}');
        Object.entries(saved).forEach(([id, quantity]) => {
            if (products.has(id) && Number.isInteger(quantity) && quantity > 0 && quantity <= 99) bag.set(id, quantity);
        });
    } catch { /* The bag still works when browser storage is unavailable. */ }
    const dialog = document.querySelector('.shop-bag-dialog');
    const items = dialog.querySelector('[data-bag-items]');
    const status = shop.querySelector('[data-shop-status]');
    const money = value => '₦' + value.toLocaleString('en-NG');
    const node = (tag, content, className) => {
        const element = document.createElement(tag);
        if (content !== undefined) element.textContent = content;
        if (className) element.className = className;
        return element;
    };

    // Categories filter the collection without navigating away.
    shop.querySelectorAll('.shop-filters button').forEach(button => {
        button.addEventListener('click', () => {
            shop.querySelectorAll('.shop-filters button').forEach(tab => tab.setAttribute('aria-pressed', String(tab === button)));
            let count = 0;
            cards.forEach(card => {
                card.hidden = button.dataset.category !== 'All' && button.dataset.category !== card.dataset.category;
                if (!card.hidden) count++;
            });
            status.textContent = `Showing ${count} products in ${button.dataset.category}.`;
        });
    });

    function renderBag() {
        try { sessionStorage.setItem(storageKey, JSON.stringify(Object.fromEntries(bag))); } catch { /* Keep this visit's bag in memory. */ }
        items.replaceChildren();
        let count = 0, total = 0;
        bag.forEach((quantity, id) => {
            const product = products.get(id);
            count += quantity;
            total += product.price * quantity;
            const row = node('div', undefined, 'shop-bag-item');
            const image = node('img');
            image.src = product.image;
            image.alt = '';
            const details = node('div');
            details.append(node('h3', product.name), node('p', money(product.price * quantity)));
            const controls = node('div', undefined, 'shop-quantity');
            for (const [action, label, text] of [['decrease', 'Decrease quantity', '−'], ['increase', 'Increase quantity', '+'], ['remove', 'Delete', '']]) {
                const button = node('button', text);
                button.type = 'button';
                button.dataset.action = action;
                button.dataset.id = id;
                button.setAttribute('aria-label', `${label}: ${product.name}`);
                if (action === 'remove') {
                    const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
                    icon.setAttribute('viewBox', '0 0 24 24');
                    icon.setAttribute('fill', 'none');
                    icon.setAttribute('stroke', 'currentColor');
                    icon.setAttribute('stroke-width', '1.7');
                    icon.setAttribute('stroke-linecap', 'round');
                    icon.setAttribute('stroke-linejoin', 'round');
                    icon.setAttribute('aria-hidden', 'true');
                    icon.setAttribute('focusable', 'false');
                    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
                    path.setAttribute('d', 'M3 6h18M9 6V4h6v2M5 6l1 14h12l1-14M10 10v6M14 10v6');
                    icon.append(path);
                    button.append(icon);
                }
                button.disabled = action === 'increase' && quantity >= 99;
                controls.append(button);
                if (action === 'decrease') controls.append(node('span', String(quantity)));
            }
            details.append(controls);
            row.append(image, details);
            items.append(row);
        });
        if (!count) items.append(node('p', 'Your bag is waiting for a little beauty. Explore the collection to add a favourite.'));
        document.querySelectorAll('[data-bag-count]').forEach(badge => {
            badge.textContent = count;
            badge.hidden = count === 0;
        });
        document.querySelectorAll('[data-open-bag]').forEach(button => button.setAttribute('aria-label', `Open shopping bag, ${count} ${count === 1 ? 'item' : 'items'}`));
        dialog.querySelector('[data-bag-total]').textContent = money(total);
    }

    shop.querySelectorAll('[data-add]').forEach(button => {
        const icon = button.querySelector('[data-add-icon]');
        const bagIcon = icon.firstElementChild.cloneNode(true);
        let feedbackTimer;
        button.addEventListener('click', () => {
            const id = button.dataset.add;
            const input = button.dataset.quantityInput ? document.getElementById(button.dataset.quantityInput) : null;
            if (input && !input.reportValidity()) return;
            const requested = input ? Number(input.value) : 1;
            const quantity = bag.get(id) || 0;
            if (quantity + requested > 99) {
                status.textContent = 'The preview bag limit is 99 of each item.';
                return;
            }
            bag.set(id, quantity + requested);
            renderBag();
            status.textContent = `${products.get(id).name} added. ${quantity + requested} in your preview bag.`;
            clearTimeout(feedbackTimer);
            icon.textContent = '✓';
            feedbackTimer = setTimeout(() => { icon.replaceChildren(bagIcon.cloneNode(true)); }, 1100);
        });
    });
    const quantityInput = shop.querySelector('#product-quantity');
    shop.querySelectorAll('[data-quantity-step]').forEach(button => {
        button.addEventListener('click', () => {
            const current = Number(quantityInput.value);
            quantityInput.value = Math.max(1, Math.min(99, (Number.isFinite(current) ? current : 1) + Number(button.dataset.quantityStep)));
        });
    });
    items.addEventListener('click', event => {
        const button = event.target.closest('[data-action]');
        if (!button) return;
        const {id, action} = button.dataset;
        const quantity = bag.get(id);
        if (action === 'remove' || (action === 'decrease' && quantity === 1)) bag.delete(id);
        else bag.set(id, Math.min(99, quantity + (action === 'increase' ? 1 : -1)));
        renderBag();
        const replacement = [...items.querySelectorAll('button')].find(item => item.dataset.id === id && item.dataset.action === action && !item.disabled);
        (replacement || items.querySelector('button') || dialog.querySelector('[data-close-bag]')).focus();
    });
    document.querySelectorAll('[data-open-bag]').forEach(button => button.addEventListener('click', () => dialog.showModal()));
    dialog.querySelectorAll('[data-close-bag]').forEach(button => button.addEventListener('click', () => dialog.close()));
    dialog.addEventListener('click', event => {
        if (event.target !== dialog) return;
        const bounds = dialog.getBoundingClientRect();
        if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
    });
    renderBag();
}
