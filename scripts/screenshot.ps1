param(
    [Parameter(Mandatory = $true)][string]$Out,
    [Parameter(Mandatory = $true)][string]$Exe,
    [string]$Args = "",
    [int]$Wait = 4
)

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

if ($Args -and $Args.Trim().Length -gt 0) {
    $p = Start-Process -FilePath $Exe -ArgumentList $Args -PassThru
} else {
    $p = Start-Process -FilePath $Exe -PassThru
}

Start-Sleep -Seconds $Wait

$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
$gfx = [System.Drawing.Graphics]::FromImage($bmp)
$gfx.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$gfx.Dispose()
$bmp.Dispose()

if ($p -and -not $p.HasExited) {
    Stop-Process -Id $p.Id -Force
}
Write-Output "screenshot saved: $Out ; bounds: $($bounds.Width)x$($bounds.Height)"
