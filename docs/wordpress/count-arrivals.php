// Code Snippets (PHP, front end): count visits to WordPress pages that arrive from LinkedIn or Instagram.
// Anonymous daily totals only, through atlas/count.php. No cookie. Logged-in editors are not counted.
add_action('wp_footer', function () {
    if (is_user_logged_in()) {
        return;
    }
    echo <<<'HTML'
<script>(function(){try{if(navigator.doNotTrack==="1"||navigator.globalPrivacyControl)return;var u=(new URLSearchParams(location.search).get("utm_source")||"").toLowerCase(),r="";try{r=new URL(document.referrer).hostname;}catch(x){}var f=u==="linkedin"||/(^|\.)linkedin\.(com|android)$|^lnkd\.in$/.test(r)?"linkedin":u==="instagram"||/(^|\.)instagram\.(com|android)$/.test(r)?"instagram":"";if(!f)return;var c="https://bohemiadefense.com/atlas/count.php?e="+encodeURIComponent("from:"+f+"-web");if(navigator.sendBeacon)navigator.sendBeacon(c);else fetch(c,{method:"POST",mode:"no-cors",keepalive:true});}catch(x){}})();</script>
HTML;
}, 100);
