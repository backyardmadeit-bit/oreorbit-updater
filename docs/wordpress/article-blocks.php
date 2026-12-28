<?php
// Article blocks (atlas highlight, related article, folded sources, comment form)
// and a light theme for posts on devices set to light mode. Dark stays the default.
add_action( 'wp_head', function () {
	if ( is_singular( 'post' ) ) {
		echo '<meta name="theme-color" media="(prefers-color-scheme: light)" content="#eceee9">' . "\n";
	}
}, 1 );

add_action( 'wp_head', function () {
	if ( ! is_singular() ) {
		return;
	}
	?>
<style id="bd-article-blocks">
body:not(:has(.bdl)){--bd-line:rgba(236,238,233,.28);--bd-card:#0f1a16;--bd-card-line:rgba(61,220,151,.4);--bd-link:#3ddc97}
body:not(:has(.bdl)) .comment-respond,body:not(:has(.bdl)) .ast-separate-container .comment-respond{background:transparent!important;padding-left:0!important;padding-right:0!important}

@media (max-width:921px){body.single-post:not(:has(.bdl)) .comments-area{max-width:none;padding-left:19px!important;padding-right:19px!important}}
@media (min-width:545px) and (max-width:921px){body.single-post:not(:has(.bdl)) .comments-area{padding-left:41px!important;padding-right:41px!important}}

body.single-post .entry-content .wp-block-file a{overflow-wrap:anywhere}
.entry-content .bd-atlas{background:var(--bd-card);border:1px solid var(--bd-card-line);border-radius:12px;padding:28px 24px;margin:40px 0 28px;line-height:1.55}
.entry-content .bd-atlas .bd-mark{display:flex;align-items:center;gap:9px;margin:0 0 22px;font-size:14px;font-weight:600;color:var(--bd-paper)}
.entry-content .bd-atlas .bd-h{margin:0 0 10px;font-size:26px;line-height:1.2;font-weight:500;color:var(--bd-paper)}
.entry-content .bd-atlas p{margin:0 0 22px;font-size:17px;line-height:1.55;color:var(--bd-text)}
.entry-content .bd-atlas .bd-more{display:flex;flex-wrap:wrap;align-items:center;gap:14px 22px;font-size:15px}
.entry-content .bd-atlas a{color:var(--bd-link)!important;text-decoration:underline!important;text-underline-offset:3px}
.entry-content .bd-atlas a.bd-btn{display:inline-block;background:var(--bd-paper);color:var(--bd-bg)!important;text-decoration:none!important;border-radius:999px;padding:11px 22px;font-weight:600}
@media (max-width:600px){.entry-content .bd-atlas a.bd-btn{flex:0 0 100%;box-sizing:border-box;text-align:center}}

.entry-content a.bd-rel{display:flex;align-items:center;gap:16px;margin:0;padding:18px 0;border-top:1px solid var(--bd-line);text-decoration:none!important}
.entry-content a.bd-rel img{flex:0 0 80px;width:80px;height:80px;object-fit:cover;border-radius:12px;margin:0!important}
.entry-content a.bd-rel span{display:block;min-width:0}
.entry-content a.bd-rel small{display:block;margin-bottom:4px;font-size:14px;line-height:1.4;color:var(--bd-dim)!important}
.entry-content a.bd-rel strong{display:block;font-size:17px;line-height:1.35;font-weight:600;color:var(--bd-paper)!important}
.entry-content a.bd-rel:hover strong{text-decoration:underline;text-underline-offset:3px}

.entry-content details.bd-src{margin:0;border-top:1px solid var(--bd-line);border-bottom:1px solid var(--bd-line)}
.entry-content .bd-src summary{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:18px 0;cursor:pointer;list-style:none;font-size:17px;font-weight:600;color:var(--bd-paper)}
.entry-content .bd-src summary::-webkit-details-marker{display:none}
.entry-content .bd-src summary::after{content:"+";font-size:24px;font-weight:400;line-height:1}
.entry-content .bd-src[open] summary::after{content:"\2212"}
.entry-content .bd-src ul{margin:0 0 16px 1.2em;font-size:15px;line-height:1.5}
.entry-content .bd-src li{margin-bottom:10px}
.entry-content .bd-src p{margin:0 0 18px;font-size:14px;line-height:1.55;color:var(--bd-dim)}

@media (prefers-color-scheme:light){
body.single-post:not(:has(.bdl)){--bd-bg:#eceee9;--bd-well:#fff;--bd-paper:#050607;--bd-text:#22282a;--bd-dim:#444c4f;--bd-faint:#565f62;--bd-rule:rgba(5,6,7,.14);--bd-live:#0f6b46;--bd-line:rgba(5,6,7,.22);--bd-card:#fff;--bd-card-line:rgba(15,107,70,.45);--bd-link:#0f6b46;color-scheme:light}
body.single-post:not(:has(.bdl)) a{text-decoration-color:rgba(5,6,7,.35)!important}
body.single-post:not(:has(.bdl)) a:hover{text-decoration-color:var(--bd-live)!important}
body.single-post:not(:has(.bdl)) :is(input[type=submit],button.submit,.ast-button,.button,.wp-block-button__link,.wp-block-file__button){color:#eceee9!important}
body.single-post .bd-end .bd-ctas a.on{color:#eceee9!important}
}
</style>
	<?php
}, 99 );
