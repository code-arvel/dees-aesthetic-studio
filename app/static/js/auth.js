// Swap account forms in place. Their POST actions and CSRF fields stay server-rendered.
const authPage = document.querySelector('[data-auth-page]');
if (authPage && window.fetch && window.DOMParser) {
    const card = authPage.querySelector('.sign-in-card');
    const content = authPage.querySelector('.sign-in-content');
    const artCopy = authPage.querySelector('.sign-in-art-copy');
    const status = authPage.querySelector('[data-auth-status]');
    const paths = [authPage.dataset.loginUrl, authPage.dataset.registerUrl];
    const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
    let displayedPath = location.pathname;
    let request;
    let running = [];

    function stop() {
        request?.abort();
        running.forEach(animation => animation.cancel());
        running = [];
        content.inert = false;
        card.removeAttribute('aria-busy');
    }
    async function transition(url, fromHistory = false) {
        stop();
        if (url.pathname === displayedPath) return;
        const controller = new AbortController();
        request = controller;
        card.setAttribute('aria-busy', 'true');
        status.textContent = 'Loading form.';
        try {
            const response = await fetch(url.href, {
                signal: controller.signal,
                credentials: 'same-origin',
                headers: {'Accept': 'text/html'}
            });
            if (!response.ok || new URL(response.url).pathname !== url.pathname) throw new Error('Navigation required');
            const nextPage = new DOMParser().parseFromString(await response.text(), 'text/html');
            const nextContent = nextPage.querySelector('[data-auth-page] .sign-in-content');
            const nextArt = nextPage.querySelector('.sign-in-art-copy');
            if (!nextContent || !nextArt) throw new Error('Account form missing');
            if (controller.signal.aborted) return;

            const direction = url.pathname === authPage.dataset.registerUrl ? 1 : -1;
            content.inert = true;
            if (!reducedMotion.matches && content.animate) {
                const outgoing = content.animate([
                    {opacity: 1, transform: 'translateX(0)'},
                    {opacity: 0, transform: `translateX(${-direction * 24}px)`}
                ], {duration: 160, easing: 'ease-in', fill: 'forwards'});
                running.push(outgoing);
                await outgoing.finished;
            }
            if (controller.signal.aborted) return;

            content.replaceChildren(...nextContent.childNodes);
            artCopy.replaceChildren(...nextArt.childNodes);
            document.title = nextPage.title;
            displayedPath = url.pathname;
            if (!fromHistory) history.pushState(null, '', url.href);
            running.forEach(animation => animation.cancel());
            running = [];

            if (!reducedMotion.matches && content.animate) {
                const incoming = content.animate([
                    {opacity: 0, transform: `translateX(${direction * 32}px)`},
                    {opacity: 1, transform: 'translateX(0)'}
                ], {duration: 380, easing: 'cubic-bezier(.22,1,.36,1)'});
                running.push(incoming);
                await incoming.finished;
            }
            if (controller.signal.aborted) return;
            content.inert = false;
            content.querySelector('h1').focus({preventScroll: true});
            // Keep the new form visible when the switch link was far down on a phone.
            const bounds = content.getBoundingClientRect();
            if (bounds.top < 0 || bounds.top > innerHeight - 80) {
                content.scrollIntoView({block: 'start', behavior: reducedMotion.matches ? 'instant' : 'smooth'});
            }
            status.textContent = `${content.querySelector('h1').textContent} form ready.`;
        } catch (error) {
            if (controller.signal.aborted) return;
            // Normal navigation remains available if the in-place request fails.
            if (fromHistory) location.replace(url.href);
            else location.assign(url.href);
        } finally {
            if (request === controller) {
                content.inert = false;
                card.removeAttribute('aria-busy');
            }
        }
    }
    document.addEventListener('click', event => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        const link = event.target.closest('a[href]');
        if (!link || link.hasAttribute('download') || (link.target && link.target !== '_self')) return;
        const url = new URL(link.href, location.href);
        if (url.origin !== location.origin || !paths.includes(url.pathname)) return;
        event.preventDefault();
        transition(url);
    });
    window.addEventListener('popstate', () => {
        const url = new URL(location.href);
        if (paths.includes(url.pathname)) transition(url, true);
        else location.reload();
    });
}
