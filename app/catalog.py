"""Sample collection shared by the shop and product detail pages."""

PRODUCTS = [
    ('lash-tray', 'Lash tray', 'Lashes', 'lash-tray.png', 7500, 'A collection of lash clusters for your beauty kit.'),
    ('eyelash-curler', 'Eyelash curler', 'Accessories', 'lash-curlers.png', 4500, 'A classic curler for your beauty collection.'),
    ('lash-tweezers', 'Lash tweezers', 'Accessories', 'tool-clip.png', 4500, 'Angled tweezers for your lash tool kit.'),
    ('spoolie-brushes', 'Spoolie brushes', 'Aftercare', 'spoonlee.png', 5500, 'The little brushes that complete your lash routine.'),
]

CATALOG = {
    id: dict(id=id, name=name, category=category, image=image, price=price, description=description)
    for id, name, category, image, price, description in PRODUCTS
}
