# Знімок вікна консолі: запускає .cmd у новому вікні cmd, чекає, знімає саме це вікно, закриває його за PID.
# Використання (у інтерактивному сеансі): powershell -File winshot.ps1 -Cmd <файл.cmd> -Out <png> [-Wait 8] [-Cols 150] [-Lines 38]
param([string]$Cmd, [string]$Out, [int]$Wait = 8, [int]$Cols = 150, [int]$Lines = 38, [string]$Title = "pr3shot")
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W { 
 [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
 [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr h, int a, out RECT r, int sz);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
 public delegate bool CB(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(CB cb, IntPtr l);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, System.Text.StringBuilder s, int n);
 // cmd дописує до заголовка команду, що виконується, тому шукаємо за початком заголовка
 public static IntPtr FindByPrefix(string prefix) {
   IntPtr found = IntPtr.Zero;
   EnumWindows(delegate(IntPtr h, IntPtr l) {
     if (IsWindowVisible(h)) { var sb = new System.Text.StringBuilder(260); GetWindowText(h, sb, 260); if (sb.ToString().StartsWith(prefix)) { found = h; return false; } }
     return true; }, IntPtr.Zero);
   return found;
 }
}
"@
# conhost.exe: класична консоль Windows (а не Windows Terminal), розмір задає mode con
$p = Start-Process conhost.exe -ArgumentList "cmd.exe /k mode con: cols=$Cols lines=$Lines & title $Title& call $Cmd" -PassThru
Start-Sleep -Seconds 2
$h = [IntPtr]::Zero
for ($i = 0; $i -lt 20 -and $h -eq [IntPtr]::Zero; $i++) {
    $h = [W]::FindByPrefix($Title)      # вікно шукаємо за початком унікального заголовка
    if ($h -eq [IntPtr]::Zero) { Start-Sleep -Milliseconds 500 }
}
if ($h -eq [IntPtr]::Zero) { "NO WINDOW"; Stop-Process -Id $p.Id -Force; exit 1 }
[W]::ShowWindow($h, 9) | Out-Null
[W]::SetWindowPos($h, [IntPtr](-1), 40, 40, 0, 0, 0x0001) | Out-Null   # HWND_TOPMOST, без зміни розміру
[W]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Seconds $Wait
$r = New-Object W+RECT
# реальні межі вікна без невидимої рамки (DWMWA_EXTENDED_FRAME_BOUNDS = 9)
if ([W]::DwmGetWindowAttribute($h, 9, [ref]$r, 16) -ne 0) { [W]::GetWindowRect($h, [ref]$r) | Out-Null }
$w = $r.R - $r.L; $hh = $r.B - $r.T
$bmp = New-Object System.Drawing.Bitmap $w, $hh
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.L, $r.T, 0, 0, (New-Object System.Drawing.Size $w, $hh))
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
"saved $Out ${w}x${hh}"
taskkill /PID $p.Id /T /F | Out-Null
