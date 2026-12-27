FROM registry.fedoraproject.org/fedora-toolbox:44
RUN dnf -y install java-25-openjdk-devel unzip gcc-c++ make procps-ng && dnf clean all
ENV JAVA_HOME=/usr/lib/jvm/java-25-openjdk
RUN curl -fsSL -o /tmp/g.zip https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/ghidra_12.2_PUBLIC_20261016.zip \
 && echo "2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67  /tmp/g.zip" | sha256sum -c \
 && unzip -q /tmp/g.zip -d /opt && mv /opt/ghidra_12.2_PUBLIC /opt/ghidra && rm /tmp/g.zip
ENV GHIDRA_INSTALL_DIR=/opt/ghidra
