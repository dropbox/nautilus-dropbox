#!/bin/bash

set -euxo pipefail

nslookup deb.debian.org

cat /etc/resolv.conf

cat /etc/docker/daemon.json

rm -rf build

# Build deb packages.
for DISTRO_ARCH in ubuntu_amd64 debian_amd64 debian_386; do
    IFS="_" read -ra DISTRO_INFO <<< "$DISTRO_ARCH"
    docker build --network host --pull -t nautilus-dropbox/$DISTRO_ARCH -f Dockerfile."${DISTRO_INFO[0]}" --platform "${DISTRO_INFO[1]}" .
    docker run -u "$(id -u):$(id -g)" -v `pwd`:/src nautilus-dropbox/$DISTRO_ARCH ./generate-deb.sh
done

# Build fedora rpm.
docker build --network host --pull -t nautilus-dropbox/fedora -f Dockerfile.fedora .
docker run -u "$(id -u):$(id -g)" -v `pwd`:/src nautilus-dropbox/fedora ./generate-rpm.sh

# Build the source tgz.
make dropbox dist
mkdir -p build/packages
cp dropbox build/packages/dropbox.py
cp nautilus-dropbox-*.tar.bz2 build/packages/
