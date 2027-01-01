!include "MUI2.nsh"

Name "Fic Narrator"
OutFile "..\dist\FicNarrator-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\FicNarrator"
RequestExecutionLevel user
SetCompressor /SOLID lzma
Unicode true

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\FicNarrator.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "Install"
  SetOutPath "$INSTDIR"
  File /r "..\dist\stage\*"

  CreateDirectory "$SMPROGRAMS\Fic Narrator"
  CreateShortCut "$SMPROGRAMS\Fic Narrator\Fic Narrator.lnk" "$INSTDIR\FicNarrator.exe"
  CreateShortCut "$SMPROGRAMS\Fic Narrator\Uninstall Fic Narrator.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\Fic Narrator.lnk" "$INSTDIR\FicNarrator.exe"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator" "DisplayName" "Fic Narrator"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator" "UninstallString" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator" "DisplayIcon" "$INSTDIR\FicNarrator.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator" "Publisher" "Fic Narrator"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator" "NoRepair" 1
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator" "DisplayVersion" "1.1.1"

  ; Silent updates skip the permission prompt. The app repairs a missing rule on the next launch.
  IfSilent skip_firewall
  ExecWait '"$INSTDIR\FicNarratorFirewall.exe" add 8787 private'
  skip_firewall:
SectionEnd

Section "Uninstall"
  ExecWait '"$INSTDIR\FicNarratorFirewall.exe" remove'
  Delete "$DESKTOP\Fic Narrator.lnk"
  Delete "$SMPROGRAMS\Fic Narrator\Fic Narrator.lnk"
  Delete "$SMPROGRAMS\Fic Narrator\Uninstall Fic Narrator.lnk"
  RMDir "$SMPROGRAMS\Fic Narrator"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "FicNarrator"
  RMDir /r "$INSTDIR"
SectionEnd
