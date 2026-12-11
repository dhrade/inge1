#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Genera PNG, ICO e ICNS desde la marca vectorial de Presupuesto Ec."""
from pathlib import Path
import io
import struct
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def generar_iconos(destino=None):
    destino = Path(destino or ROOT / "resources" / "icons")
    destino.mkdir(parents=True, exist_ok=True)
    size = 1024
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = 56
    d.rounded_rectangle((m, m, size-m, size-m), radius=205, fill=(20,54,75,255))
    d.rounded_rectangle((92,92,932,932), radius=165, outline=(74,133,145,255), width=16)
    d.rounded_rectangle((205,755,819,826), radius=28, fill=(9,132,139,255))
    d.rounded_rectangle((282,365,742,756), radius=34, fill=(244,248,246,255))
    d.polygon([(230,390),(512,190),(794,390)], fill=(242,181,68,255))
    d.polygon([(325,374),(512,240),(699,374)], fill=(20,54,75,255))
    for x in (350,465,580):
        d.rounded_rectangle((x,440,x+72,674), radius=16, fill=(20,54,75,255))
    d.rounded_rectangle((670,565,724,756), radius=14, fill=(9,132,139,255))
    d.rounded_rectangle((350,700,630,724), radius=12, fill=(242,181,68,255))
    d.rounded_rectangle((780,660,820,790), radius=16, fill=(242,181,68,255))
    d.rounded_rectangle((780,700,820,790), radius=16, fill=(30,110,160,255))

    png = destino / "presupuesto-ec.png"
    ico = destino / "presupuesto-ec.ico"
    icns = destino / "presupuesto-ec.icns"
    im.save(png, optimize=True)
    im.save(ico, format="ICO", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])

    chunks = []
    for px, code in ((16,"icp4"),(32,"icp5"),(64,"icp6"),(128,"ic07"),
                     (256,"ic08"),(512,"ic09"),(1024,"ic10")):
        buf = io.BytesIO()
        im.resize((px,px), Image.Resampling.LANCZOS).save(buf, format="PNG")
        payload = buf.getvalue()
        chunks.append(code.encode("ascii") + struct.pack(">I", len(payload)+8) + payload)
    body = b"".join(chunks)
    icns.write_bytes(b"icns" + struct.pack(">I", len(body)+8) + body)
    return png, ico, icns


if __name__ == "__main__":
    generar_iconos()
