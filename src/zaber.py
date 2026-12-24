"""Hodnoty závislé na pohledu kamery, vše v 1280x720. Výběr proměnnou prostředí ZABER (výchozí IMG_8861).
roh = rohy kurtu v referenčním snímku: bližší levý, bližší pravý, vzdálenější pravý, vzdálenější levý."""
import cv2, os
ZABERY = {
    'IMG_8861': dict(roh=[[144, 626], [1175, 614], [748, 365], [520, 367]],                      # referenční snímek 460
                     sit=[[451.5, 300], [842, 295], [842, 341], [451, 345]],
                     hraci=(430, 300, 880, 560), vyrezy=[(410, 0), (410, 240)], strana=480, mic=(380, 0, 560, 580), znacky=(440, 60)),
    'IMG_8861_1500': dict(roh=[[94.7, 613.3], [1135.3, 604.7], [725.3, 381.7], [496.7, 379.3]],  # referenční snímek 1620, kamera se mezi výměnami pohnula
                          sit=[[420.8, 313], [811.3, 308], [811.3, 354], [420.3, 358]],
                          hraci=(430, 300, 880, 560), vyrezy=[(410, 0), (410, 240)], strana=480, mic=(380, 0, 560, 580), znacky=(440, 60)),
    'IMG_8862': dict(roh=[[152, 632.7], [1200, 634.7], [746, 404.7], [516, 404.7]],              # referenční snímek 1060
                     sit=[[438.7, 330], [824.7, 330], [829.3, 376], [440.7, 377.3]],
                     hraci=(370, 320, 830, 560), vyrezy=[(340, 0), (340, 180)], strana=540, mic=(340, 0, 560, 580), znacky=(390, 30)),
    'IMG_8860': dict(roh=[[88.7, 682], [1138.7, 652], [731.3, 436.7], [502.7, 440]],                    # referenční snímek 1600
                     sit=[[431.3, 366.7], [814, 362], [814, 406.7], [428, 412.7]],
                     hraci=(380, 370, 940, 640), vyrezy=[(340, 0), (340, 120)], strana=600, mic=(340, 0, 620, 580), znacky=(420, 120)),
}
V = ZABERY[os.environ.get('ZABER', 'IMG_8861')]

def nacti(cesta, *a):
    """Snímek z disku. cv2.imread u chybějícího souboru vrací None, tady se řekne, který chybí."""
    im = cv2.imread(cesta, *a)
    if im is None: raise FileNotFoundError(f'nejde načíst snímek {cesta} (složka {os.getcwd()})')
    return im
