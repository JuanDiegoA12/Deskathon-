Unicode true
Name "Timba"
OutFile "Timba-Windows-x64.exe"
RequestExecutionLevel admin
InstallDir "$PROGRAMFILES64\Timba"
Page instfiles
Section
    SetOutPath "$INSTDIR"
    File "fedora.qcow2"
    File "seed.iso"
    File "Timba.exe"
    SetShellVarContext all
    CreateShortCut "$SMPROGRAMS\Timba.lnk" "$INSTDIR\Timba.exe"
    ExecWait '"$WINDIR\Sysnative\dism.exe" /Online /Enable-Feature /FeatureName:HypervisorPlatform /All /NoRestart' $0
    StrCmp $0 3010 reboot
    StrCmp $0 0 done
    MessageBox MB_ICONSTOP "Windows no pudo habilitar la plataforma de virtualización. Código $0."
    SetErrorLevel 1
    Quit
reboot:
    MessageBox MB_OK "Windows necesita reiniciar. Guarda tu trabajo, reinicia y abre Timba desde Inicio."
    Goto finish
done:
    MessageBox MB_OK "Abre Timba desde Inicio para preparar el entorno local."
finish:
SectionEnd
