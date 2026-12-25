// Code Snippets (PHP, front end): our own 404 page for bohemiadefense.com, also shown for missing /atlas/ and /book/ URLs.
// Replaces the theme's 404 (light text on a white card, clipped search button). Standalone, both languages on one page,
// so a page cache cannot serve the wrong one. The HTTP status stays 404.
add_action('template_redirect', function () {
    if (!is_404()) {
        return;
    }
    status_header(404);
    nocache_headers();
    header('Content-Type: text/html; charset=utf-8');
    echo <<<'HTML'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Page not found · Stránka nenalezena · Bohemia Defense</title>
<link rel="stylesheet" href="/atlas/fonts/fonts.css">
<style>
html{background:#050607;color:#eceee9}
body{margin:0;font:400 17px/1.6 "Hanken Grotesk",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
main{max-width:980px;margin:0 auto;padding:32px 24px 64px}
.mark{display:inline-block;padding:8px 8px 8px 0}
section{margin-top:56px;padding-top:32px;border-top:1px solid rgba(236,238,233,.16)}
section:first-of-type{margin-top:48px;padding-top:0;border-top:0}
h1,h2{margin:0;font-weight:300;letter-spacing:-.03em;line-height:1.08;text-wrap:balance}
h1{font-size:clamp(40px,8vw,84px)}
h2{font-size:clamp(28px,4.5vw,44px)}
p{margin:16px 0 0;color:#a3aaae;max-width:52ch}
nav{display:flex;flex-wrap:wrap;gap:4px 28px;margin-top:20px}
a{color:#eceee9;text-underline-offset:5px;padding:8px 0}
</style>
</head>
<body>
<main>
<a class="mark" href="/" aria-label="Bohemia Defense">
<svg width="46" height="34" viewBox="0 0 46 34" aria-hidden="true">
<g fill="#eceee9"><path d="M0 0h10v10H0zM12 0h10v10H12zM24 0h10v10H24zM36 0h10v10H36zM0 12h10v10H0zM12 12h10v10H12zM24 12h10v10H24zM36 12h10v10H36zM0 24h10v10H0zM12 24h10v10H12z"/></g>
<g fill="none" stroke="#eceee9" stroke-width="1.5"><path d="M24.75 24.75h8.5v8.5h-8.5zM36.75 24.75h8.5v8.5h-8.5z"/></g>
</svg>
</a>
<section>
<h1>This page does not exist.</h1>
<p>The link is wrong, or the page has moved.</p>
<nav><a href="/atlas/">OreOrbit atlas</a><a href="/">Home page</a></nav>
</section>
<section lang="cs">
<h2>Tato stránka neexistuje.</h2>
<p>Odkaz je chybný, nebo se stránka přesunula.</p>
<nav><a href="/atlas/?lang=cs">Atlas OreOrbit</a><a href="/cs/">Úvodní stránka</a></nav>
</section>
</main>
</body>
</html>
HTML;
    exit;
}, 1);
