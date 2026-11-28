#!/bin/sh
# Once osTicket is installed (OSTINSTALLED TRUE in the config), remove the web
# installer so nobody can run it again. Then start the normal PHP/Apache entrypoint.
set -e
CONF=/var/www/html/include/ost-config.php
if grep -q "define('OSTINSTALLED',TRUE)" "$CONF" 2>/dev/null; then
  rm -rf /var/www/html/setup
fi
exec docker-php-entrypoint "$@"
