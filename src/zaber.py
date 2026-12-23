"""Hodnoty závislé na pohledu kamery, vše v 1280x720. Výběr proměnnou prostředí ZABER (výchozí IMG_8861).
roh = rohy kurtu v referenčním snímku: bližší levý, bližší pravý, vzdálenější pravý, vzdálenější levý."""
import os
ZABERY = {
    'IMG_8861': dict(roh=[[144, 626], [1175, 614], [748, 365], [520, 367]],                      # referenční snímek 460
                     sit=[[451.5, 300], [842, 295], [842, 341], [451, 345]],
                     hraci=(430, 300, 880, 560), vyrezy=[(410, 0), (410, 240)], strana=480, mic=(380, 0, 560, 580), znacky=(440, 60)),
    'IMG_8862': dict(roh=[[152, 632.7], [1200, 634.7], [746, 404.7], [516, 404.7]],              # referenční snímek 1060
                     sit=[[438.7, 330], [824.7, 330], [829.3, 376], [440.7, 377.3]],
                     hraci=(370, 320, 830, 560), vyrezy=[(340, 0), (340, 180)], strana=540, mic=(340, 0, 560, 580), znacky=(390, 30)),
}
V = ZABERY[os.environ.get('ZABER', 'IMG_8861')]
