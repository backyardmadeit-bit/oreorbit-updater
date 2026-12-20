<?php
/* OreOrbit: one-click unsubscribe from every email (the Monday brief and monitoring alerts). */
declare(strict_types=1);
header('Content-Type: text/html; charset=utf-8');
// Content-Security-Policy and friends (set here, not in .htaccess: the host's LiteSpeed ignores env= on Header, so an
// .htaccess rule would hit every file in the folder, including the library pages in p/ that other sites may frame).
// Tested in Chrome with zero violations: everything the page loads comes from its own origin. Inline scripts and styles stay
// allowed on purpose (hashes would change every build). A new outside host (tiles, analytics, fonts) must be added here.
header("Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'; upgrade-insecure-requests");
header('Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()');
header('Referrer-Policy: strict-origin-when-cross-origin');
header('X-Robots-Tag: noindex, nofollow');
$cfg = @include __DIR__ . '/update-config.php';
$e = strtolower(trim((string) ($_GET['e'] ?? '')));
$t = (string) ($_GET['t'] ?? '');
$ok = is_array($cfg) && !empty($cfg['key_sha256']) && filter_var($e, FILTER_VALIDATE_EMAIL)
      && hash_equals(substr(hash_hmac('sha256', $e, strtolower((string) $cfg['key_sha256'])), 0, 24), $t);
// A GET only shows a button: mail scanners that open every link must not unsubscribe people. A POST (the button, or the
// one-click request of a mail app, RFC 8058) does it.
$post = ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'POST';
if ($ok && $post) {
    $dir = __DIR__ . '/subs';
    if (!is_dir($dir)) { @mkdir($dir, 0750, true); }
    @file_put_contents($dir . '/unsubscribed.txt', $e . "\n", FILE_APPEND | LOCK_EX);
}
if ($ok && $post) {
    $h = 'You are unsubscribed. · Odhlášení proběhlo.';
    $p = 'You will not get any more emails from OreOrbit. You can sign up again on the atlas any time.<br>Od OreOrbit už vám nepřijdou žádné e-maily. Kdykoli se můžete znovu přihlásit v atlasu.';
} elseif ($ok) {
    // name the address (masked) and the action, not "are you sure"
    [$loc, $dom] = explode('@', $e, 2);
    $mask = htmlspecialchars(substr($loc, 0, 1) . str_repeat('•', max(2, min(6, strlen($loc) - 1))) . '@' . $dom, ENT_QUOTES, 'UTF-8');
    $h = 'Stop all OreOrbit emails to ' . $mask . '? · Přestat posílat e-maily OreOrbit na ' . $mask . '?';
    $p = 'This ends the Monday brief and any monitoring alerts.<br>Skončí pondělní přehled i upozornění z monitoringu.'
       . '<form method="post" action="unsubscribe.php?e=' . rawurlencode($e) . '&amp;t=' . rawurlencode($t) . '" style="margin-top:24px"><button type="submit" style="font:inherit;font-weight:600;padding:12px 22px;border:0;background:#eceee9;color:#050607;cursor:pointer">Unsubscribe · Odhlásit odběr</button> <a href="./" style="margin-left:16px">Keep receiving · Ponechat odběr</a></form>';
} else {
    $h = 'This link does not work. · Tento odkaz nefunguje.';
    $p = 'Please write to david@madali.cz and we will unsubscribe you by hand.<br>Napište prosím na david@madali.cz a odhlásíme vás ručně.';
}
echo '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex"><title>OreOrbit</title>'
   . '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#050607;color:#eceee9;font:16px/1.6 system-ui,sans-serif}main{max-width:560px;padding:32px}h1{font-weight:500;font-size:26px}a{color:#3ddc97}</style></head>'
   . '<body><main><h1>' . $h . '</h1><p>' . $p . '</p><p><a href="./">OreOrbit · bohemiadefense.com/atlas</a></p></main></body></html>';
