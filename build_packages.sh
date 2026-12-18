#!/bin/bash

set -euxo pipefail

rm -rf build

# Build deb packages.
DEB_DEBIAN_ORG_IP_ADDRESS="$(dig +short -4 deb.debian.org | grep -E '[[:digit:]]+\.[[:digit:]]+\.[[:digit:]]+\.[[:digit:]]+')"
DEBIAN_ORG_IP_ADDRESS="$(dig +short -4 debian.org | grep -E '[[:digit:]]+\.[[:digit:]]+\.[[:digit:]]+\.[[:digit:]]+')"
for DISTRO in debian_i386 debian ubuntu; do
    if [[ "$DISTRO" =~ "i386" ]]
    then
        PLATFORM="linux/386"
    else
        PLATFORM="linux/amd64"
    fi

    docker build \
        --platform "$PLATFORM" \
        --add-host deb.debian.org:"$DEB_DEBIAN_ORG_IP_ADDRESS" \
        --add-host debian.org:"$DEBIAN_ORG_IP_ADDRESS" \
        --pull \
        -t nautilus-dropbox/$DISTRO \
        -f Dockerfile.$DISTRO \
        .
    docker run \
        --platform "$PLATFORM" \
        -u "$(id -u):$(id -g)" \
        -v `pwd`:/src \
        nautilus-dropbox/$DISTRO \
        ./generate-deb.sh
done

# Build fedora rpm.
docker build -t nautilus-dropbox/fedora -f Dockerfile.fedora .
docker run -u "$(id -u):$(id -g)" -v `pwd`:/src nautilus-dropbox/fedora ./generate-rpm.sh

# Build the source tgz.
make dropbox dist
mkdir -p build/packages
cp dropbox build/packages/dropbox.py
cp nautilus-dropbox-*.tar.bz2 build/packages/
