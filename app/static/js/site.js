const menuToggle = document.querySelector('.menu-toggle');
const siteNavigation = document.querySelector('.site-navigation');

if (menuToggle && siteNavigation) {
    const header = menuToggle.closest('.site-header');
    header.classList.add('has-menu');
    function setMenu(open, restoreFocus = false) {
        menuToggle.setAttribute('aria-expanded', String(open));
        menuToggle.querySelector('.sr-only').textContent = open ? 'Close menu' : 'Open menu';
        siteNavigation.classList.toggle('is-open', open);
        if (restoreFocus) menuToggle.focus();
    }
    menuToggle.addEventListener('click', () => setMenu(menuToggle.getAttribute('aria-expanded') !== 'true'));

    siteNavigation.addEventListener('click', (event) => {
        if (event.target.closest('a')) setMenu(false);
    });
    document.addEventListener('click', event => {
        if (!header.contains(event.target)) setMenu(false);
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && menuToggle.getAttribute('aria-expanded') === 'true') setMenu(false, true);
    });
    matchMedia('(max-width: 900px)').addEventListener('change', () => setMenu(false));
}

document.querySelectorAll('[data-current-year]').forEach((element) => {
    element.textContent = new Date().getFullYear();
});

document.addEventListener('click', event => {
    const button = event.target.closest('[data-password-toggle]');
    if (!button) return;
    const field = document.getElementById(button.getAttribute('aria-controls'));
    const visible = field.type === 'password';
    field.type = visible ? 'text' : 'password';
    button.textContent = visible ? 'Hide' : 'Show';
    button.setAttribute('aria-label', visible ? 'Hide password' : 'Show password');
    button.setAttribute('aria-pressed', String(visible));
});

// Keep the pill highlight in sync with homepage section links.
let clickedSectionHash = '';
function updateSectionNavigation() {
    if (location.pathname !== '/') return;
    const hash = location.hash === clickedSectionHash ? clickedSectionHash : '';
    document.querySelectorAll('.site-navigation a[href^="/#"]').forEach(link => {
        if (new URL(link.href).hash === hash) {
            link.setAttribute('aria-current', 'location');
        } else {
            link.removeAttribute('aria-current');
        }
    });
}
document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || location.pathname !== '/') return;
    const target = new URL(link.href, location.href);
    if (target.origin !== location.origin || target.pathname !== '/' || !['#experience', '#styles'].includes(target.hash)) return;
    clickedSectionHash = target.hash;
    // Also handle selecting the same link when its hash is already in the URL.
    requestAnimationFrame(updateSectionNavigation);
});
window.addEventListener('hashchange', updateSectionNavigation);
updateSectionNavigation();

// Keep six styles visible, with the remaining extras behind View more.
const stylesMore = document.getElementById('styles-more');
const stylesToggle = document.querySelector('[data-styles-toggle]');
if (stylesMore && stylesToggle) {
    stylesMore.hidden = true;
    document.querySelector('[data-styles-controls]').hidden = false;
    stylesToggle.addEventListener('click', () => {
        const expanded = stylesToggle.getAttribute('aria-expanded') !== 'true';
        stylesMore.hidden = !expanded;
        stylesToggle.setAttribute('aria-expanded', String(expanded));
        stylesToggle.firstChild.textContent = expanded ? 'View less ' : 'View more ';
        stylesToggle.querySelector('span').textContent = expanded ? '↑' : '↓';
        if (!expanded) stylesToggle.scrollIntoView({block: 'nearest', behavior: 'instant'});
    });
}

// Reveal homepage content below the hero as it enters the viewport.
if (document.querySelector('.hero') && 'IntersectionObserver' in window) {
    const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
    const elements = [...document.querySelectorAll('#experience > .shell, #experience .experience-stage, #styles .section-heading, #styles .style-card, .booking-inner, .footer-inner')];
    const styleCards = [...document.querySelectorAll('#styles .style-card')];
    const observer = new IntersectionObserver(entries => {
        entries.forEach(entry => {
            if (!entry.isIntersecting) return;
            entry.target.classList.add('is-revealed');
            observer.unobserve(entry.target);
        });
    }, {threshold: .12, rootMargin: '0px 0px -24px 0px'});

    if (!reducedMotion.matches) {
        elements.forEach(element => {
            // Stagger the desktop row; mobile cards reveal individually.
            const delay = matchMedia('(min-width: 721px)').matches ? Math.max(0, styleCards.indexOf(element)) % 3 * 120 : 0;
            element.style.setProperty('--reveal-delay', `${delay}ms`);
            element.classList.add('scroll-reveal');
            observer.observe(element);
        });
    }
    reducedMotion.addEventListener('change', () => {
        if (!reducedMotion.matches) return;
        observer.disconnect();
        elements.forEach(element => element.classList.add('is-revealed'));
    });
}

