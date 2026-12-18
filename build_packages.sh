#!/bin/bash

set -euxo pipefail

rm -rf build

# Build deb packages.
for DISTRO_ARCH in debian_386 debian_amd64 ubuntu_amd64; do
    IFS="_" read -ra DISTRO_INFO <<< "$DISTRO_ARCH"
    docker build --network host --platform "linux/${DISTRO_INFO[1]}" --pull -t nautilus-dropbox/$DISTRO_ARCH -f Dockerfile."${DISTRO_INFO[0]}" .
    docker run  --network host --platform "linux/${DISTRO_INFO[1]}" -u "$(id -u):$(id -g)" -v `pwd`:/src nautilus-dropbox/$DISTRO_ARCH ./generate-deb.sh
done

# Build fedora rpm.
docker build --network host --pull -t nautilus-dropbox/fedora -f Dockerfile.fedora .
docker run  --network host -u "$(id -u):$(id -g)" -v `pwd`:/src nautilus-dropbox/fedora ./generate-rpm.sh

# Build the source tgz.
make dropbox dist
mkdir -p build/packages
cp dropbox build/packages/dropbox.py
cp nautilus-dropbox-*.tar.bz2 build/packages/
