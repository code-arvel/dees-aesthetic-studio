"""Sample collection shared by the shop and product detail pages."""

PRODUCTS = [
    ('soft', 'Soft flutter lashes', 'Lashes', 'lash9.jpg', 7500, 'A softer kind of statement.'),
    ('classic', 'The classic edit', 'Lashes', 'lash4.jpg', 8500, 'A considered finishing touch.'),
    ('volume', 'Velvet volume', 'Lashes', 'lash7.jpg', 9500, 'Fullness with a little drama.'),
    ('muse', 'The muse set', 'Lashes', 'lash6.jpg', 9000, 'For your signature look.'),
    ('care', 'Lash care ritual', 'Aftercare', 'lash2.jpg', 5500, 'Make room for your daily ritual.'),
    ('tools', 'The finishing kit', 'Accessories', 'lash3.jpg', 4500, 'The little details, beautifully considered.'),
]

CATALOG = {
    id: dict(id=id, name=name, category=category, image=image, price=price, description=description)
    for id, name, category, image, price, description in PRODUCTS
}
