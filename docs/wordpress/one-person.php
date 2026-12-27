/* Rank Math prints the post author as a second Person. Point it at the one identifier used on every site. */
add_filter( 'rank_math/json_ld', function ( $data ) {
	$id     = 'https://madali.cz/#person';
	$author = '~^https://bohemiadefense\.com/author/[^/]+/?$~';
	$walk   = function ( $v ) use ( &$walk, $id, $author ) {
		if ( is_array( $v ) ) {
			if ( isset( $v['@type'], $v['@id'] ) && 'Person' === $v['@type'] && preg_match( $author, $v['@id'] ) ) {
				return array( '@type' => 'Person', '@id' => $id, 'name' => 'David Madali', 'url' => 'https://madali.cz/' );
			}
			return array_map( $walk, $v );
		}
		return ( is_string( $v ) && preg_match( $author, $v ) ) ? $id : $v;
	};
	return array_map( $walk, (array) $data );
}, 99 );
