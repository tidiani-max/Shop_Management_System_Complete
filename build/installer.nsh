!include nsDialogs.nsh
!include LogicLib.nsh

!ifndef BUILD_UNINSTALLER
  Var DataDialog
  Var RadioKeep
  Var RadioDelete
  Var DeleteData

  Function DataChoiceCreate
    ${IfNot} ${FileExists} "$APPDATA\Shop Management\shop.db"
      Abort
    ${EndIf}
    nsDialogs::Create 1018
    Pop $DataDialog
    !insertmacro MUI_HEADER_TEXT "Données existantes" "Des données d'une installation précédente ont été trouvées."
    ${NSD_CreateLabel} 0 0 100% 24u "Que voulez-vous faire des ventes, du stock, des clients et des crédits déjà enregistrés ?"
    Pop $0
    ${NSD_CreateFirstRadioButton} 0 34u 100% 12u "Conserver mes données existantes (recommandé)"
    Pop $RadioKeep
    ${NSD_Check} $RadioKeep
    ${NSD_CreateRadioButton} 0 54u 100% 12u "Supprimer toutes mes anciennes données et repartir de zéro"
    Pop $RadioDelete
    nsDialogs::Show
  FunctionEnd

  Function DataChoiceLeave
    ${NSD_GetState} $RadioDelete $0
    ${If} $0 == ${BST_CHECKED}
      MessageBox MB_YESNO|MB_ICONEXCLAMATION|MB_DEFBUTTON2 "Toutes les données seront supprimées définitivement. Continuer ?" IDYES confirmed
      Abort
      confirmed:
      StrCpy $DeleteData 1
    ${Else}
      StrCpy $DeleteData 0
    ${EndIf}
  FunctionEnd
!endif

!macro customWelcomePage
  !insertmacro MUI_PAGE_WELCOME
  Page custom DataChoiceCreate DataChoiceLeave
!macroend

!macro customInstall
  ${If} $DeleteData == 1
    SetShellVarContext current
    RMDir /r "$APPDATA\Shop Management"
  ${EndIf}
!macroend
