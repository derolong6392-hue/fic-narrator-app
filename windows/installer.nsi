!include "MUI2.nsh"
!include "LogicLib.nsh"

Name "Fic Narrator"
OutFile "..\dist\FicNarrator-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\FicNarrator"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
Unicode true
SetOverwrite on
AllowSkipFiles off

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\FicNarrator.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function CloseRunningApp
  DetailPrint "Closing Fic Narrator if it is still running..."
  nsExec::ExecToLog 'taskkill /IM FicNarrator.exe /T'
  Pop $0
  Sleep 800
  nsExec::ExecToLog 'taskkill /IM FicNarrator.exe /T /F'
  Pop $0
  nsExec::ExecToLog 'powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -and ($$_.ExecutablePath -like ''*\Programs\FicNarrator\*'') -and ($$_.ExecutablePath -notlike ''*\FicNarratorUpdate.exe'') } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }"'
  Pop $0
  Sleep 1200
FunctionEnd

Function .onInit
  Call CloseRunningApp
FunctionEnd

Section "Install"
  Call CloseRunningApp
  SetOutPath "$INSTDIR"

  ; A previous Ignore during a locked reinstall can leave stale runtime files.
  ; Remove the program files and write them again. User data stays in LocalAppData\FicNarrator.
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\ffmpeg"
  Delete "$INSTDIR\FicNarrator.exe"
  Delete "$INSTDIR\FicNarratorFirewall.exe"
  Delete "$INSTDIR\cloudflared.exe"

  StrCpy $R0 0
  retry_copy:
    ClearErrors
    SetOutPath "$INSTDIR"
    File /r "..\dist\stage\*"
    ${If} ${FileExists} "$INSTDIR\python\pythonw.exe"
    ${AndIf} ${FileExists} "$INSTDIR\FicNarrator.exe"
    ${AndIf} ${FileExists} "$INSTDIR\app\desktop_main.py"
      Goto copy_done
    ${EndIf}
    IntOp $R0 $R0 + 1
    ${If} $R0 >= 5
      Goto copy_done
    ${EndIf}
    Call CloseRunningApp
    Goto retry_copy
  copy_done:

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
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator" "DisplayVersion" "1.1.8"

  ; The installer is elevated, including silent updates, so the phone can reach TCP 8787.
  ExecWait '"$INSTDIR\FicNarratorFirewall.exe" add 8787 any'
SectionEnd

Section "Uninstall"
  Call un.CloseRunningApp
  ExecWait '"$INSTDIR\FicNarratorFirewall.exe" remove'
  Delete "$DESKTOP\Fic Narrator.lnk"
  Delete "$SMPROGRAMS\Fic Narrator\Fic Narrator.lnk"
  Delete "$SMPROGRAMS\Fic Narrator\Uninstall Fic Narrator.lnk"
  RMDir "$SMPROGRAMS\Fic Narrator"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FicNarrator"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "FicNarrator"
  RMDir /r "$INSTDIR"
SectionEnd

Function un.CloseRunningApp
  nsExec::ExecToLog 'taskkill /IM FicNarrator.exe /T /F'
  Pop $0
  nsExec::ExecToLog 'powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -and ($$_.ExecutablePath -like ''*\Programs\FicNarrator\*'') -and ($$_.ExecutablePath -notlike ''*\FicNarratorUpdate.exe'') } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }"'
  Pop $0
  Sleep 800
FunctionEnd
