const menuToggle = document.querySelector('.menu-toggle');
const siteNavigation = document.querySelector('.site-navigation');

if (menuToggle && siteNavigation) {
    menuToggle.addEventListener('click', () => {
        const isOpen = menuToggle.getAttribute('aria-expanded') === 'true';
        menuToggle.setAttribute('aria-expanded', String(!isOpen));
        menuToggle.querySelector('.sr-only').textContent = isOpen ? 'Open menu' : 'Close menu';
        siteNavigation.classList.toggle('is-open', !isOpen);
    });

    siteNavigation.addEventListener('click', (event) => {
        if (event.target.matches('a')) {
            menuToggle.setAttribute('aria-expanded', 'false');
            menuToggle.querySelector('.sr-only').textContent = 'Open menu';
            siteNavigation.classList.remove('is-open');
        }
    });
}

document.querySelectorAll('[data-current-year]').forEach((element) => {
    element.textContent = new Date().getFullYear();
});
