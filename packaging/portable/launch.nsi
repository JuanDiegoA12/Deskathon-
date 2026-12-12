Unicode true
Name "Abrir Timba"
OutFile "Timba.exe"
RequestExecutionLevel user
ShowInstDetails show
Page instfiles
Section
    System::Call 'kernel32::CreateMutexW(p 0,i 0,w "Local\TimbaPortableLaunch") p.r0 ?e'
    Pop $1
    StrCmp $1 183 running
    StrCpy $2 "$PROGRAMFILES64\qemu"
    IfFileExists "$2\qemu-system-x86_64.exe" disk
    ExecWait '"winget.exe" install --id SoftwareFreedomConservancy.QEMU --exact --source winget --accept-package-agreements --accept-source-agreements' $1
    IfFileExists "$2\qemu-system-x86_64.exe" disk
    MessageBox MB_ICONSTOP "No se pudo instalar QEMU con el Instalador de aplicaciones de Windows."
    Abort
disk:
    SetOutPath "$LOCALAPPDATA\Timba\Datos"
    IfFileExists "$OUTDIR\fedora.qcow2" boot
    CopyFiles /SILENT "$EXEDIR\fedora.qcow2" "$OUTDIR\preparando.qcow2"
    IfErrors failed
    ExecWait '"$2\qemu-img.exe" resize -f qcow2 preparando.qcow2 48G' $1
    StrCmp $1 0 +2
    Goto failed
    Rename "$OUTDIR\preparando.qcow2" "$OUTDIR\fedora.qcow2"
    IfErrors failed
boot:
    ExecWait '"$2\qemu-system-x86_64.exe" -name Timba -accel whpx -smp 4 -m 8192 -drive file=fedora.qcow2,format=qcow2,if=virtio -cdrom "$EXEDIR\seed.iso" -nic user,model=virtio-net-pci -vga std -serial vc' $1
    StrCmp $1 0 done failed
running:
    MessageBox MB_OK "Timba ya está abierto."
    Goto done
failed:
    MessageBox MB_ICONSTOP "No se pudo iniciar Timba. Comprueba espacio libre, 8 GB de RAM disponibles y la virtualización del procesador."
    Abort
done:
SectionEnd
