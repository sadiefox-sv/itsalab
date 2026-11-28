# osTicket on the official PHP + Apache image. Bump OSTICKET_VERSION to upgrade
# (then rebuild: docker compose build --pull && docker compose up -d).
FROM docker.io/library/php:8.2-apache

ARG OSTICKET_VERSION=1.18.4

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libpng-dev libjpeg62-turbo-dev libfreetype6-dev libicu-dev libzip-dev unzip curl \
 && docker-php-ext-configure gd --with-freetype --with-jpeg \
 && docker-php-ext-install -j"$(nproc)" mysqli gd intl zip opcache \
 && pecl install apcu && docker-php-ext-enable apcu \
 && rm -rf /var/lib/apt/lists/* /tmp/pear

RUN curl -fsSL -o /tmp/ost.zip \
      "https://github.com/osTicket/osTicket/releases/download/v${OSTICKET_VERSION}/osTicket-v${OSTICKET_VERSION}.zip" \
 && unzip -q /tmp/ost.zip -d /tmp/ost \
 && cp -a /tmp/ost/upload/. /var/www/html/ \
 && rm -rf /tmp/ost /tmp/ost.zip \
 && chown -R root:www-data /var/www/html \
 && chmod -R g-w,o-w /var/www/html \
 && cp "$PHP_INI_DIR/php.ini-production" "$PHP_INI_DIR/php.ini" \
 && printf 'expose_php = Off\nupload_max_filesize = 20M\npost_max_size = 25M\n' > "$PHP_INI_DIR/conf.d/osticket.ini" \
 && printf 'ServerTokens Prod\nServerSignature Off\n' > /etc/apache2/conf-enabled/zz-hardening.conf

COPY ost-entrypoint.sh /usr/local/bin/ost-entrypoint
RUN chmod 755 /usr/local/bin/ost-entrypoint

ENTRYPOINT ["/usr/local/bin/ost-entrypoint"]
CMD ["apache2-foreground"]
