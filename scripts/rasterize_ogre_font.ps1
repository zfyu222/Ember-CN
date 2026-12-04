param(
    [Parameter(Mandatory=$true)][string]$Game,
    [Parameter(Mandatory=$true)][string]$Jobs
)

$ErrorActionPreference = 'Stop'
if ([IntPtr]::Size -ne 4) { throw 'Use 32-bit Windows PowerShell.' }
$env:PSModulePath = Join-Path $PSHOME 'Modules'
$dll = Join-Path $Game 'OgreOverlay.dll'
if ((Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash -ne
    'A6B8288F927306B7B2CA2043ADAE1BFEE296EE6FEF8C2530CF7F1ED9A4CAE8E5') {
    throw 'Expected the OgreOverlay.dll shipped with Ember Steam build 2430629.'
}

Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Runtime.InteropServices;

public static class EmberFontRasterizer {
    [DllImport("kernel32", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern IntPtr LoadLibraryEx(string path, IntPtr reserved, uint flags);

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int Init(out IntPtr library);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int NewFace(IntPtr library, IntPtr data, int length, int index, out IntPtr face);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int Size(IntPtr face, int width, int height, uint horizontal, uint vertical);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int Load(IntPtr face, uint codePoint, int flags);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int Done(IntPtr library);

    static Delegate Bind(IntPtr module, int offset, Type signature) {
        return Marshal.GetDelegateForFunctionPointer(IntPtr.Add(module, offset), signature);
    }

    static void Check(int code, string action) {
        if (code != 0) throw new InvalidDataException(action + " failed: FreeType " + code);
    }

    public static IntPtr Open(string dll) {
        // The altered search path locates the matching OgreMain.dll beside this DLL.
        var module = LoadLibraryEx(dll, IntPtr.Zero, 8);
        if (module == IntPtr.Zero) throw new System.ComponentModel.Win32Exception();
        return module;
    }

    public static void Render(IntPtr module, string font, int size, uint dpi, int[] points, string target) {
        // These calls are the FreeType routines used by Ogre::Font::loadResource.
        var init = (Init)Bind(module, 0x1d980, typeof(Init));
        var newFace = (NewFace)Bind(module, 0x1f760, typeof(NewFace));
        var setSize = (Size)Bind(module, 0x20cf0, typeof(Size));
        var load = (Load)Bind(module, 0x1ee30, typeof(Load));
        var done = (Done)Bind(module, 0x1d950, typeof(Done));
        IntPtr library;
        Check(init(out library), "Initialize");
        var bytes = File.ReadAllBytes(font);
        var pin = GCHandle.Alloc(bytes, GCHandleType.Pinned);
        try {
            IntPtr face;
            Check(newFace(library, pin.AddrOfPinnedObject(), bytes.Length, 0, out face), "Open font");
            Check(setSize(face, size, 0, dpi, dpi), "Set size");
            using (var writer = new BinaryWriter(new FileStream(target, FileMode.CreateNew))) {
                foreach (var point in points) {
                    Check(load(face, (uint)point, 4), "Render U+" + point.ToString("X"));
                    var slot = Marshal.ReadIntPtr(face, 0x54);
                    int rows = Marshal.ReadInt32(slot, 0x4c);
                    int width = Marshal.ReadInt32(slot, 0x50);
                    int pitch = Marshal.ReadInt32(slot, 0x54);
                    var buffer = Marshal.ReadIntPtr(slot, 0x58);
                    if (width < 0 || rows < 0 || width > 512 || rows > 512 ||
                        (rows > 0 && width > 0 && (pitch < width || buffer == IntPtr.Zero)))
                        throw new InvalidDataException("Unexpected FreeType bitmap layout");
                    writer.Write(Marshal.ReadInt32(slot, 0x20) >> 6); // horizontal bearing
                    writer.Write(Marshal.ReadInt32(slot, 0x24) >> 6); // vertical bearing
                    writer.Write(Marshal.ReadInt32(slot, 0x40) >> 6); // advance
                    writer.Write(width);
                    writer.Write(rows);
                    var line = new byte[width];
                    for (int y = 0; y < rows && width > 0; y++) {
                        Marshal.Copy(IntPtr.Add(buffer, y * pitch), line, 0, width);
                        writer.Write(line);
                    }
                }
            }
        } finally {
            done(library);
            pin.Free();
        }
    }
}
'@

$module = [EmberFontRasterizer]::Open($dll)
foreach ($job in (Get-Content -LiteralPath $Jobs -Raw | ConvertFrom-Json)) {
    [EmberFontRasterizer]::Render($module, $job.font, $job.size, $job.dpi, $job.points, $job.output)
}
