# ==============================================================================
# LABEL:               Install & Stamp Aether MD Forge Shortcuts
# USE:                 Configure Downloads and Start Menu shortcuts for AetherMDForge.exe with logo icon and AppUserModelID so Windows Taskbar pinning works cleanly without stacking onto Python IDLE.
# MECHANISM_OF_ACTION: Uses WScript.Shell to create/update .lnk targets and icons, inline C# COM (IShellLinkW/IPropertyStore/IPersistFile) to stamp System.AppUserModel.ID = Eloquent.AetherMDForge, and verifies target resolution on all links.
# ==============================================================================
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$exe = Join-Path $root 'AetherMDForge.exe'
$ico = Join-Path $root 'ui\assets\aether-forge-icon.ico'
$portable = Join-Path $root 'dist\Aether-MD-Forge-Portable.html'
$appId = 'Eloquent.AetherMDForge'

if (-not (Test-Path $exe)) { throw "Missing $exe" }
if (-not (Test-Path $ico)) { throw "Missing $ico" }

$code = @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class ShortcutAppId
{
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    private class CShellLink { }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
    private interface IPropertyStore
    {
        [PreserveSig] int GetCount(out uint cProps);
        [PreserveSig] int GetAt(uint iProp, out PropertyKey pkey);
        [PreserveSig] int GetValue(ref PropertyKey key, out PropVariant pv);
        [PreserveSig] int SetValue(ref PropertyKey key, ref PropVariant pv);
        [PreserveSig] int Commit();
    }

    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    private struct PropertyKey
    {
        public Guid fmtid;
        public uint pid;
    }

    [StructLayout(LayoutKind.Explicit, Size = 24)]
    private struct PropVariant
    {
        [FieldOffset(0)] public ushort vt;
        [FieldOffset(8)] public IntPtr pwszVal;
    }

    [DllImport("ole32.dll")]
    private static extern int PropVariantClear(ref PropVariant pvar);

    public static string StampAndRead(string lnkPath, string appId)
    {
        var link = (IPersistFile)new CShellLink();
        link.Load(lnkPath, 2); // STGM_READWRITE
        var store = (IPropertyStore)link;
        var key = new PropertyKey
        {
            fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"),
            pid = 5
        };
        var pv = new PropVariant
        {
            vt = 31, // VT_LPWSTR
            pwszVal = Marshal.StringToCoTaskMemUni(appId)
        };
        try
        {
            Marshal.ThrowExceptionForHR(store.SetValue(ref key, ref pv));
            Marshal.ThrowExceptionForHR(store.Commit());
            link.Save(lnkPath, true);
        }
        finally
        {
            PropVariantClear(ref pv);
        }

        // Re-load read-only to prove the AppUserModel.ID persisted on disk.
        var verifyLink = (IPersistFile)new CShellLink();
        verifyLink.Load(lnkPath, 0);
        var verifyStore = (IPropertyStore)verifyLink;
        PropVariant outPv;
        Marshal.ThrowExceptionForHR(verifyStore.GetValue(ref key, out outPv));
        try
        {
            return outPv.pwszVal == IntPtr.Zero ? "" : Marshal.PtrToStringUni(outPv.pwszVal);
        }
        finally
        {
            PropVariantClear(ref outPv);
            Marshal.ReleaseComObject(verifyLink);
            Marshal.ReleaseComObject(link);
        }
    }
}
'@
Add-Type -TypeDefinition $code

$ws = New-Object -ComObject WScript.Shell
$links = @(
  (Join-Path $HOME 'Downloads\Aether MD Forge.lnk'),
  (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Aether MD Forge.lnk')
)

$failures = 0
foreach ($lnk in $links) {
  $dir = Split-Path -Parent $lnk
  if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
  $sc = $ws.CreateShortcut($lnk)
  $sc.TargetPath = $exe
  $sc.Arguments = ''
  $sc.WorkingDirectory = $root
  $sc.Description = 'Aether MD Forge — Local Markdown & AI Intake Workbench'
  $sc.IconLocation = "$ico,0"
  $sc.Save()

  $stampedId = [ShortcutAppId]::StampAndRead($lnk, $appId)
  $resolved = $ws.CreateShortcut($lnk)
  $ok = (Test-Path $resolved.TargetPath) -and ($resolved.TargetPath -ieq $exe) -and ($resolved.IconLocation -ieq "$ico,0") -and ($stampedId -eq $appId)
  if (-not $ok) { $failures++ }
  Write-Output "SHORTCUT=$lnk | TARGET=$($resolved.TargetPath) | ICON=$($resolved.IconLocation) | APPID=$stampedId | OK=$ok"
}

$portableLnk = Join-Path $HOME 'Downloads\Aether MD Forge Portable.lnk'
$psc = $ws.CreateShortcut($portableLnk)
$psc.TargetPath = $portable
$psc.WorkingDirectory = (Split-Path -Parent $portable)
$psc.IconLocation = "$ico,0"
$psc.Save()
$pres = $ws.CreateShortcut($portableLnk)
$pok = (Test-Path $pres.TargetPath) -and ($pres.IconLocation -ieq "$ico,0")
if (-not $pok) { $failures++ }
Write-Output "SHORTCUT=$portableLnk | TARGET=$($pres.TargetPath) | ICON=$($pres.IconLocation) | OK=$pok"
Write-Output "FAILURES=$failures"
if ($failures -gt 0) { exit 1 }
