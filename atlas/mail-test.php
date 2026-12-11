<?php
/* Retired 11 Dec 2026: the one-off e-mail test page is no longer needed. The deploy never deletes
   files on the server, so this stub overwrites the old page and answers 410 Gone. */
http_response_code(410);
header("Content-Type: text/plain; charset=utf-8");
header("X-Robots-Tag: noindex, nofollow");
echo "Gone";
