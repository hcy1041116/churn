# 開發用：列出指定 PID 的視窗，每個視窗各截一張圖（只截這個程式的視窗，不截整個螢幕）
param([int]$procId, [string]$outPrefix)
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public class T { public delegate bool CB(IntPtr h, IntPtr l);
[DllImport("user32.dll")] public static extern bool EnumWindows(CB c, IntPtr l);
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint p);
[DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
[DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
public struct RECT { public int L, T, R, B; }
public static List<IntPtr> Of(uint pid) { var l = new List<IntPtr>(); EnumWindows((h, x) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) l.Add(h); return true; }, IntPtr.Zero); return l; } }
"@
[T]::SetProcessDPIAware() | Out-Null; $i = 0
foreach ($h in [T]::Of($procId)) {
  $s = New-Object Text.StringBuilder 300; [T]::GetWindowText($h, $s, 300) | Out-Null
  $r = New-Object T+RECT; [T]::GetWindowRect($h, [ref]$r) | Out-Null; $w = $r.R - $r.L; $t = $r.B - $r.T
  if ($w -lt 50 -or $t -lt 50) { continue }
  $b = New-Object Drawing.Bitmap $w, $t; $g = [Drawing.Graphics]::FromImage($b); $dc = $g.GetHdc()
  [T]::PrintWindow($h, $dc, 2) | Out-Null; $g.ReleaseHdc($dc); $b.Save("$outPrefix$i.png"); "$i $w x $t $s"; $i++
}
