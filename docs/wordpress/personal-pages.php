/* David's own page is madali.cz. The two old founder pages lead there for good, and the sitemap no longer lists them. */
add_action( 'template_redirect', function () {
	$to = array(
		'david-madali'    => 'https://madali.cz/about',
		'david-madali-cz' => 'https://madali.cz/o-mne',
	);
	foreach ( $to as $slug => $url ) {
		if ( is_page( $slug ) ) {
			wp_redirect( $url, 301 );
			exit;
		}
	}
}, 1 );
add_filter( 'rank_math/sitemap/entry', function ( $url, $type, $object ) {
	if ( is_array( $url ) && isset( $url['loc'] ) && preg_match( '~/david-madali(-cz)?/$~', $url['loc'] ) ) {
		return false;
	}
	return $url;
}, 10, 3 );
