"""Skládání stránek ze šablon. Bez knihoven na video, používá ho i žebříček na internetu (api/index.py)."""
import json, os
TADY = os.path.dirname(os.path.abspath(__file__))

def vloz(sablona, d):
    """Stránka ze šablony; vzhled, společné funkce i data jsou uvnitř. Data se vkládají poslední, aby se v nich už nic nenahrazovalo."""
    cti = lambda n: open(os.path.join(TADY, n), encoding='utf-8').read()
    return cti(sablona).replace('/*STYL*/', cti('zapas.css')).replace('/*SPOLECNE*/', cti('spolecne.js')).replace('/*PREHRANI*/null', cti('prehrani.js')).replace('/*DATA*/null', json.dumps(d, ensure_ascii=False).replace('<', '\\u003c'))
