# Dedicated repository runner image. The upstream image supplies the GitHub
# Actions runner and Docker CLI; this layer supplies the project's native tools.
FROM ghcr.io/myoung34/docker-github-actions-runner:ubuntu-noble

USER root
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       ca-certificates curl gnupg software-properties-common \
       python3 python3-venv python3-pip xvfb xauth \
       openjdk-21-jdk \
    && add-apt-repository --yes ppa:kicad/kicad-10.0-releases \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
       kicad kicad-cli kicad-symbols kicad-footprints kicad-templates \
    && KICAD_PYTHON_PACKAGES="$( (apt-cache search kicad; apt-cache search pcbnew) | \
       awk 'BEGIN { IGNORECASE = 1 } { name = $1; line = tolower($0); \
       if (name !~ /nightly/ && (line ~ /kicad/ || line ~ /pcbnew/) && line ~ /python/) print name }' | sort -u)" \
    && if [ -n "$KICAD_PYTHON_PACKAGES" ]; then \
         apt-get install -y --no-install-recommends $KICAD_PYTHON_PACKAGES; \
       fi \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Fail the image build if the native KiCad CLI/Python pair is not usable.
RUN kicad-cli version \
    && python3 -c "import pcbnew; print('pcbnew:', pcbnew.GetBuildVersion())" \
    && node --version \
    && java -version