// The experience: a continuous portrait slideshow and sliding filmstrip.
document.querySelectorAll('[data-experience]').forEach((section) => {
    const stage = section.querySelector('.experience-stage');
    const overview = section.querySelector('.experience-overview');
    const feature = section.querySelector('.experience-feature');
    const film = section.querySelector('.experience-film');
    const pause = section.querySelector('[data-experience-pause]');
    const cards = [...overview.querySelectorAll('button')];
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    const mobile = matchMedia('(max-width: 767px)');
    const duration = 12000;
    let animations = [], selected = 0, userPaused = false, onScreen = false;
    let frame, lastScene;
    let basePortrait = 0, lastPortraitStep = 0, lastLoop = 0;
    const ease = 'cubic-bezier(.22,1,.36,1)';

    function alignFilm() {
        if (mobile.matches) return;
        // Keep the strip's first image aligned with the featured selection.
        for (let i = 0; i < cards.length; i++) {
            if (Number(film.firstElementChild.dataset.filmIndex) === basePortrait) break;
            film.append(film.firstElementChild);
        }
    }

    function portrait(index) {
        selected = (index + cards.length) % cards.length;
        const image = cards[selected].querySelector('img');
        const featured = section.querySelector('[data-feature-image]');
        featured.src = image.src;
        featured.alt = image.alt;
        section.querySelector('[data-feature-name]').textContent = cards[selected].querySelector('.experience-card-label').firstElementChild.textContent;
        section.querySelector('[data-feature-caption]').textContent = cards[selected].dataset.caption;
    }
    function scene(featured) {
        if (lastScene === featured) return;
        lastScene = featured;
        stage.dataset.scene = featured ? 'featured' : 'overview';
        overview.inert = featured;
        overview.setAttribute('aria-hidden', String(featured));
        feature.inert = !featured;
        feature.setAttribute('aria-hidden', String(!featured));
    }
    function watch() {
        const elapsed = animations[0]?.currentTime || 0;
        const loop = Math.floor(elapsed / duration);
        const time = elapsed % duration;
        if (loop > lastLoop) {
            basePortrait = (basePortrait + (loop - lastLoop) * 3) % cards.length;
            lastLoop = loop;
            lastPortraitStep = -1;
            alignFilm();
        }
        // Change the featured portrait midway through each filmstrip movement.
        const step = [3300, 6300, 9300].filter(at => time >= at).length;
        if (step !== lastPortraitStep) {
            portrait(basePortrait + step);
            lastPortraitStep = step;
        }
        frame = requestAnimationFrame(watch);
    }
    function playback() {
        cancelAnimationFrame(frame);
        if (!animations.length) return;
        const stopped = userPaused || !onScreen || document.hidden;
        animations.forEach(animation => stopped ? animation.pause() : animation.play());
        pause.textContent = userPaused ? 'Play' : 'Pause';
        pause.setAttribute('aria-pressed', String(userPaused));
        if (!stopped) watch();
    }
    function animate(element, frames) {
        const animation = element.animate(frames, { duration, iterations: Infinity, fill: 'both' });
        animation.pause();
        animations.push(animation);
    }
    function build() {
        animations.forEach(animation => animation.cancel());
        animations = [];
        cancelAnimationFrame(frame);
        stage.classList.add('is-enhanced');
        lastScene = undefined;
        basePortrait = selected;
        lastPortraitStep = 0;
        lastLoop = 0;
        alignFilm();
        overview.style.opacity = '0';
        feature.style.opacity = '1';
        scene(true);
        if (motion.matches || mobile.matches) {
            // Phones and reduced-motion visitors select portraits manually.
            pause.disabled = true;
            pause.textContent = mobile.matches ? 'Choose a portrait' : 'Motion off';
            return;
        }
        pause.disabled = false;
        // Small portraits pass underneath the opaque, higher-layer featured card.
        if (!mobile.matches) {
            // Fade the large image through the same timeline, so pause stays synchronized.
            animate(section.querySelector('[data-feature-image]'), [
                {opacity: 1, offset: 0},
                {opacity: 1, offset: .25},
                {opacity: 0, offset: .275},
                {opacity: 1, offset: .325},
                {opacity: 1, offset: .50},
                {opacity: 0, offset: .525},
                {opacity: 1, offset: .575},
                {opacity: 1, offset: .75},
                {opacity: 0, offset: .775},
                {opacity: 1, offset: .825},
                {opacity: 1, offset: 1}
            ]);
            const step = film.firstElementChild.getBoundingClientRect().width + parseFloat(getComputedStyle(film).gap);
            animate(film, [
                {transform: 'translateX(0)', offset: 0},
                {transform: 'translateX(0)', offset: .25, easing: ease},
                {transform: `translateX(-${step}px)`, offset: .325},
                {transform: `translateX(-${step}px)`, offset: .50, easing: ease},
                {transform: `translateX(-${step * 2}px)`, offset: .575},
                {transform: `translateX(-${step * 2}px)`, offset: .75, easing: ease},
                {transform: `translateX(-${step * 3}px)`, offset: .825},
                {transform: `translateX(-${step * 3}px)`, offset: 1}
            ]);
        }
        playback();
    }
    function choose(index) {
        portrait(index);
        basePortrait = selected;
        lastPortraitStep = 0;
        lastLoop = 0;
        alignFilm();
        if (motion.matches || mobile.matches) {
            overview.style.opacity = '0'; feature.style.opacity = '1';
            scene(true);
        } else {
            animations.forEach(animation => { animation.currentTime = 0; });
            playback();
        }
    }
    cards.forEach((card, index) => card.addEventListener('click', () => choose(index)));
    film.addEventListener('click', event => {
        const card = event.target.closest('[data-film-index]');
        if (card) choose(Number(card.dataset.filmIndex));
    });
    section.querySelector('[data-experience-prev]').addEventListener('click', () => choose(selected - 1));
    section.querySelector('[data-experience-next]').addEventListener('click', () => choose(selected + 1));
    pause.addEventListener('click', () => { userPaused = !userPaused; playback(); });
    section.addEventListener('focusin', playback);
    section.addEventListener('focusout', () => requestAnimationFrame(playback));
    document.addEventListener('visibilitychange', playback);
    new IntersectionObserver(entries => { onScreen = entries[0].isIntersecting; playback(); }, {threshold: .15}).observe(stage);
    motion.addEventListener('change', build);
    mobile.addEventListener('change', build);
    let resizeTimer;
    window.addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(build, 200); });
    build();
});
