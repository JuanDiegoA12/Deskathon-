# Instalar Timba

Descarga el archivo de tu sistema, ábrelo y acepta el permiso de instalación. Después abre **Timba** desde el menú de aplicaciones o desde Inicio.

| Sistema de escritorio de 64 bits Intel o AMD | Archivo |
| --- | --- |
| Ubuntu, Linux Mint o Debian | Timba-Linux-amd64.deb |
| Fedora Workstation u openSUSE con paquetes RPM | Timba-Fedora-openSUSE-x86_64.rpm |
| Arch Linux o Manjaro con un instalador gráfico de paquetes locales | Timba-Arch-Manjaro-x86_64.pkg.tar.zst |
| Windows 10 u 11 x64 con el Instalador de aplicaciones de Microsoft | Timba-Windows-x64.exe |

Timba necesita conexión durante la preparación inicial, virtualización habilitada y 8 GB de RAM disponibles para el entorno Fedora. El disco de la máquina crece con el uso hasta 48 GiB. En Linux el usuario de escritorio necesita acceso a KVM. En Windows el instalador habilita Windows Hypervisor Platform y puede solicitar un reinicio. El ejecutable de esta edición carece de firma Authenticode.

En el primer arranque deja abierta la ventana. Fedora instala el escritorio, Docker rootless y Ollama. Descarga los dos modelos locales y SearXNG. La ventana muestra la preparación y reintenta si se interrumpe la red. Antes de abrir el navegador, Timba comprueba el aislamiento, los límites, la imagen y las huellas de los modelos. Copia la clave que aparece en la ventana privada y pégala en Timba.

Los proyectos y sus descargas están dentro del entorno Fedora del usuario. La biblioteca se conserva al cerrar y abrir Timba. La cuenta de la sesión gráfica es local y tiene acceso a sus propios proyectos. Apaga Fedora al terminar para que pueda cerrar los archivos del disco.

## Construcción para el equipo

En un checkout limpio de la revisión que se distribuirá, usa Python 3.11 o posterior con pip, genisoimage, dpkg-deb, rpmbuild, bsdtar, zstd y makensis. El constructor verifica el archivo de Juan, el índice OCI y los blobs antes de incluirlos. Conserva el TAR original y su archivo de huella fuera del repositorio. El disco Fedora Cloud 45 Generic x86_64 se obtiene del catálogo oficial y se comprueba mediante el SHA fijado en el constructor. [Catálogo de Fedora](https://fedoraproject.org/releases.json)

```bash
bash packaging/portable/packages.sh timba-sandbox.tar Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 salida
(cd salida && sha256sum -c SHA256SUMS)
```

Los paquetes contienen Fedora, el código de Timba del commit y las dependencias Python verificadas. El constructor puede tomar las ruedas de un directorio local con TIMBA_RELEASE_WHEELS. El servicio de preparación de Fedora se llama timba-prepare. Los registros privados de cada arranque se guardan en el directorio personal del usuario del entorno.
