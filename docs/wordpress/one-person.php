/* Rank Math prints the post author as a second Person. Point it at the one identifier used on every site. */
add_filter( 'rank_math/json_ld', function ( $data ) {
	$walk = function ( $v ) use ( &$walk ) {
		if ( is_array( $v ) ) {
			return array_map( $walk, $v );
		}
		return ( is_string( $v ) && preg_match( '~^https://bohemiadefense\\.com/author/[^/]+/?$~', $v ) ) ? 'https://madali.cz/#person' : $v;
	};
	return array_map( $walk, (array) $data );
}, 99 );
