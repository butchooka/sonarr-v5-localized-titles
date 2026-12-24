# The base image is passed with its digest, see .github/workflows/build.yml.
ARG BASE_IMAGE=ghcr.io/linuxserver/sonarr:develop
FROM ${BASE_IMAGE}

# The only difference to the linuxserver image. The file is built from the
# same Sonarr version that the base image contains.
COPY --chmod=644 build/Sonarr.Core.dll /app/sonarr/bin/Sonarr.Core.dll
